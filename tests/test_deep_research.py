from __future__ import annotations

import _bootstrap

import json
import tempfile
import unittest
from pathlib import Path

from narrative_pipeline.database import connect, initialize, utc_now
from research_market_narratives.config import DeepResearchConfig
from research_market_narratives.repository import claim_top_story, evidence_count, record_evidence
from research_market_narratives.web import WebResearchClient


class _StubClient(WebResearchClient):
    """WebResearchClient with the network swapped out for fixtures."""

    def search(self, query: str) -> list[tuple[str, str]]:
        return [
            ("Result A", "https://example.com/a"),
            ("Result B", "https://example.com/b"),
            ("Result C", "https://example.com/c"),
        ]

    def fetch_excerpt(self, url: str) -> str:
        return f"excerpt for {url}"


class DeepResearchConfigTest(unittest.TestCase):
    def test_defaults_when_no_file(self) -> None:
        config = DeepResearchConfig.load(Path("does-not-exist.json"))
        self.assertEqual(config.max_iterations, 4)
        self.assertEqual(config.synthesis_model, "claude-opus-4-8")

    def test_overlays_known_keys_and_ignores_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"max_iterations": 9, "research_model": "x", "bogus": 1}))
            config = DeepResearchConfig.load(path)
            self.assertEqual(config.max_iterations, 9)
            self.assertEqual(config.research_model, "x")
            self.assertEqual(config.min_sources, 5)  # untouched default

    def test_rejects_bad_types(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps({"max_iterations": "lots"}))
            with self.assertRaises(ValueError):
                DeepResearchConfig.load(path)


class WebClientConfigTest(unittest.TestCase):
    def test_from_config_caps_pages_and_dedups(self) -> None:
        config = DeepResearchConfig.load(Path("does-not-exist.json"))
        client = _StubClient.from_config(config)
        self.assertEqual(client.max_excerpt_chars, config.max_excerpt_chars)
        evidence = client.collect(["q1", "q2"])
        # Same three URLs per query -> deduped to three unique pages.
        self.assertEqual(len(evidence), 3)
        self.assertEqual({e["url"] for e in evidence}, {
            "https://example.com/a", "https://example.com/b", "https://example.com/c",
        })
        self.assertEqual(evidence[0]["source_type"], "web_page")


class RecordEvidenceTest(unittest.TestCase):
    def test_records_idempotently(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            batch_id = _seed_running_batch(database)
            evidence = [
                {"source_type": "web_page", "title": "A", "url": "https://example.com/a", "query": "q", "excerpt": "x"},
                {"source_type": "web_page", "title": "B", "url": "https://example.com/b", "query": "q", "excerpt": "y"},
            ]
            self.assertEqual(record_evidence(database, batch_id, evidence), 2)
            # Re-recording the same URLs adds nothing.
            self.assertEqual(record_evidence(database, batch_id, evidence), 0)
            self.assertEqual(evidence_count(database, batch_id), 2)

    def test_rejects_non_running_batch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "test.db"
            initialize(database)
            with self.assertRaises(ValueError):
                record_evidence(database, 999, [{"title": "A", "url": "https://example.com/a"}])


def _seed_running_batch(database: Path) -> int:
    initialize(database)
    now = utc_now()
    with connect(database) as connection:
        channel_id = connection.execute(
            "INSERT INTO channels (name, source_url, created_at, updated_at) VALUES (?, ?, ?, ?)",
            ("Channel", "https://example.com/channel", now, now),
        ).lastrowid
        episode_id = connection.execute(
            """
            INSERT INTO episodes (channel_id, external_id, source_url, title, published_at, discovered_at, processing_status)
            VALUES (?, 'video-1', 'https://example.com/video', 'Episode', ?, ?, 'processed')
            """,
            (channel_id, now, now),
        ).lastrowid
        narrative_id = connection.execute(
            """
            INSERT INTO narratives (title, story_body, narrative_date, ranking_status, created_at, updated_at)
            VALUES ('Narrative', 'Story body', '2026-06-02', 'ranked', ?, ?)
            """,
            (now, now),
        ).lastrowid
        connection.execute(
            "INSERT INTO narrative_sources (narrative_id, episode_id, evidence_json) VALUES (?, ?, '[]')",
            (narrative_id, episode_id),
        )
        ranking_batch_id = connection.execute(
            """
            INSERT INTO narrative_ranking_batches (started_at, completed_at, status, candidate_count, ranked_count, ranker_model)
            VALUES (?, ?, 'completed', 1, 1, 'test')
            """,
            (now, now),
        ).lastrowid
        connection.execute(
            """
            INSERT INTO ranked_narratives (batch_id, rank, representative_narrative_id, title, story_body, ranking_reason, source_narrative_ids_json, created_at)
            VALUES (?, 1, ?, 'Narrative', 'Story body', 'Timely', ?, ?)
            """,
            (ranking_batch_id, narrative_id, json.dumps([narrative_id]), now),
        )
    return claim_top_story(database, "2026-06-02", "claude-haiku-4-5", "claude-opus-4-8")


if __name__ == "__main__":
    unittest.main()
