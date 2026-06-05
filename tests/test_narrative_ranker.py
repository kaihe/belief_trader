from __future__ import annotations

import _bootstrap

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from narrative_pipeline.database import initialize, utc_now
from rank_market_narratives.repository import batch_context, claim_pending_narratives, recent_top_stories
from rank_market_narratives.schemas import RankingResult
from rank_market_narratives.service import RankingResultImporter
from research_market_narratives.repository import claim_top_story


class NarrativeRankerTest(unittest.TestCase):
    def test_claims_only_unranked_narratives_in_the_requested_date_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            now = utc_now()
            connection = sqlite3.connect(database)
            try:
                for narrative_date in ("2026-05-31", "2026-06-01", "2026-06-02"):
                    connection.execute(
                        """
                        INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (narrative_date, f"{narrative_date} story", narrative_date, now, now),
                    )
                connection.commit()
            finally:
                connection.close()

            batch_id = claim_pending_narratives(
                database,
                since_date="2026-06-01",
                until_date="2026-06-01",
            )
            connection = sqlite3.connect(database)
            try:
                batch = connection.execute(
                    """
                    SELECT candidate_count, filter_since_date, filter_until_date
                    FROM narrative_ranking_batches WHERE id = ?
                    """,
                    (batch_id,),
                ).fetchone()
                statuses = connection.execute(
                    "SELECT narrative_date, ranking_status FROM narratives ORDER BY narrative_date"
                ).fetchall()
            finally:
                connection.close()
            self.assertEqual(batch, (1, "2026-06-01", "2026-06-01"))
            self.assertEqual(statuses, [
                ("2026-05-31", "pending_ranking"),
                ("2026-06-01", "ranking"),
                ("2026-06-02", "pending_ranking"),
            ])

    def test_rejects_inverted_date_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "since_date must not be after until_date"):
                claim_pending_narratives(
                    Path(directory) / "test.db",
                    since_date="2026-06-02",
                    until_date="2026-06-01",
                )

    def test_validates_one_to_five_consecutive_ranked_narratives(self) -> None:
        result = RankingResult.from_dict({
            "ranked_narratives": [
                {
                    "rank": 1,
                    "title": "Power demand",
                    "story_body": "Data centers may increase grid investment.",
                    "ranking_reason": "Specific and timely.",
                    "source_narrative_ids": [1, 2],
                }
            ]
        })
        self.assertEqual(result.ranked_narratives[0].source_narrative_ids, [1, 2])
        with self.assertRaises(ValueError):
            RankingResult.from_dict({"ranked_narratives": []})

    def test_merges_sources_and_hands_only_winners_to_research(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            artifact = Path(directory) / "ranking.json"
            initialize(database)
            now = utc_now()
            connection = sqlite3.connect(database)
            try:
                channel_id = connection.execute(
                    "INSERT INTO channels (name, source_url, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    ("Channel", "https://example.com/channel", now, now),
                ).lastrowid
                narrative_ids = []
                for number, title in enumerate(("AI grid demand", "Data-center electricity", "Oil supply"), start=1):
                    narrative_date = f"2026-06-0{number}"
                    episode_id = connection.execute(
                        """
                        INSERT INTO episodes (
                            channel_id, external_id, source_url, title, published_at,
                            discovered_at, processing_status
                        ) VALUES (?, ?, ?, ?, ?, ?, 'processed')
                        """,
                        (
                            channel_id,
                            f"video-{number}",
                            f"https://example.com/video-{number}",
                            title,
                            narrative_date,
                            now,
                        ),
                    ).lastrowid
                    narrative_id = connection.execute(
                        """
                        INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (title, f"{title} story", narrative_date, now, now),
                    ).lastrowid
                    narrative_ids.append(narrative_id)
                    connection.execute(
                        "INSERT INTO narrative_sources (narrative_id, episode_id, evidence_json) VALUES (?, ?, '[]')",
                        (narrative_id, episode_id),
                    )
                connection.commit()
            finally:
                connection.close()

            ranking_batch_id = claim_pending_narratives(database, anchor_date="2026-06-03")
            self.assertEqual(len(batch_context(database, ranking_batch_id)), 3)
            artifact.write_text(json.dumps({
                "batch_id": ranking_batch_id,
                "candidate_narrative_ids": narrative_ids,
                "ranked_narratives": [
                    {
                        "rank": 1,
                        "title": "Data-center grid demand",
                        "story_body": "Data-center electricity demand may increase grid investment.",
                        "ranking_reason": "Two episodes describe the same actionable causal chain.",
                        "source_narrative_ids": narrative_ids[:2],
                    }
                ],
            }))
            RankingResultImporter(database).import_artifact(artifact)

            connection = sqlite3.connect(database)
            try:
                statuses = connection.execute(
                    "SELECT ranking_status, research_status FROM narratives ORDER BY id"
                ).fetchall()
                source_count = connection.execute(
                    "SELECT COUNT(*) FROM narrative_sources WHERE narrative_id = ?", (narrative_ids[0],)
                ).fetchone()[0]
                representative_date = connection.execute(
                    "SELECT narrative_date FROM narratives WHERE id = ?", (narrative_ids[0],)
                ).fetchone()[0]
            finally:
                connection.close()
            self.assertEqual(statuses, [
                ("ranked", "pending_research"),
                ("skipped", "skipped"),
                ("skipped", "skipped"),
            ])
            self.assertEqual(source_count, 2)
            self.assertEqual(representative_date, "2026-06-02")
            # Research claims by the representative's trade day, not the batch run-date.
            research_batch_id = claim_top_story(database, "2026-06-02")
            self.assertGreater(research_batch_id, 0)

    def test_default_window_excludes_narratives_older_than_three_days(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            now = utc_now()
            connection = sqlite3.connect(database)
            try:
                for narrative_date in ("2026-05-30", "2026-06-03"):
                    connection.execute(
                        "INSERT INTO narratives (title, story_body, narrative_date, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                        (narrative_date, "story", narrative_date, now, now),
                    )
                connection.commit()
            finally:
                connection.close()

            batch_id = claim_pending_narratives(database, anchor_date="2026-06-04")

            connection = sqlite3.connect(database)
            try:
                batch = connection.execute(
                    "SELECT candidate_count, filter_since_date, filter_until_date FROM narrative_ranking_batches WHERE id = ?",
                    (batch_id,),
                ).fetchone()
                statuses = connection.execute(
                    "SELECT narrative_date, ranking_status FROM narratives ORDER BY narrative_date"
                ).fetchall()
            finally:
                connection.close()
            self.assertEqual(batch, (1, "2026-06-02", "2026-06-04"))
            self.assertEqual(statuses, [
                ("2026-05-30", "pending_ranking"),
                ("2026-06-03", "ranking"),
            ])


    def test_recent_top_stories_surfaces_prior_winners_in_window(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            now = utc_now()
            connection = sqlite3.connect(database)
            try:
                # A prior winner inside the 7-day awareness window, and one outside it.
                in_window = connection.execute(
                    "INSERT INTO narratives (title, story_body, narrative_date, ranking_status, research_status, created_at, updated_at) "
                    "VALUES ('Recent topic', 'body', '2026-05-30', 'ranked', 'researched', ?, ?)",
                    (now, now),
                ).lastrowid
                stale = connection.execute(
                    "INSERT INTO narratives (title, story_body, narrative_date, ranking_status, research_status, created_at, updated_at) "
                    "VALUES ('Old topic', 'body', '2026-05-10', 'ranked', 'researched', ?, ?)",
                    (now, now),
                ).lastrowid
                prior_batch = connection.execute(
                    "INSERT INTO narrative_ranking_batches (started_at, status, candidate_count, ranker_model, filter_since_date, filter_until_date) "
                    "VALUES (?, 'completed', 2, 'test', '2026-05-08', '2026-05-30')",
                    (now,),
                ).lastrowid
                for rank, nid, title in ((1, in_window, "Recent topic"), (2, stale, "Old topic")):
                    connection.execute(
                        "INSERT INTO ranked_narratives (batch_id, rank, representative_narrative_id, title, story_body, ranking_reason, source_narrative_ids_json, created_at) "
                        "VALUES (?, ?, ?, ?, 'body', 'reason', '[]', ?)",
                        (prior_batch, rank, nid, title, now),
                    )
                # The current batch ranking trade day 2026-06-03.
                current_batch = connection.execute(
                    "INSERT INTO narrative_ranking_batches (started_at, status, candidate_count, ranker_model, filter_since_date, filter_until_date) "
                    "VALUES (?, 'running', 1, 'test', '2026-06-01', '2026-06-03')",
                    (now,),
                ).lastrowid
                connection.commit()
            finally:
                connection.close()

            stories = recent_top_stories(database, current_batch, awareness_days=7)

            # 2026-05-30 is within 7 days of 2026-06-03; 2026-05-10 is not.
            titles = [s["title"] for s in stories]
            self.assertEqual(titles, ["Recent topic"])


if __name__ == "__main__":
    unittest.main()
