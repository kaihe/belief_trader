from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

from narrative_pipeline.database import utc_now

ROOT = Path(__file__).resolve().parents[2]
BELIEF_PATH = ROOT / "skills" / "manage-beliefs" / "belief.md"


def belief_hash() -> str:
    """Content hash of belief.md, stamped on each trade so expectancy can be
    attributed to the belief revision it was taken under."""
    try:
        return hashlib.sha256(BELIEF_PATH.read_bytes()).hexdigest()[:12]
    except OSError:
        return ""


def pending_candidates(connection: sqlite3.Connection, trade_date: str | None = None) -> list[sqlite3.Row]:
    """Claim the research backlog (position_review_status = pending_position_review),
    the documented hand-off from research. Optionally restrict to one report_date.
    Highest-conviction, most-recent reports first."""
    filters = ["rs.recommendation_state IN ('candidate', 'watchlist')",
               "rs.position_review_status = 'pending_position_review'"]
    params: list[str] = []
    if trade_date is not None:
        filters.append("r.report_date = ?")
        params.append(trade_date)
    return connection.execute(
        f"""
        SELECT rs.*, r.report_date
        FROM research_report_stocks rs
        JOIN research_reports r ON r.id = rs.report_id
        WHERE {' AND '.join(filters)}
        ORDER BY rs.conviction_score DESC, r.report_date DESC, rs.rank ASC
        """,
        params,
    ).fetchall()


def latest_candidate_for_symbol(connection: sqlite3.Connection, symbol: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT rs.*, r.report_date
        FROM research_report_stocks rs
        JOIN research_reports r ON r.id = rs.report_id
        WHERE rs.symbol = ?
        ORDER BY r.report_date DESC, rs.created_at DESC
        LIMIT 1
        """,
        (symbol,),
    ).fetchone()


def open_positions(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT * FROM positions WHERE status = 'open' ORDER BY symbol"
    ).fetchall()


def held_symbols(connection: sqlite3.Connection) -> set[str]:
    rows = connection.execute(
        "SELECT symbol FROM positions WHERE status IN ('open', 'pending_open', 'pending_close')"
    ).fetchall()
    return {row["symbol"] for row in rows}


def open_position_count(connection: sqlite3.Connection) -> int:
    return connection.execute(
        "SELECT COUNT(*) FROM positions WHERE status IN ('open', 'pending_open')"
    ).fetchone()[0]


def latest_daily_review(connection: sqlite3.Connection, review_date: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT * FROM trading_daily_reviews
        WHERE review_date = ?
        ORDER BY updated_at DESC, id DESC
        LIMIT 1
        """,
        (review_date,),
    ).fetchone()


def update_belief(
    connection: sqlite3.Connection,
    symbol: str,
    belief: str,
    stop_loss_price: float | None,
    belief_hash_value: str,
) -> None:
    connection.execute(
        """
        UPDATE positions
        SET belief = ?, stop_loss_price = COALESCE(?, stop_loss_price),
            belief_hash = ?, updated_at = ?
        WHERE symbol = ?
        """,
        (belief, stop_loss_price, belief_hash_value, utc_now(), symbol),
    )


def record_entry(connection: sqlite3.Connection, decision: dict, order: dict) -> None:
    now = utc_now()
    decision_id = connection.execute(
        """
        INSERT INTO trading_decisions (
            report_stock_id, symbol, action, reasoning, market_price, rules_json, submitted, created_at
        ) VALUES (?, ?, 'enter', ?, ?, ?, 1, ?)
        """,
        (
            decision["report_stock_id"],
            decision["symbol"],
            decision["reasoning"],
            decision["market_price"],
            json.dumps(_rules(decision)),
            now,
        ),
    ).lastrowid
    position_id = connection.execute(
        """
        INSERT INTO positions (
            report_stock_id, symbol, belief, side, status, qty,
            stop_loss_price, take_profit_price, initial_risk, belief_hash, updated_at
        ) VALUES (?, ?, ?, 'long', 'pending_open', ?, ?, ?, ?, ?, ?)
        """,
        (
            decision["report_stock_id"],
            decision["symbol"],
            decision["belief"],
            decision["position_size"],
            decision["exit_plan"]["stop_loss_price"],
            decision["exit_plan"]["take_profit_price"],
            decision["one_r"]["one_r_per_share"],
            decision["belief_hash"],
            now,
        ),
    ).lastrowid
    connection.execute(
        """
        INSERT INTO paper_orders (
            decision_id, position_id, broker_order_id, symbol, side, qty, status, raw_json, created_at
        ) VALUES (?, ?, ?, ?, 'buy', ?, ?, ?, ?)
        """,
        (
            decision_id,
            position_id,
            order.get("id"),
            decision["symbol"],
            decision["position_size"],
            order.get("status", "accepted"),
            json.dumps(order),
            now,
        ),
    )
    connection.execute(
        "UPDATE research_report_stocks SET position_review_status = 'reviewed' WHERE id = ?",
        (decision["report_stock_id"],),
    )


def record_exit(connection: sqlite3.Connection, position: sqlite3.Row, decision: dict, order: dict) -> None:
    now = utc_now()
    decision_id = connection.execute(
        """
        INSERT INTO trading_decisions (
            report_stock_id, symbol, action, reasoning, market_price, rules_json, submitted, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, 1, ?)
        """,
        (
            position["report_stock_id"],
            position["symbol"],
            decision["action"],
            decision["reasoning"],
            decision["market_price"],
            json.dumps(_rules(decision)),
            now,
        ),
    ).lastrowid
    connection.execute(
        "UPDATE positions SET status = 'pending_close', updated_at = ? WHERE id = ?",
        (now, position["id"]),
    )
    connection.execute(
        """
        INSERT INTO paper_orders (
            decision_id, position_id, broker_order_id, symbol, side, qty, status, raw_json, created_at
        ) VALUES (?, ?, ?, ?, 'sell', ?, ?, ?, ?)
        """,
        (
            decision_id,
            position["id"],
            order.get("id"),
            position["symbol"],
            position["qty"],
            order.get("status", "accepted"),
            json.dumps(order),
            now,
        ),
    )
    event_type = "stop_loss" if decision["action"] == "exit_stop_loss" else "take_profit"
    connection.execute(
        """
        INSERT INTO position_events (position_id, event_type, price, qty, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            position["id"],
            event_type,
            decision["market_price"],
            position["qty"],
            json.dumps({"reasoning": decision["reasoning"]}),
            now,
        ),
    )


def upsert_daily_review(connection: sqlite3.Connection, review: dict) -> None:
    now = utc_now()
    connection.execute(
        """
        INSERT INTO trading_daily_reviews (
            review_date, market_session, action, reasoning,
            execution_status, execution_error, portfolio_value, cash, buying_power,
            decisions_json, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(review_date) DO UPDATE SET
            market_session = excluded.market_session,
            action = excluded.action,
            reasoning = excluded.reasoning,
            execution_status = excluded.execution_status,
            execution_error = excluded.execution_error,
            portfolio_value = excluded.portfolio_value,
            cash = excluded.cash,
            buying_power = excluded.buying_power,
            decisions_json = excluded.decisions_json,
            updated_at = excluded.updated_at
        """,
        (
            review["review_date"],
            review["market_session"],
            review["action"],
            review["reasoning"],
            review["execution_status"],
            review["execution_error"],
            review["portfolio_value"],
            review["cash"],
            review["buying_power"],
            json.dumps(review["decisions"]),
            now,
            now,
        ),
    )


def _rules(decision: dict) -> dict:
    return {
        key: decision[key]
        for key in ("belief", "belief_hash", "one_r", "position_size", "exit_plan", "weakest_link")
        if key in decision
    }
