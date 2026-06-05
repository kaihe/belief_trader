from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from narrative_pipeline.database import connect, initialize, utc_now


def claim_top_story(
    path: Path,
    report_date: str | None = None,
    research_model: str = "codex-deep-research",
    synthesis_model: str | None = None,
) -> int:
    initialize(path)
    report_date = _iso_date(report_date)
    synthesis_model = synthesis_model or research_model
    now = utc_now()
    with connect(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        story = connection.execute(
            """
            SELECT rn.id, rn.representative_narrative_id
            FROM ranked_narratives rn
            JOIN narratives n ON n.id = rn.representative_narrative_id
            WHERE n.narrative_date = ?
              AND n.research_status = 'pending_research'
            ORDER BY rn.rank, rn.id
            LIMIT 1
            """,
            (report_date,),
        ).fetchone()
        if not story:
            raise ValueError(f"no pending ranked top story is available for {report_date}")
        cursor = connection.execute(
            """
            INSERT INTO research_batches (
                ranked_narrative_id, started_at, status, narrative_count, research_model, synthesis_model
            ) VALUES (?, ?, 'running', 1, ?, ?)
            """,
            (story["id"], now, research_model, synthesis_model),
        )
        batch_id = cursor.lastrowid
        connection.execute(
            "INSERT INTO research_batch_narratives (batch_id, narrative_id) VALUES (?, ?)",
            (batch_id, story["representative_narrative_id"]),
        )
        connection.execute(
            "UPDATE narratives SET research_status = 'researching', updated_at = ? WHERE id = ?",
            (now, story["representative_narrative_id"]),
        )
        return batch_id


def batch_context(path: Path, batch_id: int) -> dict:
    initialize(path)
    with connect(path) as connection:
        story = connection.execute(
            """
            SELECT rb.id AS batch_id, rn.id AS ranked_narrative_id, rn.rank, rn.title,
                   rn.story_body, rn.ranking_reason, rn.source_narrative_ids_json,
                   n.narrative_date,
                   n.narrative_date AS ranking_date
            FROM research_batches rb
            JOIN ranked_narratives rn ON rn.id = rb.ranked_narrative_id
            JOIN narratives n ON n.id = rn.representative_narrative_id
            WHERE rb.id = ?
            """,
            (batch_id,),
        ).fetchone()
        if not story:
            raise ValueError("research batch does not exist")
        sources = [
            dict(row)
            for row in connection.execute(
                """
                SELECT e.title AS episode_title, e.source_url, e.published_at,
                       e.source_age_hours_at_processing, c.name AS channel_name
                FROM ranked_narratives rn
                JOIN narrative_sources ns ON ns.narrative_id = rn.representative_narrative_id
                JOIN episodes e ON e.id = ns.episode_id
                JOIN channels c ON c.id = e.channel_id
                WHERE rn.id = ?
                ORDER BY e.published_at DESC
                """,
                (story["ranked_narrative_id"],),
            ).fetchall()
        ]
    payload = dict(story)
    payload["source_narrative_ids"] = json.loads(payload.pop("source_narrative_ids_json"))
    payload["source_episodes"] = sources
    return payload


def record_evidence(path: Path, batch_id: int, evidence_sources: list[dict]) -> int:
    """Persist webpage evidence for a running batch; idempotent on (batch_id, url).

    Returns the number of newly stored sources so a deep-research round can tell
    whether it actually added anything (a convergence signal).
    """
    initialize(path)
    now = utc_now()
    with connect(path) as connection:
        batch = connection.execute(
            "SELECT status FROM research_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if not batch or batch["status"] != "running":
            raise ValueError("research batch is not running")
        before = connection.execute(
            "SELECT COUNT(*) AS count FROM evidence_sources WHERE batch_id = ?", (batch_id,)
        ).fetchone()["count"]
        connection.executemany(
            """
            INSERT OR IGNORE INTO evidence_sources (
                batch_id, source_type, title, url, published_at, fetched_at, query, excerpt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    batch_id, source.get("source_type", "web_page"), source["title"], source["url"],
                    source.get("published_at"), now, source.get("query"), source.get("excerpt"),
                )
                for source in evidence_sources
            ],
        )
        after = connection.execute(
            "SELECT COUNT(*) AS count FROM evidence_sources WHERE batch_id = ?", (batch_id,)
        ).fetchone()["count"]
        return after - before


def evidence_count(path: Path, batch_id: int) -> int:
    initialize(path)
    with connect(path) as connection:
        return connection.execute(
            "SELECT COUNT(*) AS count FROM evidence_sources WHERE batch_id = ?", (batch_id,)
        ).fetchone()["count"]


def complete_batch(path: Path, batch_id: int, report: dict, evidence_sources: list[dict], markdown_path: Path, raw_result: str) -> int:
    initialize(path)
    now = utc_now()
    with connect(path) as connection:
        batch = connection.execute(
            "SELECT status, ranked_narrative_id FROM research_batches WHERE id = ?",
            (batch_id,),
        ).fetchone()
        if not batch or batch["status"] != "running":
            raise ValueError("research batch is not running")
        if batch["ranked_narrative_id"] != report["ranked_narrative_id"]:
            raise ValueError("ranked_narrative_id does not match the claimed top story")
        connection.executemany(
            """
            INSERT OR IGNORE INTO evidence_sources (
                batch_id, source_type, title, url, published_at, fetched_at, query, excerpt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    batch_id, source["source_type"], source["title"], source["url"],
                    source.get("published_at"), now, source.get("query"), source.get("excerpt"),
                )
                for source in evidence_sources
            ],
        )
        cursor = connection.execute(
            """
            INSERT INTO research_reports (
                batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                batch_id, report["ranked_narrative_id"], report["report_date"], now, report["markdown_report"],
            ),
        )
        report_id = cursor.lastrowid
        for stock in report["stock_candidates"]:
            connection.execute(
                """
                INSERT INTO research_report_stocks (
                    report_id, rank, symbol, company, exposure_type, recommendation_state,
                    why_it_fits, supporting_evidence_json, counter_evidence_json, key_risk,
                    catalyst, invalidation_condition, entry_condition, conviction_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id, stock["rank"], stock["symbol"], stock["company"], stock["exposure_type"],
                    stock["recommendation_state"], stock["why_it_fits"],
                    json.dumps(stock["supporting_evidence"], ensure_ascii=False),
                    json.dumps(stock["counter_evidence"], ensure_ascii=False), stock["key_risk"],
                    stock["catalyst"], stock["invalidation_condition"], stock["entry_condition"],
                    stock["conviction_score"], now,
                ),
            )
        connection.execute(
            "UPDATE research_batches SET completed_at = ?, status = 'completed', raw_research = ?, artifact_path = ? WHERE id = ?",
            (now, raw_result, str(markdown_path), batch_id),
        )
        connection.execute(
            """
            UPDATE narratives SET research_status = 'researched', updated_at = ?
            WHERE id IN (SELECT narrative_id FROM research_batch_narratives WHERE batch_id = ?)
            """,
            (now, batch_id),
        )
        return report_id


def discard_batch(path: Path, batch_id: int) -> None:
    initialize(path)
    with connect(path) as connection:
        connection.execute("UPDATE research_batches SET status = 'failed', completed_at = ? WHERE id = ?", (utc_now(), batch_id))
        connection.execute(
            """
            UPDATE narratives SET research_status = 'pending_research', updated_at = ?
            WHERE id IN (SELECT narrative_id FROM research_batch_narratives WHERE batch_id = ?)
            """,
            (utc_now(), batch_id),
        )


def _iso_date(value: str | None) -> str:
    if value is None:
        return date.today().isoformat()
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError as error:
        raise ValueError("report_date must use YYYY-MM-DD format") from error
