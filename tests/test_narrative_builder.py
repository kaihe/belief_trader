from __future__ import annotations

import _bootstrap

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from build_market_narratives.repository import trade_date_from
from build_market_narratives.schemas import Narrative, NarrativeExtraction
from build_market_narratives.service import NarrativeBuilder, youtube_video_id
from build_market_narratives.youtube import YouTubeVideo
from narrative_pipeline.database import initialize


class TradeDateTest(unittest.TestCase):
    def test_beijing_morning_upload_maps_to_prior_us_session(self) -> None:
        # Published Beijing 2026-06-03 09:49 (ET 2026-06-02 21:49) recaps the 6/2 session.
        self.assertEqual(trade_date_from("2026-06-03T01:49:04Z"), "2026-06-02")

    def test_after_close_same_day_keeps_session_date(self) -> None:
        # ET 2026-06-02 18:36, after the 16:00 close.
        self.assertEqual(trade_date_from("2026-06-02T22:36:44Z"), "2026-06-02")

    def test_before_close_steps_back_one_day(self) -> None:
        # ET 2026-06-02 09:00, before close -> prior session 2026-06-01 (Mon).
        self.assertEqual(trade_date_from("2026-06-02T13:00:00Z"), "2026-06-01")

    def test_weekend_upload_snaps_to_friday(self) -> None:
        # ET 2026-05-30 23:06 (Saturday) -> Friday 2026-05-29.
        self.assertEqual(trade_date_from("2026-05-31T03:06:21Z"), "2026-05-29")

    def test_empty_published_at_returns_empty(self) -> None:
        self.assertEqual(trade_date_from(""), "")


class FakeExtractor:
    def extract(self, youtube_url: str) -> NarrativeExtraction:
        return NarrativeExtraction(
            video_summary="A sample market discussion.",
            narratives=[
                Narrative(
                    title="Power demand",
                    story_body="Data centers may increase power demand.",
                )
            ],
        )

class FakeMetadataClient:
    def fetch(self, url: str, video_id: str) -> YouTubeVideo:
        return YouTubeVideo(
            video_id=video_id,
            url=url,
            title="Sample video",
            channel_name="Sample channel",
            channel_url="https://www.youtube.com/@sample",
            channel_id="UCsample",
            published_at="2026-05-30T00:00:00+00:00",
        )

    def latest_video_urls(self, channel_id: str, max_results: int = 1) -> list[str]:
        # Newest first, mirroring the YouTube uploads playlist order.
        return [
            "https://www.youtube.com/watch?v=new456",
            "https://www.youtube.com/watch?v=abc123",
        ][:max_results]


class ExplodingExtractor:
    def extract(self, youtube_url: str) -> NarrativeExtraction:
        raise AssertionError("extractor must not be called for an already-processed episode")


class NarrativeBuilderTest(unittest.TestCase):
    def test_accepts_legacy_summary_when_importing_narrative_data(self) -> None:
        extraction = NarrativeExtraction.from_dict(
            {
                "video_summary": "A sample market discussion.",
                "narratives": [{"title": "Power demand", "summary": "A legacy story."}],
            }
        )
        self.assertEqual(extraction.narratives[0].story_body, "A legacy story.")

    def test_migrates_legacy_summary_to_story_body(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "legacy.db"
            connection = sqlite3.connect(database)
            try:
                connection.execute(
                    """
                    CREATE TABLE narratives (
                        id INTEGER PRIMARY KEY,
                        title TEXT NOT NULL,
                        summary TEXT NOT NULL,
                        instruments_json TEXT NOT NULL,
                        catalysts_json TEXT NOT NULL,
                        risks_json TEXT NOT NULL,
                        novelty_score INTEGER NOT NULL,
                        conviction_score INTEGER NOT NULL,
                        actionable INTEGER NOT NULL,
                        research_status TEXT NOT NULL DEFAULT 'pending_research',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO narratives (
                        title, summary, instruments_json, catalysts_json, risks_json,
                        novelty_score, conviction_score, actionable, created_at, updated_at
                    ) VALUES ('Legacy title', 'Legacy story', '[]', '[]', '[]', 0, 0, 1, 'now', 'now')
                    """
                )
                connection.commit()
            finally:
                connection.close()

            initialize(database)

            connection = sqlite3.connect(database)
            try:
                story_body = connection.execute("SELECT story_body FROM narratives").fetchone()[0]
            finally:
                connection.close()
            self.assertEqual(story_body, "Legacy story")

    def test_extracts_video_id(self) -> None:
        self.assertEqual(youtube_video_id("https://www.youtube.com/watch?v=abc123"), "abc123")
        self.assertEqual(youtube_video_id("https://youtu.be/abc123"), "abc123")

    def test_rejects_non_youtube_url(self) -> None:
        with self.assertRaises(ValueError):
            youtube_video_id("https://example.com/watch?v=abc123")

    def test_writes_extraction_artifact(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            output = NarrativeBuilder(
                FakeExtractor(),
                Path(directory),
                Path(directory) / "test.db",
                FakeMetadataClient(),
            ).build(
                "https://www.youtube.com/watch?v=abc123"
            )
            payload = json.loads(output.read_text())
            self.assertEqual(payload["video_id"], "abc123")
            self.assertEqual(payload["narratives"][0]["title"], "Power demand")
            self.assertEqual(payload["narratives"][0]["story_body"], "Data centers may increase power demand.")
            connection = sqlite3.connect(Path(directory) / "test.db")
            try:
                channel = connection.execute("SELECT name, external_id FROM channels").fetchone()
                narrative = connection.execute(
                    "SELECT title, story_body, narrative_date, research_status FROM narratives"
                ).fetchone()
                episode = connection.execute(
                    "SELECT published_at, trade_date, source_age_hours_at_processing FROM episodes"
                ).fetchone()
            finally:
                connection.close()
            self.assertEqual(channel, ("Sample channel", "UCsample"))
            self.assertEqual(
                narrative,
                ("Power demand", "Data centers may increase power demand.", "2026-05-29", "pending_research"),
            )
            self.assertEqual(episode[0], "2026-05-30T00:00:00+00:00")
            self.assertEqual(episode[1], "2026-05-29")
            self.assertGreater(episode[2], 0)

    def test_poll_channels_processes_only_most_recent_episode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            builder = NarrativeBuilder(
                FakeExtractor(),
                Path(directory),
                Path(directory) / "test.db",
                FakeMetadataClient(),
            )
            # Seed the channel with an older episode; only the newest upload should be polled.
            builder.build("https://www.youtube.com/watch?v=abc123")
            outputs = builder.poll_channels()
            self.assertEqual(len(outputs), 1)
            self.assertTrue(outputs[0].name.endswith("_new456.json"))
            # Re-polling finds the most recent episode already processed and extracts nothing.
            self.assertEqual(builder.poll_channels(), [])

    def test_build_skips_extraction_for_processed_episode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            url = "https://www.youtube.com/watch?v=abc123"
            first = NarrativeBuilder(
                FakeExtractor(), Path(directory), Path(directory) / "test.db", FakeMetadataClient()
            ).build(url)
            # A second build must short-circuit on the DB record without calling Gemini.
            second = NarrativeBuilder(
                ExplodingExtractor(), Path(directory), Path(directory) / "test.db", FakeMetadataClient()
            ).build(url)
            self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
