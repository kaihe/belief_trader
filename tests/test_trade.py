from __future__ import annotations

import _bootstrap

import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from belief_trading.service import PaperPortfolioManager
from narrative_pipeline.database import initialize, utc_now


class FakeAccount:
    cash = "100000"
    portfolio_value = "100000"
    buying_power = "200000"


class FakeBroker:
    def __init__(self, positions: list[dict] | None = None) -> None:
        self.now = datetime(2026, 6, 2, 14, 0, tzinfo=UTC)
        self.positions = positions or []
        self.bracket_orders: list[tuple[str, int, float, float]] = []

    def get_positions(self) -> list[dict]:
        return self.positions

    def get_paper_account(self) -> FakeAccount:
        return FakeAccount()

    def get_stock_snapshot(self, symbol: str, feed: str = "iex") -> dict:
        return {"latestTrade": {"p": 100, "t": self.now.isoformat()}}

    def submit_bracket_market_buy(self, symbol: str, qty: int, stop: float, target: float) -> dict:
        self.bracket_orders.append((symbol, qty, stop, target))
        return {"id": "bracket-1", "status": "accepted"}


def seed_candidate(database: Path, report_date: str = "2026-06-02") -> None:
    initialize(database)
    with sqlite3.connect(database) as connection:
        report_id = connection.execute(
            """
            INSERT INTO research_reports (
                batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
            ) VALUES (1, 1, ?, ?, '# Power demand')
            """,
            (report_date, utc_now()),
        ).lastrowid
        connection.execute(
            """
            INSERT INTO research_report_stocks (
                report_id, rank, symbol, company, exposure_type,
                recommendation_state, why_it_fits, supporting_evidence_json,
                counter_evidence_json, key_risk, catalyst,
                invalidation_condition, entry_condition, conviction_score,
                created_at
            ) VALUES (?, 1, 'VRT', 'Vertiv', 'direct', 'candidate',
                      'Data-center power demand supports earnings growth.',
                      '[]', '[]', 'Demand may slow.', 'Earnings',
                      'Exit below $92', 'Hold above $95', 80, ?)
            """,
            (report_id, utc_now()),
        )


class TradeSkillTest(unittest.TestCase):
    def test_preview_calculates_one_r_from_todays_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_candidate(database)
            broker = FakeBroker()

            decision = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate()[0]

            self.assertEqual(decision["action"], "enter")
            self.assertEqual(decision["belief"], "Data-center power demand supports earnings growth.")
            # entry 100, default 15% stop -> stop 85, 1R = $15/share; risk 1% of 100k =
            # $1,000 -> 66 sh (under the 10% = 100 sh cap); 1R dollars = 15 * 66 = 990;
            # target = 100 + 3 * 15 = 145.
            self.assertEqual(decision["one_r"]["one_r_per_share"], 15)
            self.assertEqual(decision["one_r"]["one_r_dollars"], 990)
            self.assertEqual(decision["position_size"], 66)
            self.assertEqual(decision["exit_plan"], {"stop_loss_price": 85.0, "take_profit_price": 145.0})

    def test_submit_uses_bracket_order_and_persists_belief(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_candidate(database)
            broker = FakeBroker()

            PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate(submit=True)

            self.assertEqual(broker.bracket_orders, [("VRT", 66, 85.0, 145.0)])
            with sqlite3.connect(database) as connection:
                row = connection.execute("SELECT belief, qty FROM positions").fetchone()
            self.assertEqual(row, ("Data-center power demand supports earnings growth.", 66))

    def test_ignores_already_reviewed_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            seed_candidate(database)
            with sqlite3.connect(database) as connection:
                connection.execute("UPDATE research_report_stocks SET position_review_status = 'reviewed'")
                connection.commit()
            broker = FakeBroker()

            decisions = PaperPortfolioManager(database, broker, now_provider=lambda: broker.now).evaluate()

            self.assertEqual(decisions, [])


if __name__ == "__main__":
    unittest.main()
