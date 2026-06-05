from __future__ import annotations

import _bootstrap

import sqlite3
import tempfile
import unittest
from pathlib import Path

from dashboard.repository import dashboard_snapshot
from narrative_pipeline.database import connect, initialize, utc_now


class DashboardSnapshotTest(unittest.TestCase):
    def test_upgrades_legacy_narratives_before_creating_date_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            with sqlite3.connect(database) as connection:
                connection.execute(
                    """
                    CREATE TABLE narratives (
                        id INTEGER PRIMARY KEY,
                        title TEXT NOT NULL,
                        story_body TEXT NOT NULL,
                        research_status TEXT NOT NULL DEFAULT 'pending_research',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )

            initialize(database)

            with connect(database) as connection:
                columns = {row["name"] for row in connection.execute("PRAGMA table_info(narratives)")}
            self.assertIn("narrative_date", columns)

    def test_calculates_active_portfolio_value_and_unrealized_pnl(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO positions (
                        symbol, status, qty, avg_entry_price, current_price,
                        stop_loss_price, take_profit_price, updated_at
                    ) VALUES ('VRT', 'open', 10, 100, 112, 92, 115, ?)
                    """,
                    (utc_now(),),
                )

            snapshot = dashboard_snapshot(database)

            self.assertEqual(snapshot["summary"]["open_positions"], 1)
            self.assertEqual(snapshot["summary"]["invested_market_value"], 1120)
            self.assertEqual(snapshot["summary"]["unrealized_pnl"], 120)
            self.assertEqual(snapshot["paper_portfolio"]["positions"][0]["unrealized_pnl_pct"], 12)

    def test_includes_daily_trading_reviews(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO trading_daily_reviews (
                        review_date, market_session, action, reasoning, execution_status,
                        portfolio_value,
                        cash, buying_power, decisions_json, created_at, updated_at
                    ) VALUES ('2026-06-01', 'regular', 'hold_cash', 'No trade justified.', 'enabled',
                              100000, 100000, 200000, '[]', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )

            reviews = dashboard_snapshot(database)["paper_portfolio"]["daily_reviews"]

            self.assertEqual(reviews[0]["action"], "hold_cash")
            self.assertEqual(reviews[0]["execution_status"], "enabled")
            self.assertEqual(reviews[0]["decisions"], [])

    def test_decodes_trade_decision_rules_and_position_risk(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO positions (
                        symbol, belief, status, qty, avg_entry_price, current_price,
                        stop_loss_price, take_profit_price, initial_risk, updated_at
                    ) VALUES ('VRT', 'AI power belief.', 'open', 10, 100, 112, 92, 124, 8, ?)
                    """,
                    (utc_now(),),
                )
                connection.execute(
                    """
                    INSERT INTO trading_decisions (
                        symbol, action, reasoning, market_price, rules_json, created_at
                    ) VALUES (
                        'VRT', 'enter', 'Sized by 1R.', 100,
                        '{"belief":"AI power belief.","one_r":{"one_r_per_share":8,"one_r_dollars":80},"position_size":10,"exit_plan":{"stop_loss_price":92,"take_profit_price":124},"weakest_link":"AI capex slows."}',
                        '2026-06-02T14:00:00+00:00'
                    )
                    """
                )

            snapshot = dashboard_snapshot(database, "2026-06-02")
            decision = snapshot["paper_portfolio"]["decisions"][0]
            position = snapshot["paper_portfolio"]["positions"][0]

            self.assertEqual(decision["rules"]["belief"], "AI power belief.")
            self.assertEqual(decision["rules"]["one_r"]["one_r_dollars"], 80)
            self.assertEqual(position["one_r_dollars"], 80)

    def test_includes_pending_beliefs_from_daily_review_enter_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO trading_daily_reviews (
                        review_date, market_session, action, reasoning, execution_status,
                        portfolio_value, cash, buying_power, decisions_json, created_at, updated_at
                    ) VALUES (
                        '2026-06-02', 'regular', 'invest', 'enter VRT', 'disabled',
                        100000, 100000, 200000,
                        '[{"action":"enter","symbol":"VRT","belief":"AI power belief.","one_r":{"one_r_per_share":8,"one_r_dollars":80},"position_size":10,"exit_plan":{"stop_loss_price":92,"take_profit_price":124},"weakest_link":"AI capex slows."},{"action":"skip","symbol":"SNOW","belief":"Skipped belief."}]',
                        ?, ?
                    )
                    """,
                    (utc_now(), utc_now()),
                )

            pending = dashboard_snapshot(database, "2026-06-02")["paper_portfolio"]["pending_beliefs"]

            self.assertEqual(pending[0]["symbol"], "VRT")
            self.assertEqual(pending[0]["belief"], "AI power belief.")
            self.assertEqual(len(pending), 1)

    def test_filters_daily_information_by_selected_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                for review_date in ("2026-06-01", "2026-06-02"):
                    connection.execute(
                        """
                        INSERT INTO trading_daily_reviews (
                            review_date, market_session, action, reasoning, execution_status,
                            portfolio_value, cash, buying_power, decisions_json, created_at, updated_at
                        ) VALUES (?, 'regular', 'hold_cash', ?, 'enabled',
                                  100000, 100000, 200000, '[]', ?, ?)
                        """,
                        (review_date, f"Plan for {review_date}", utc_now(), utc_now()),
                    )
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('June first', 'Older lead', '2026-06-01', '2026-06-02T08:00:00+00:00', ?),
                           ('June second', 'Selected lead', '2026-06-02', '2026-06-02T08:00:00+00:00', ?)
                    """,
                    (utc_now(), utc_now()),
                )
                connection.execute(
                    """
                    INSERT INTO trading_decisions (
                        symbol, action, reasoning, rules_json, created_at
                    ) VALUES ('VRT', 'hold', 'Still June first in New York.', '{}', '2026-06-02T01:00:00+00:00')
                    """
                )

            snapshot = dashboard_snapshot(database, "2026-06-01")

            self.assertEqual(snapshot["date_context"]["selected_date"], "2026-06-01")
            self.assertEqual(snapshot["date_context"]["available_dates"], ["2026-06-01", "2026-06-02"])
            self.assertEqual(snapshot["paper_portfolio"]["daily_reviews"][0]["reasoning"], "Plan for 2026-06-01")
            self.assertEqual(snapshot["paper_portfolio"]["decisions"][0]["symbol"], "VRT")
            self.assertEqual([item["title"] for item in snapshot["narratives"]["narratives"]], ["June first"])

    def test_filters_episodes_by_trade_day_not_processing_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                channel_id = connection.execute(
                    "INSERT INTO channels (name, source_url, created_at, updated_at) VALUES ('Ch', 'https://c', ?, ?)",
                    (utc_now(), utc_now()),
                ).lastrowid
                # Backfilled later (processed 6.3) but recaps the 6.2 session.
                connection.execute(
                    """
                    INSERT INTO episodes (
                        channel_id, external_id, source_url, title, published_at, trade_date,
                        discovered_at, processed_at, processing_status
                    ) VALUES (?, 'v1', 'https://v', 'Recap', '2026-06-03T01:00:00+00:00', '2026-06-02',
                              ?, '2026-06-03T03:00:00+00:00', 'processed')
                    """,
                    (channel_id, utc_now()),
                )

            on_trade_day = dashboard_snapshot(database, "2026-06-02")["narratives"]["episodes"]
            on_processing_day = dashboard_snapshot(database, "2026-06-03")["narratives"]["episodes"]

            self.assertEqual([e["title"] for e in on_trade_day], ["Recap"])
            self.assertEqual(on_processing_day, [])

    def test_defaults_to_latest_available_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('Latest', 'Current lead', '2026-06-02', '2026-06-02T08:00:00+00:00', ?)
                    """,
                    (utc_now(),),
                )

            snapshot = dashboard_snapshot(database)

            self.assertEqual(snapshot["date_context"]["selected_date"], "2026-06-02")

    def test_defaults_to_latest_date_with_narratives_not_latest_available(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('Lead', 'Body', '2026-06-02', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )
                # A later date present only via a daily review must not become the default.
                connection.execute(
                    """
                    INSERT INTO trading_daily_reviews (
                        review_date, market_session, action, reasoning,
                        portfolio_value, cash, buying_power, decisions_json, created_at, updated_at
                    ) VALUES ('2026-06-03', 'closed', 'hold_cash', 'n/a', 0, 0, 0, '[]', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )

            snapshot = dashboard_snapshot(database)

            self.assertEqual(snapshot["date_context"]["selected_date"], "2026-06-02")
            self.assertIn("2026-06-03", snapshot["date_context"]["available_dates"])

    def test_groups_research_reports_by_ranking_batch_trade_day(self) -> None:
        # A wide-window ranking batch can crown a winner whose own narrative_date
        # predates the session it recaps. The report stays on the batch's trade day
        # (filter_until_date), not the winner's older narrative_date.
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            markdown_file = Path(directory) / "report.md"
            markdown_file.write_text("# Full report\n\nGenerated Markdown body.\n", encoding="utf-8")
            initialize(database)
            now = utc_now()
            with connect(database) as connection:
                narrative_id = connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, ranking_status, created_at, updated_at)
                    VALUES ('Power demand', 'Story', '2026-06-01', 'ranked', ?, ?)
                    """,
                    (now, now),
                ).lastrowid
                ranking_batch_id = connection.execute(
                    """
                    INSERT INTO narrative_ranking_batches (
                        started_at, completed_at, status, candidate_count, ranked_count, ranker_model,
                        filter_since_date, filter_until_date
                    ) VALUES (?, ?, 'completed', 1, 1, 'test', '2026-06-01', '2026-06-03')
                    """,
                    (now, now),
                ).lastrowid
                ranked_id = connection.execute(
                    """
                    INSERT INTO ranked_narratives (
                        batch_id, rank, representative_narrative_id, title, story_body,
                        ranking_reason, source_narrative_ids_json, created_at
                    ) VALUES (?, 1, ?, 'Power demand', 'Story', 'Timely', '[]', ?)
                    """,
                    (ranking_batch_id, narrative_id, now),
                ).lastrowid
                research_batch_id = connection.execute(
                    """
                    INSERT INTO research_batches (
                        ranked_narrative_id, started_at, completed_at, status,
                        narrative_count, research_model, synthesis_model
                    ) VALUES (?, ?, ?, 'completed', 1, 'test', 'test')
                    """,
                    (ranked_id, now, now),
                ).lastrowid
                connection.execute(
                    """
                    INSERT INTO research_reports (
                        batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
                    ) VALUES (?, ?, '2026-06-01', ?, ?)
                    """,
                    (research_batch_id, ranked_id, now, "# Full report\n\nGenerated Markdown body.\n"),
                )

            june_first = dashboard_snapshot(database, "2026-06-01")
            june_third = dashboard_snapshot(database, "2026-06-03")

            self.assertEqual(june_first["research"]["reports"], [])
            self.assertEqual(june_third["research"]["reports"][0]["markdown_report"], "# Full report\n\nGenerated Markdown body.\n")
            self.assertEqual(june_third["research"]["batches"][0]["id"], research_batch_id)

    def test_includes_ranked_top_stories_for_selected_date(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('Power demand', 'Data centers need more power.', '2026-06-02', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )
                cursor = connection.execute(
                    """
                    INSERT INTO narrative_ranking_batches (
                        started_at, completed_at, status, candidate_count, ranked_count,
                        ranker_model, filter_since_date, filter_until_date
                    ) VALUES ('2026-06-02T08:00:00+00:00', '2026-06-02T08:01:00+00:00',
                              'completed', 8, 1, 'codex-ranker', '2026-06-01', '2026-06-02')
                    """
                )
                connection.execute(
                    """
                    INSERT INTO ranked_narratives (
                        batch_id, rank, representative_narrative_id, title, story_body,
                        ranking_reason, source_narrative_ids_json, created_at
                    ) VALUES (?, 1, 1, 'Power demand', 'Merged power story.',
                              'Specific and actionable.', '[1, 2]', '2026-06-02T08:01:00+00:00')
                    """,
                    (cursor.lastrowid,),
                )

            stories = dashboard_snapshot(database, "2026-06-02")["top_stories"]

            self.assertEqual(stories["batches"][0]["candidate_count"], 8)
            self.assertEqual(stories["ranked_narratives"][0]["title"], "Power demand")
            self.assertEqual(stories["ranked_narratives"][0]["source_narrative_ids"], [1, 2])

    def test_groups_top_stories_by_ranking_batch_trade_day_not_winner_date(self) -> None:
        # The batch recaps the 6.3 session (filter_until_date) but its winner carries
        # an older 6.2 narrative_date; the story belongs to the batch's trade day.
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('Power demand', 'Data centers need more power.', '2026-06-02', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )
                cursor = connection.execute(
                    """
                    INSERT INTO narrative_ranking_batches (
                        started_at, completed_at, status, candidate_count, ranked_count,
                        ranker_model, filter_since_date, filter_until_date
                    ) VALUES ('2026-06-04T03:32:00+00:00', '2026-06-04T03:34:00+00:00',
                              'completed', 8, 1, 'codex-ranker', '2026-06-01', '2026-06-03')
                    """
                )
                connection.execute(
                    """
                    INSERT INTO ranked_narratives (
                        batch_id, rank, representative_narrative_id, title, story_body,
                        ranking_reason, source_narrative_ids_json, created_at
                    ) VALUES (?, 1, 1, 'Power demand', 'Merged power story.',
                              'Specific and actionable.', '[1]', '2026-06-04T03:34:00+00:00')
                    """,
                    (cursor.lastrowid,),
                )

            june_second = dashboard_snapshot(database, "2026-06-02")
            june_third = dashboard_snapshot(database, "2026-06-03")

            self.assertEqual(len(june_third["top_stories"]["batches"]), 1)
            self.assertEqual(june_third["top_stories"]["ranked_narratives"][0]["title"], "Power demand")
            self.assertEqual(len(june_second["top_stories"]["batches"]), 0)
            self.assertEqual(len(june_second["top_stories"]["ranked_narratives"]), 0)


    def test_falls_back_to_winner_date_when_batch_has_no_window(self) -> None:
        # Legacy ranking batches predate filter_until_date; they group by the latest
        # narrative_date among their winners.
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with connect(database) as connection:
                connection.execute(
                    """
                    INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                    VALUES ('Power demand', 'Data centers need more power.', '2026-06-02', ?, ?)
                    """,
                    (utc_now(), utc_now()),
                )
                cursor = connection.execute(
                    """
                    INSERT INTO narrative_ranking_batches (
                        started_at, completed_at, status, candidate_count, ranked_count, ranker_model
                    ) VALUES (?, ?, 'completed', 8, 1, 'codex-ranker')
                    """,
                    (utc_now(), utc_now()),
                )
                connection.execute(
                    """
                    INSERT INTO ranked_narratives (
                        batch_id, rank, representative_narrative_id, title, story_body,
                        ranking_reason, source_narrative_ids_json, created_at
                    ) VALUES (?, 1, 1, 'Power demand', 'Merged power story.',
                              'Specific and actionable.', '[1]', ?)
                    """,
                    (cursor.lastrowid, utc_now()),
                )

            second = dashboard_snapshot(database, "2026-06-02")

            self.assertIn("2026-06-02", second["date_context"]["available_dates"])
            self.assertEqual(second["top_stories"]["ranked_narratives"][0]["title"], "Power demand")


if __name__ == "__main__":
    unittest.main()
