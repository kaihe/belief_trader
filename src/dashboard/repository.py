from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from narrative_pipeline.database import connect, initialize

# A ranking batch's "trade day" is the latest session its candidate window recaps
# (filter_until_date). Legacy batches predating that column fall back to the latest
# narrative_date among their winners — matching how a merged winner inherits
# MAX(source narrative_date). Top stories, research batches, and research reports all
# group by this so every winner of one ranking batch stays on the same date tab, even
# when a wide-window batch mixes trade days across its top five.
_BATCH_TRADE_DAY = """
COALESCE(
    NULLIF(nrb.filter_until_date, ''),
    (
        SELECT MAX(bn.narrative_date)
        FROM ranked_narratives brn
        JOIN narratives bn ON bn.id = brn.representative_narrative_id
        WHERE brn.batch_id = nrb.id
    )
)
"""


def dashboard_snapshot(path: Path, selected_date: str | None = None) -> dict[str, Any]:
    initialize(path)
    with connect(path) as connection:
        available_dates = _available_dates(connection)
        selected_date = _selected_date(selected_date, available_dates, _latest_narrative_date(connection))
        channels = _rows(connection, "SELECT * FROM channels ORDER BY id DESC")
        episodes = _rows(
            connection,
            """
            SELECT e.*, c.name AS channel_name
            FROM episodes e JOIN channels c ON c.id = e.channel_id
            WHERE e.trade_date = ?
            ORDER BY COALESCE(e.published_at, e.discovered_at) DESC
            """,
            (selected_date,),
        )
        narratives = _rows(
            connection,
            """
            SELECT id, title, story_body, narrative_date, ranking_status, research_status, created_at, updated_at
            FROM narratives
            WHERE narrative_date = ?
            ORDER BY narrative_date DESC, id DESC
            """,
            (selected_date,),
        )
        batches = _rows(
            connection,
            f"""
            SELECT rb.* FROM research_batches rb
            JOIN ranked_narratives rn ON rn.id = rb.ranked_narrative_id
            JOIN narrative_ranking_batches nrb ON nrb.id = rn.batch_id
            WHERE {_BATCH_TRADE_DAY} = ?
            ORDER BY rb.id DESC
            """,
            (selected_date,),
        )
        reports = _rows(
            connection,
            f"""
            SELECT rr.* FROM research_reports rr
            JOIN ranked_narratives rn ON rn.id = rr.ranked_narrative_id
            JOIN narrative_ranking_batches nrb ON nrb.id = rn.batch_id
            WHERE {_BATCH_TRADE_DAY} = ?
            ORDER BY rr.generated_at DESC, rr.id DESC
            """,
            (selected_date,),
        )
        ranking_batches = _rows(
            connection,
            f"""
            SELECT nrb.* FROM narrative_ranking_batches nrb
            JOIN ranked_narratives rn ON rn.batch_id = nrb.id
            WHERE {_BATCH_TRADE_DAY} = ?
            GROUP BY nrb.id
            ORDER BY nrb.id DESC
            """,
            (selected_date,),
        )
        ranked_narratives = _rows(
            connection,
            f"""
            SELECT rn.* FROM ranked_narratives rn
            JOIN narrative_ranking_batches nrb ON nrb.id = rn.batch_id
            WHERE {_BATCH_TRADE_DAY} = ?
            ORDER BY rn.batch_id DESC, rn.rank
            """,
            (selected_date,),
        )
        positions = _rows(connection, "SELECT * FROM positions ORDER BY updated_at DESC")
        decisions = _market_day_rows(connection, "SELECT * FROM trading_decisions ORDER BY id DESC", selected_date)
        daily_reviews = _rows(
            connection,
            "SELECT * FROM trading_daily_reviews WHERE review_date = ? ORDER BY review_date DESC",
            (selected_date,),
        )
        orders = _market_day_rows(connection, "SELECT * FROM paper_orders ORDER BY id DESC", selected_date)

    for narrative in ranked_narratives:
        _decode(narrative, "source_narrative_ids_json", "source_narrative_ids")
    for position in positions:
        _add_position_metrics(position)
    for review in daily_reviews:
        _decode(review, "decisions_json", "decisions")
    for decision in decisions:
        _decode_optional(decision, "rules_json", "rules")
    for order in orders:
        _decode_optional(order, "raw_json", "raw")
    active_positions = [position for position in positions if position["status"] != "closed"]
    pending_beliefs = _pending_beliefs_from_reviews(
        daily_reviews,
        {position["symbol"] for position in active_positions},
    )

    invested = sum(position["market_value"] for position in active_positions)
    unrealized_pnl = sum(position["unrealized_pnl"] for position in active_positions)
    return {
        "date_context": {"selected_date": selected_date, "available_dates": available_dates},
        "summary": {
            "enabled_channels": sum(channel["enabled"] for channel in channels),
            "episodes": len(episodes),
            "narratives": len(narratives),
            "completed_research_batches": sum(batch["status"] == "completed" for batch in batches),
            "research_reports": len(reports),
            "open_positions": len(active_positions),
            "invested_market_value": round(invested, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
        },
        "narratives": {"channels": channels, "episodes": episodes, "narratives": narratives},
        "top_stories": {"batches": ranking_batches, "ranked_narratives": ranked_narratives},
        "research": {"batches": batches, "reports": reports},
        "paper_portfolio": {
            "positions": positions,
            "pending_beliefs": pending_beliefs,
            "daily_reviews": daily_reviews,
            "decisions": decisions,
            "orders": orders,
        },
    }


def _available_dates(connection) -> list[str]:
    rows = connection.execute(
        f"""
        SELECT day FROM (
            SELECT narrative_date AS day FROM narratives
            UNION
            SELECT {_BATCH_TRADE_DAY} AS day FROM narrative_ranking_batches nrb
            JOIN ranked_narratives rn ON rn.batch_id = nrb.id
            UNION
            SELECT review_date AS day FROM trading_daily_reviews
            UNION
            SELECT report_date AS day FROM research_reports
        )
        WHERE day IS NOT NULL AND day != ''
        ORDER BY day
        """
    ).fetchall()
    return [row["day"] for row in rows]


def _latest_narrative_date(connection) -> str | None:
    row = connection.execute(
        "SELECT MAX(narrative_date) AS day FROM narratives WHERE narrative_date IS NOT NULL AND narrative_date != ''"
    ).fetchone()
    return row["day"] if row and row["day"] else None


def _selected_date(requested: str | None, available_dates: list[str], default_date: str | None = None) -> str:
    if requested:
        try:
            return date.fromisoformat(requested).isoformat()
        except ValueError as error:
            raise ValueError("date must use YYYY-MM-DD format") from error
    if default_date:
        return default_date
    return available_dates[-1] if available_dates else date.today().isoformat()


def _rows(connection, query: str, params: tuple = ()) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(query, params).fetchall()]


def _market_day_rows(connection, query: str, selected_date: str) -> list[dict[str, Any]]:
    eastern = ZoneInfo("America/New_York")
    return [
        row
        for row in _rows(connection, query)
        if datetime.fromisoformat(row["created_at"]).astimezone(eastern).date().isoformat() == selected_date
    ]


def _decode(row: dict[str, Any], source: str, target: str) -> None:
    row[target] = json.loads(row.pop(source))


def _decode_optional(row: dict[str, Any], source: str, target: str) -> None:
    raw = row.pop(source, None)
    if not raw:
        row[target] = {}
        return
    try:
        row[target] = json.loads(raw)
    except json.JSONDecodeError:
        row[target] = {}


def _pending_beliefs_from_reviews(reviews: list[dict[str, Any]], held_symbols: set[str]) -> list[dict[str, Any]]:
    if not reviews:
        return []
    return [
        decision
        for decision in reviews[0].get("decisions", [])
        if decision.get("action") == "enter" and decision.get("symbol") not in held_symbols
    ]


def _add_position_metrics(position: dict[str, Any]) -> None:
    qty = float(position["qty"])
    current = float(position["current_price"] or 0)
    entry = float(position["avg_entry_price"] or current)
    position["market_value"] = round(qty * current, 2)
    position["unrealized_pnl"] = round(qty * (current - entry), 2)
    position["unrealized_pnl_pct"] = round((current - entry) / entry * 100, 2) if entry else 0
    risk = float(position["initial_risk"] or 0)
    position["one_r_dollars"] = round(risk * qty, 2)
