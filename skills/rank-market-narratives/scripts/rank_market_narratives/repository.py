from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from narrative_pipeline.database import connect, initialize, utc_now

DEFAULT_WINDOW_DAYS = 3
AWARENESS_DAYS = 7
_ET = ZoneInfo("America/New_York")


def claim_pending_narratives(
    path: Path,
    worker: str = "codex-ranker",
    since_date: str | None = None,
    until_date: str | None = None,
    window_days: int = DEFAULT_WINDOW_DAYS,
    anchor_date: str | date | None = None,
) -> int:
    since_date = _optional_iso_date(since_date, "since_date")
    until_date = _optional_iso_date(until_date, "until_date")
    # No explicit range => roll a window (default 3 days) ending on the anchor
    # trade day (defaults to today). e.g. anchor 2026-06-03 => 2026-06-01..2026-06-03.
    if since_date is None and until_date is None:
        anchor = _resolve_anchor(anchor_date)
        since_date = (anchor - timedelta(days=window_days - 1)).isoformat()
        until_date = anchor.isoformat()
    if since_date and until_date and since_date > until_date:
        raise ValueError("since_date must not be after until_date")
    initialize(path)
    now = utc_now()
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        narrative_ids = _ids_in_window(connection, "pending_ranking", since_date, until_date)
        if not narrative_ids:
            raise ValueError("a ranking job requires at least one unranked narrative")
        cursor = connection.execute(
            """
            INSERT INTO narrative_ranking_batches (
                started_at, status, candidate_count, ranker_model,
                filter_since_date, filter_until_date
            ) VALUES (?, 'running', ?, ?, ?, ?)
            """,
            (now, len(narrative_ids), worker, since_date, until_date),
        )
        batch_id = cursor.lastrowid
        connection.executemany(
            "INSERT INTO narrative_ranking_batch_narratives (batch_id, narrative_id) VALUES (?, ?)",
            [(batch_id, narrative_id) for narrative_id in narrative_ids],
        )
        connection.executemany(
            "UPDATE narratives SET ranking_status = 'ranking', updated_at = ? WHERE id = ?",
            [(now, narrative_id) for narrative_id in narrative_ids],
        )
        return batch_id


def _ids_in_window(connection, status: str, since_date: str | None, until_date: str | None) -> list[int]:
    filters = ["ranking_status = ?"]
    parameters: list[str] = [status]
    if since_date:
        filters.append("narrative_date >= ?")
        parameters.append(since_date)
    if until_date:
        filters.append("narrative_date <= ?")
        parameters.append(until_date)
    return [
        row["id"]
        for row in connection.execute(
            f"SELECT id FROM narratives WHERE {' AND '.join(filters)} ORDER BY id",
            parameters,
        ).fetchall()
    ]


def _resolve_anchor(anchor_date: str | date | None) -> date:
    if anchor_date is None:
        return datetime.now(_ET).date()
    if isinstance(anchor_date, date):
        return anchor_date
    return date.fromisoformat(anchor_date)


def _optional_iso_date(value: str | None, field_name: str) -> str | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as error:
        raise ValueError(f"{field_name} must use YYYY-MM-DD format") from error


def batch_narrative_ids(path: Path, batch_id: int) -> list[int]:
    initialize(path)
    with connect(path) as connection:
        return [
            row["narrative_id"]
            for row in connection.execute(
                """
                SELECT narrative_id FROM narrative_ranking_batch_narratives
                WHERE batch_id = ? ORDER BY narrative_id
                """,
                (batch_id,),
            ).fetchall()
        ]


def batch_context(path: Path, batch_id: int) -> list[dict]:
    initialize(path)
    with connect(path) as connection:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT n.id, n.title, n.story_body, n.narrative_date, e.published_at,
                       e.source_age_hours_at_processing, e.title AS episode_title,
                       c.name AS channel_name
                FROM narrative_ranking_batch_narratives rbn
                JOIN narratives n ON n.id = rbn.narrative_id
                JOIN narrative_sources ns ON ns.narrative_id = n.id
                JOIN episodes e ON e.id = ns.episode_id
                JOIN channels c ON c.id = e.channel_id
                WHERE rbn.batch_id = ?
                ORDER BY e.published_at DESC, n.id
                """,
                (batch_id,),
            ).fetchall()
        ]


def recent_top_stories(path: Path, batch_id: int, awareness_days: int = AWARENESS_DAYS) -> list[dict]:
    """Top stories already chosen in the days leading up to this batch's trade day,
    surfaced as read-only context so the ranker can avoid re-selecting a topic that has
    already been researched (research is expensive). These are NOT claimed or re-ranked."""
    initialize(path)
    with connect(path) as connection:
        batch = connection.execute(
            "SELECT filter_until_date FROM narrative_ranking_batches WHERE id = ?",
            (batch_id,),
        ).fetchone()
        until = (batch["filter_until_date"] if batch else None) or _resolve_anchor(None).isoformat()
        since = (date.fromisoformat(until) - timedelta(days=awareness_days)).isoformat()
        rows = connection.execute(
            """
            SELECT rn.batch_id, rn.rank, rn.title, n.narrative_date,
                   rn.ranking_reason, n.research_status
            FROM ranked_narratives rn
            JOIN narratives n ON n.id = rn.representative_narrative_id
            WHERE n.narrative_date BETWEEN ? AND ?
              AND rn.batch_id != ?
            ORDER BY n.narrative_date DESC, rn.rank
            """,
            (since, until, batch_id),
        ).fetchall()
        return [dict(row) for row in rows]


def complete_batch(path: Path, batch_id: int, raw_result: str, ranked_narratives: list[dict], artifact_path: Path) -> None:
    now = utc_now()
    claimed_ids = batch_narrative_ids(path, batch_id)
    selected_ids = {source_id for item in ranked_narratives for source_id in item["source_narrative_ids"]}
    if not selected_ids.issubset(set(claimed_ids)):
        raise ValueError("ranking result references narratives outside the claimed batch")
    with connect(path) as connection:
        batch = connection.execute(
            "SELECT status FROM narrative_ranking_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if not batch or batch["status"] != "running":
            raise ValueError("ranking batch is not running")
        connection.executemany(
            """
            UPDATE narratives
            SET ranking_status = 'skipped', research_status = 'skipped', updated_at = ?
            WHERE id = ?
            """,
            [(now, narrative_id) for narrative_id in claimed_ids],
        )
        for narrative in ranked_narratives:
            representative_id = narrative["source_narrative_ids"][0]
            connection.execute(
                """
                UPDATE narratives
                SET title = ?, story_body = ?, ranking_status = 'ranked',
                    research_status = 'pending_research', updated_at = ?
                WHERE id = ?
                """,
                (narrative["title"], narrative["story_body"], now, representative_id),
            )
            connection.execute(
                """
                INSERT OR IGNORE INTO narrative_sources (narrative_id, episode_id, evidence_json)
                SELECT ?, episode_id, evidence_json FROM narrative_sources
                WHERE narrative_id IN ({})
                """.format(",".join("?" for _ in narrative["source_narrative_ids"])),
                (representative_id, *narrative["source_narrative_ids"]),
            )
            connection.execute(
                """
                UPDATE narratives
                SET narrative_date = (
                    SELECT MAX(narrative_date) FROM narratives
                    WHERE id IN ({})
                )
                WHERE id = ?
                """.format(",".join("?" for _ in narrative["source_narrative_ids"])),
                (*narrative["source_narrative_ids"], representative_id),
            )
            connection.execute(
                """
                INSERT INTO ranked_narratives (
                    batch_id, rank, representative_narrative_id, title, story_body,
                    ranking_reason, source_narrative_ids_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id, narrative["rank"], representative_id, narrative["title"],
                    narrative["story_body"], narrative["ranking_reason"],
                    json.dumps(narrative["source_narrative_ids"]), now,
                ),
            )
        connection.execute(
            """
            UPDATE narrative_ranking_batches
            SET completed_at = ?, status = 'completed', ranked_count = ?,
                raw_result = ?, artifact_path = ?
            WHERE id = ?
            """,
            (now, len(ranked_narratives), raw_result, str(artifact_path), batch_id),
        )


def discard_batch(path: Path, batch_id: int) -> None:
    initialize(path)
    now = utc_now()
    with connect(path) as connection:
        connection.execute("DELETE FROM ranked_narratives WHERE batch_id = ?", (batch_id,))
        connection.execute(
            "UPDATE narrative_ranking_batches SET status = 'failed', completed_at = ? WHERE id = ?",
            (now, batch_id),
        )
        connection.execute(
            """
            UPDATE narratives
            SET ranking_status = 'pending_ranking', research_status = 'pending_research', updated_at = ?
            WHERE id IN (
                SELECT narrative_id FROM narrative_ranking_batch_narratives WHERE batch_id = ?
            )
            """,
            (now, batch_id),
        )
