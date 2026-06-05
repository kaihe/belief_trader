from __future__ import annotations

import _bootstrap

import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from narrative_pipeline.database import initialize, utc_now
from belief_trading.config import TradeConfig
from belief_trading.service import BeliefExecutionManager, PaperPortfolioManager


class FakeAccount:
    cash = "100000"
    portfolio_value = "100000"
    buying_power = "200000"


class FakeBroker:
    def __init__(self, price: float = 310, positions: list[dict] | None = None, now: datetime | None = None) -> None:
        self.price = price
        self.positions = positions or []
        self.now = now or datetime(2026, 6, 1, 14, 0, tzinfo=UTC)
        self.buy_orders: list[tuple[str, float]] = []
        self.limit_buy_orders: list[tuple[str, float, float]] = []
        self.bracket_buy_orders: list[tuple[str, int, float, float]] = []
        self.limit_sell_orders: list[tuple[str, float, float]] = []
        self.closed_symbols: list[str] = []

    def get_positions(self) -> list[dict]:
        return self.positions

    def get_paper_account(self) -> FakeAccount:
        return FakeAccount()

    def get_stock_snapshot(self, symbol: str, feed: str = "iex") -> dict:
        return {
            "latestTrade": {"p": self.price, "t": self.now.isoformat()},
            "latestQuote": {"bp": self.price - 1, "ap": self.price + 1, "t": self.now.isoformat()},
        }

    def get_asset(self, symbol: str) -> dict:
        return {"tradable": True}

    def submit_market_buy(self, symbol: str, notional: float) -> dict:
        self.buy_orders.append((symbol, notional))
        return {"id": "buy-1", "status": "accepted"}

    def submit_bracket_market_buy(self, symbol: str, qty: int, stop_loss_price: float, take_profit_price: float) -> dict:
        self.bracket_buy_orders.append((symbol, qty, stop_loss_price, take_profit_price))
        return {"id": "buy-bracket-1", "status": "accepted"}

    def close_position(self, symbol: str) -> dict:
        self.closed_symbols.append(symbol)
        return {"id": "sell-1", "status": "accepted"}

    def submit_limit_buy(self, symbol: str, notional: float, limit_price: float) -> dict:
        self.limit_buy_orders.append((symbol, notional, limit_price))
        return {"id": "buy-limit-1", "status": "accepted"}

    def submit_limit_sell(self, symbol: str, qty: float, limit_price: float) -> dict:
        self.limit_sell_orders.append((symbol, qty, limit_price))
        self.closed_symbols.append(symbol)
        return {"id": "sell-limit-1", "status": "accepted"}


def seed_logic(database: Path) -> None:
    initialize(database)
    connection = sqlite3.connect(database)
    try:
        narrative_id = connection.execute(
            """
            INSERT INTO narratives (title, story_body, narrative_date, ranking_status, research_status, created_at, updated_at)
            VALUES ('Power demand', 'Story', '2026-06-01', 'ranked', 'researched', ?, ?)
            """,
            (utc_now(), utc_now()),
        ).lastrowid
        ranking_batch_id = connection.execute(
            """
            INSERT INTO narrative_ranking_batches (
                started_at, completed_at, status, candidate_count, ranked_count, ranker_model
            ) VALUES (?, ?, 'completed', 1, 1, 'test')
            """,
            (utc_now(), utc_now()),
        ).lastrowid
        ranked_id = connection.execute(
            """
            INSERT INTO ranked_narratives (
                batch_id, rank, representative_narrative_id, title, story_body,
                ranking_reason, source_narrative_ids_json, created_at
            ) VALUES (?, 1, ?, 'Power demand', 'Story', 'Timely', '[]', ?)
            """,
            (ranking_batch_id, narrative_id, utc_now()),
        ).lastrowid
        batch_id = connection.execute(
            """
            INSERT INTO research_batches (
                ranked_narrative_id, started_at, completed_at, status, narrative_count, research_model, synthesis_model
            ) VALUES (?, ?, ?, 'completed', 1, 'test', 'test')
            """,
            (ranked_id, utc_now(), utc_now()),
        ).lastrowid
        report_id = connection.execute(
            """
            INSERT INTO research_reports (
                batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
            ) VALUES (?, ?, '2026-06-01', ?, '# Power demand')
            """,
            (batch_id, ranked_id, utc_now()),
        ).lastrowid
        connection.execute(
            """
            INSERT INTO research_report_stocks (
                report_id, rank, symbol, company, exposure_type, recommendation_state,
                why_it_fits, supporting_evidence_json, counter_evidence_json, key_risk,
                catalyst, invalidation_condition, entry_condition, conviction_score, created_at
            ) VALUES (?, 1, 'VRT', 'Vertiv', 'direct', 'candidate', 'Thesis', '[]', '[]',
                      'Revenue capture', 'Orders', 'Exit below $290', 'Hold above $300', 75, ?)
            """,
            (report_id, utc_now()),
        )
        connection.commit()
    finally:
        connection.close()


def seed_open_position(
    database: Path,
    symbol: str = "VRT",
    qty: float = 10,
    stop: float = 92.0,
    target: float = 124.0,
    belief: str = "Thesis",
) -> None:
    initialize(database)
    connection = sqlite3.connect(database)
    try:
        connection.execute(
            """
            INSERT INTO positions (
                symbol, belief, side, status, qty, avg_entry_price, current_price,
                stop_loss_price, take_profit_price, initial_risk, updated_at
            ) VALUES (?, ?, 'long', 'open', ?, 100, ?, ?, ?, ?, ?)
            """,
            (symbol, belief, qty, stop, stop, target, target - stop, utc_now()),
        )
        connection.commit()
    finally:
        connection.close()


class PaperPortfolioManagerTest(unittest.TestCase):
    def test_preview_does_not_write_or_submit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker()
            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate()
            self.assertEqual(decisions[0]["action"], "enter")
            self.assertEqual(decisions[0]["belief"], "Thesis")
            self.assertIn("weakest_link", decisions[0])
            self.assertEqual(broker.buy_orders, [])
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM trading_decisions").fetchone()[0], 0)
            finally:
                connection.close()

    def test_submit_opens_position_with_r_sizing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker()
            PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)
            # price 310, default 15% stop -> stop 263.5, 1R = $46.5; risk 1% of 100k =
            # $1,000 -> 21 sh (under the 10% = 32 sh cap); target = 310 + 3*46.5 = 449.5.
            self.assertEqual(broker.bracket_buy_orders, [("VRT", 21, 263.5, 449.5)])
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT status FROM positions").fetchone()[0], "pending_open")
                self.assertEqual(connection.execute("SELECT side FROM paper_orders").fetchone()[0], "buy")
            finally:
                connection.close()

    def test_execute_beliefs_submits_pending_entry_from_managed_review(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker()
            PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).daily_review()

            BeliefExecutionManager(database, broker, now_provider=lambda: broker.now).execute_review(submit=True)

            self.assertEqual(broker.bracket_buy_orders, [("VRT", 21, 263.5, 449.5)])
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM positions").fetchone()[0], 1)
                self.assertEqual(connection.execute("SELECT position_review_status FROM research_report_stocks").fetchone()[0], "reviewed")
            finally:
                connection.close()

    def test_position_notional_is_capped_at_twenty_percent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker(price=100)
            config = TradeConfig(default_risk_per_trade=0.05, max_position_concentration=0.20)

            decision = PaperPortfolioManager(
                database, broker, now_provider=lambda: broker.now, config=config
            ).evaluate()[0]

            # Risk sizing would buy floor($5,000 / $15) = 333 shares, but the
            # 20% concentration cap limits notional to $20,000 -> 200 shares.
            self.assertEqual(decision["position_size"], 200)

    def test_preview_proposes_at_most_five_pending_beliefs(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            connection = sqlite3.connect(database)
            try:
                report_id = connection.execute("SELECT id FROM research_reports").fetchone()[0]
                for index, symbol in enumerate(["AAPL", "MSFT", "NVDA", "META", "AMZN"], start=2):
                    connection.execute(
                        """
                        INSERT INTO research_report_stocks (
                            report_id, rank, symbol, company, exposure_type, recommendation_state,
                            why_it_fits, supporting_evidence_json, counter_evidence_json, key_risk,
                            catalyst, invalidation_condition, entry_condition, conviction_score, created_at
                        ) VALUES (?, ?, ?, ?, 'direct', 'candidate', ?, '[]', '[]',
                                  'Risk', 'Catalyst', 'Exit below $90', 'Hold above $95', ?, ?)
                        """,
                        (report_id, index, symbol, symbol, f"{symbol} thesis", 75 - index, utc_now()),
                    )
                connection.commit()
            finally:
                connection.close()
            broker = FakeBroker(price=100)

            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate()

            self.assertEqual([d["action"] for d in decisions].count("enter"), 5)
            self.assertEqual(decisions[-1]["action"], "skip")
            self.assertEqual(decisions[-1]["reasoning"], "at max active + pending belief slots")

    def test_stop_loss_closes_open_position(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_open_position(database, stop=92.0, target=124.0)
            broker = FakeBroker(price=90)
            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)
            self.assertEqual(decisions[0]["action"], "exit_stop_loss")
            self.assertEqual(broker.closed_symbols, ["VRT"])
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT status FROM positions").fetchone()[0], "pending_close")
                self.assertEqual(connection.execute("SELECT side FROM paper_orders").fetchone()[0], "sell")
            finally:
                connection.close()

    def test_take_profit_closes_open_position(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_open_position(database, stop=92.0, target=115.0)
            broker = FakeBroker(price=116)
            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)
            self.assertEqual(decisions[0]["action"], "exit_take_profit")
            self.assertEqual(broker.closed_symbols, ["VRT"])

    def test_overnight_entry_stands_aside(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker(now=datetime(2026, 6, 2, 1, 0, tzinfo=UTC))
            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)
            self.assertEqual(decisions[0]["action"], "skip")
            self.assertEqual(broker.bracket_buy_orders, [])
            self.assertEqual(broker.buy_orders, [])
            self.assertEqual(broker.limit_buy_orders, [])

    def test_overnight_stop_loss_uses_bid_limit(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_open_position(database, qty=10, stop=92.0, target=124.0)
            broker = FakeBroker(price=90, now=datetime(2026, 6, 2, 1, 0, tzinfo=UTC))
            broker.get_stock_snapshot = lambda symbol, feed="iex": {
                "latestTrade": {"p": 90, "t": broker.now.isoformat()},
                "latestQuote": {"bp": 89.5, "ap": 110.5, "t": broker.now.isoformat()},
            }
            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)
            self.assertEqual(decisions[0]["action"], "exit_stop_loss")
            self.assertEqual(broker.limit_sell_orders, [("VRT", 10.0, 89.5)])

    def test_daily_review_reports_execution_error_without_submitting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker()

            review = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).daily_review()

            self.assertEqual(review["action"], "invest")
            self.assertIn("VRT", review["reasoning"])
            self.assertEqual(review["execution_status"], "disabled")
            self.assertIn("submission is disabled", review["execution_error"])
            self.assertEqual(broker.buy_orders, [])
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM trading_daily_reviews").fetchone()[0], 1)
            finally:
                connection.close()

    def test_daily_review_records_hold_cash_when_no_logic_is_available(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            broker = FakeBroker()

            review = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).daily_review()

            self.assertEqual(review["action"], "hold_cash")
            self.assertIn("No pending researched stock candidate", review["reasoning"])
            self.assertIsNone(review["execution_error"])

    def test_daily_review_updates_same_et_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            broker = FakeBroker()
            agent = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now)

            agent.daily_review()
            agent.daily_review()

            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM trading_daily_reviews").fetchone()[0], 1)
            finally:
                connection.close()

    def test_daily_review_persists_execution_error_when_order_submission_fails(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            broker = FakeBroker()
            broker.submit_bracket_market_buy = lambda symbol, qty, stop, target: (_ for _ in ()).throw(ValueError("broker rejected order"))

            review = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).daily_review(submit=True)

            self.assertEqual(review["execution_status"], "error")
            self.assertIn("broker rejected order", review["execution_error"])
            connection = sqlite3.connect(database)
            try:
                row = connection.execute("SELECT execution_status, execution_error FROM trading_daily_reviews").fetchone()
                self.assertEqual(row[0], "error")
                self.assertIn("broker rejected order", row[1])
            finally:
                connection.close()

    def test_watchlist_logic_remains_in_queue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_logic(database)
            connection = sqlite3.connect(database)
            try:
                connection.execute("UPDATE research_report_stocks SET recommendation_state = 'watchlist'")
                connection.commit()
            finally:
                connection.close()
            broker = FakeBroker()
            agent = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now)

            first = agent.evaluate(submit=True)
            second = agent.evaluate(submit=True)

            self.assertEqual(first[0]["action"], "skip")
            self.assertEqual(second[0]["action"], "skip")
            self.assertEqual(second[0]["belief"], "Thesis")


if __name__ == "__main__":
    unittest.main()
