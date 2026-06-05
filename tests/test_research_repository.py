from __future__ import annotations

import _bootstrap

import json
import tempfile
import unittest
from pathlib import Path

from narrative_pipeline.database import connect, initialize, utc_now
from research_market_narratives.repository import batch_context, claim_top_story
from research_market_narratives.service import ResearchResultImporter


class ResearchRepositoryTest(unittest.TestCase):
    def test_claims_todays_top_story_and_persists_markdown_report(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            database = root / "test.db"
            artifact = root / "report.json"
            initialize(database)
            now = utc_now()
            with connect(database) as connection:
                channel_id = connection.execute(
                    "INSERT INTO channels (name, source_url, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    ("Channel", "https://example.com/channel", now, now),
                ).lastrowid
                episode_id = connection.execute(
                    """
                    INSERT INTO episodes (
                        channel_id, external_id, source_url, title, published_at,
                        discovered_at, processing_status
                    ) VALUES (?, 'video-1', 'https://example.com/video', 'Episode', ?, ?, 'processed')
                    """,
                    (channel_id, now, now),
                ).lastrowid
                narrative_id = connection.execute(
                    """
                    INSERT INTO narratives (
                        title, story_body, narrative_date, ranking_status, created_at, updated_at
                    ) VALUES ('Narrative', 'Story body', '2026-06-02', 'ranked', ?, ?)
                    """,
                    (now, now),
                ).lastrowid
                connection.execute(
                    "INSERT INTO narrative_sources (narrative_id, episode_id, evidence_json) VALUES (?, ?, '[]')",
                    (narrative_id, episode_id),
                )
                ranking_batch_id = connection.execute(
                    """
                    INSERT INTO narrative_ranking_batches (
                        started_at, completed_at, status, candidate_count, ranked_count, ranker_model
                    ) VALUES (?, ?, 'completed', 1, 1, 'test')
                    """,
                    (now, now),
                ).lastrowid
                ranked_id = connection.execute(
                    """
                    INSERT INTO ranked_narratives (
                        batch_id, rank, representative_narrative_id, title, story_body,
                        ranking_reason, source_narrative_ids_json, created_at
                    ) VALUES (?, 1, ?, 'Narrative', 'Story body', 'Timely', ?, ?)
                    """,
                    (ranking_batch_id, narrative_id, json.dumps([narrative_id]), now),
                ).lastrowid

            batch_id = claim_top_story(database, "2026-06-02")
            self.assertEqual(batch_context(database, batch_id)["ranked_narrative_id"], ranked_id)
            artifact.write_text(json.dumps({
                "batch_id": batch_id,
                "ranked_narrative_id": ranked_id,
                "report_date": "2026-06-02",
                "title": "Narrative",
                "status": "partially_validated",
                "executive_summary": "Evidence is promising.",
                "narrative_body": "Story body",
                "causal_chain": ["Demand rises.", "Orders rise."],
                "supporting_evidence": ["Evidence."],
                "counter_evidence": ["Risk."],
                "weakest_link": "Timing.",
                "confidence_score": 70,
                "markdown_report": "# Narrative\n\nSolid research report.",
                "evidence_sources": [{"source_type": "web", "title": "Source", "url": "https://example.com/source"}],
                "stock_candidates": [{
                    "rank": 1, "symbol": "vrt", "company": "Vertiv", "exposure_type": "direct",
                    "recommendation_state": "candidate", "why_it_fits": "Power equipment.",
                    "supporting_evidence": ["Evidence."], "counter_evidence": ["Risk."],
                    "key_risk": "Valuation.", "catalyst": "Orders.", "invalidation_condition": "Orders slow.",
                    "entry_condition": "Hold above $300.", "conviction_score": 75,
                }],
            }))
            report_id = ResearchResultImporter(database, root / "reports").import_artifact(artifact)
            with connect(database) as connection:
                report = connection.execute("SELECT markdown_report FROM research_reports WHERE id = ?", (report_id,)).fetchone()
                batch = connection.execute("SELECT artifact_path FROM research_batches WHERE id = ?", (batch_id,)).fetchone()
                symbol = connection.execute("SELECT symbol FROM research_report_stocks WHERE report_id = ?", (report_id,)).fetchone()["symbol"]
            self.assertTrue(Path(batch["artifact_path"]).is_file())
            self.assertEqual(report["markdown_report"], "# Narrative\n\nSolid research report.")
            self.assertEqual(symbol, "VRT")


if __name__ == "__main__":
    unittest.main()
