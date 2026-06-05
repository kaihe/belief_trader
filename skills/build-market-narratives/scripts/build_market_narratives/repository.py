from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from build_market_narratives.schemas import NarrativeExtraction
from build_market_narratives.youtube import YouTubeVideo
from narrative_pipeline.database import connect, initialize, utc_now

US_MARKET_TZ = ZoneInfo("America/New_York")
US_MARKET_CLOSE_HOUR = 16  # 16:00 ET regular-session close


def enabled_channels(path: Path) -> list[dict]:
    initialize(path)
    with connect(path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                "SELECT id, name, external_id, source_url FROM channels WHERE enabled = 1 ORDER BY id"
            ).fetchall()
        ]


def known_episode(path: Path, video_id: str) -> bool:
    initialize(path)
    with connect(path) as connection:
        return connection.execute(
            "SELECT 1 FROM episodes WHERE platform = 'youtube' AND external_id = ?",
            (video_id,),
        ).fetchone() is not None


def processed_episode_artifact(path: Path, video_id: str) -> str | None:
    """Return the stored artifact path when this episode is already processed, else None.

    Used to short-circuit before any Gemini call so processed episodes are never re-extracted.
    """
    initialize(path)
    with connect(path) as connection:
        row = connection.execute(
            "SELECT artifact_path FROM episodes "
            "WHERE platform = 'youtube' AND external_id = ? AND processing_status = 'processed'",
            (video_id,),
        ).fetchone()
    return row["artifact_path"] if row and row["artifact_path"] else None


def trade_date_from(published_at: str) -> str:
    """Trace a publish timestamp to the US trading session it recaps.

    Channels upload after the US close, so an episode published in the Beijing morning
    recaps the prior US session. We convert the publish time to US Eastern, step back a
    day when it lands before the 16:00 close (that session has not finished), then snap
    weekends to the preceding Friday. Holidays are not modeled.
    """
    if not published_at:
        return ""
    dt = datetime.fromisoformat(published_at.replace("Z", "+00:00")).astimezone(US_MARKET_TZ)
    day = dt.date()
    if dt.hour < US_MARKET_CLOSE_HOUR:
        day -= timedelta(days=1)
    while day.weekday() >= 5:  # Saturday=5, Sunday=6
        day -= timedelta(days=1)
    return day.isoformat()


def save_extraction(
    path: Path,
    video: YouTubeVideo,
    extraction: NarrativeExtraction,
    artifact_path: Path,
) -> list[int]:
    initialize(path)
    now = utc_now()
    with connect(path) as connection:
        channel_id = _upsert_channel(connection, video, now)
        episode_id = _upsert_episode(connection, channel_id, video, extraction.video_summary, artifact_path, now)
        existing_ids = [
            row["narrative_id"]
            for row in connection.execute(
                "SELECT narrative_id FROM narrative_sources WHERE episode_id = ?",
                (episode_id,),
            )
        ]
        if existing_ids:
            return existing_ids
        narrative_ids = []
        for narrative in extraction.narratives:
            cursor = _insert_narrative(
                connection,
                narrative.title,
                narrative.story_body,
                trade_date_from(video.published_at),
                now,
            )
            narrative_id = cursor.lastrowid
            connection.execute(
                "INSERT INTO narrative_sources (narrative_id, episode_id, evidence_json) VALUES (?, ?, ?)",
                (
                    narrative_id,
                    episode_id,
                    "[]",
                ),
            )
            narrative_ids.append(narrative_id)
        return narrative_ids


def _upsert_channel(connection, video: YouTubeVideo, now: str) -> int:
    connection.execute(
        """
        INSERT INTO channels (name, source_url, external_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(source_url) DO UPDATE SET
            name = excluded.name, external_id = excluded.external_id, updated_at = excluded.updated_at
        """,
        (video.channel_name, video.channel_url, video.channel_id, now, now),
    )
    return connection.execute("SELECT id FROM channels WHERE source_url = ?", (video.channel_url,)).fetchone()["id"]


def _upsert_episode(connection, channel_id: int, video: YouTubeVideo, summary: str, artifact: Path, now: str) -> int:
    connection.execute(
        """
        INSERT INTO episodes (
            channel_id, external_id, source_url, title, discovered_at, processed_at,
            processing_status, video_summary, artifact_path, published_at, trade_date,
            source_age_hours_at_processing
        ) VALUES (?, ?, ?, ?, ?, ?, 'processed', ?, ?, ?, ?, ?)
        ON CONFLICT(platform, external_id) DO UPDATE SET
            channel_id = excluded.channel_id, source_url = excluded.source_url,
            title = excluded.title, processed_at = excluded.processed_at,
            processing_status = excluded.processing_status, video_summary = excluded.video_summary,
            artifact_path = excluded.artifact_path, published_at = excluded.published_at,
            trade_date = excluded.trade_date,
            source_age_hours_at_processing = excluded.source_age_hours_at_processing
        """,
        (
            channel_id, video.video_id, video.url, video.title, now, now, summary,
            str(artifact), video.published_at, trade_date_from(video.published_at),
            video.source_age_hours(),
        ),
    )
    return connection.execute(
        "SELECT id FROM episodes WHERE platform = 'youtube' AND external_id = ?",
        (video.video_id,),
    ).fetchone()["id"]


def _insert_narrative(connection, title: str, story_body: str, narrative_date: str, now: str):
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(narratives)")}
    if "summary" in columns:
        return connection.execute(
            """
            INSERT INTO narratives (
                title, story_body, narrative_date, summary, instruments_json, catalysts_json,
                risks_json, novelty_score, conviction_score, actionable,
                research_status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, '[]', '[]', '[]', 0, 0, 1, 'pending_research', ?, ?)
            """,
            (title, story_body, narrative_date, story_body, now, now),
        )
    return connection.execute(
        """
        INSERT INTO narratives (
            title, story_body, narrative_date, research_status, created_at, updated_at
        ) VALUES (?, ?, ?, 'pending_research', ?, ?)
        """,
        (title, story_body, narrative_date, now, now),
    )
