from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Iterator

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS channels (
    id INTEGER PRIMARY KEY,
    platform TEXT NOT NULL DEFAULT 'youtube',
    name TEXT NOT NULL,
    source_url TEXT NOT NULL UNIQUE,
    external_id TEXT,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    check_interval_hours INTEGER NOT NULL DEFAULT 24,
    last_checked_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL REFERENCES channels(id),
    platform TEXT NOT NULL DEFAULT 'youtube',
    external_id TEXT NOT NULL,
    source_url TEXT NOT NULL,
    title TEXT NOT NULL,
    published_at TEXT,
    trade_date TEXT,
    discovered_at TEXT NOT NULL,
    processed_at TEXT,
    processing_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (processing_status IN ('pending', 'processed', 'failed')),
    video_summary TEXT,
    artifact_path TEXT,
    source_age_hours_at_processing REAL,
    UNIQUE (platform, external_id)
);

CREATE TABLE IF NOT EXISTS narratives (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    story_body TEXT NOT NULL,
    narrative_date TEXT NOT NULL DEFAULT '',
    ranking_status TEXT NOT NULL DEFAULT 'pending_ranking',
    research_status TEXT NOT NULL DEFAULT 'pending_research'
        CHECK (research_status IN ('pending_research', 'researching', 'researched', 'failed', 'skipped')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS narrative_sources (
    narrative_id INTEGER NOT NULL REFERENCES narratives(id) ON DELETE CASCADE,
    episode_id INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    evidence_json TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (narrative_id, episode_id)
);

CREATE TABLE IF NOT EXISTS narrative_ranking_batches (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    candidate_count INTEGER NOT NULL,
    ranked_count INTEGER,
    ranker_model TEXT NOT NULL,
    filter_since_date TEXT,
    filter_until_date TEXT,
    raw_result TEXT,
    artifact_path TEXT
);

CREATE TABLE IF NOT EXISTS narrative_ranking_batch_narratives (
    batch_id INTEGER NOT NULL REFERENCES narrative_ranking_batches(id) ON DELETE CASCADE,
    narrative_id INTEGER NOT NULL REFERENCES narratives(id),
    PRIMARY KEY (batch_id, narrative_id)
);

CREATE TABLE IF NOT EXISTS ranked_narratives (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES narrative_ranking_batches(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL CHECK (rank BETWEEN 1 AND 5),
    representative_narrative_id INTEGER NOT NULL REFERENCES narratives(id),
    title TEXT NOT NULL,
    story_body TEXT NOT NULL,
    ranking_reason TEXT NOT NULL,
    source_narrative_ids_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (batch_id, rank),
    UNIQUE (batch_id, representative_narrative_id)
);

CREATE TABLE IF NOT EXISTS research_batches (
    id INTEGER PRIMARY KEY,
    ranked_narrative_id INTEGER REFERENCES ranked_narratives(id),
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
    narrative_count INTEGER NOT NULL,
    research_model TEXT NOT NULL,
    synthesis_model TEXT NOT NULL,
    raw_research TEXT,
    artifact_path TEXT
);

CREATE TABLE IF NOT EXISTS research_batch_narratives (
    batch_id INTEGER NOT NULL REFERENCES research_batches(id) ON DELETE CASCADE,
    narrative_id INTEGER NOT NULL REFERENCES narratives(id),
    PRIMARY KEY (batch_id, narrative_id)
);

CREATE TABLE IF NOT EXISTS evidence_sources (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES research_batches(id) ON DELETE CASCADE,
    source_type TEXT NOT NULL,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    published_at TEXT,
    fetched_at TEXT NOT NULL,
    query TEXT,
    excerpt TEXT,
    UNIQUE (batch_id, url)
);

CREATE TABLE IF NOT EXISTS research_reports (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES research_batches(id) ON DELETE CASCADE,
    ranked_narrative_id INTEGER NOT NULL REFERENCES ranked_narratives(id),
    report_date TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    markdown_report TEXT NOT NULL,
    UNIQUE (batch_id)
);

CREATE TABLE IF NOT EXISTS research_report_stocks (
    id INTEGER PRIMARY KEY,
    report_id INTEGER NOT NULL REFERENCES research_reports(id) ON DELETE CASCADE,
    rank INTEGER NOT NULL,
    symbol TEXT NOT NULL,
    company TEXT NOT NULL,
    exposure_type TEXT NOT NULL CHECK (exposure_type IN ('direct', 'indirect', 'speculative')),
    recommendation_state TEXT NOT NULL CHECK (recommendation_state IN ('candidate', 'watchlist', 'reject')),
    why_it_fits TEXT NOT NULL,
    supporting_evidence_json TEXT NOT NULL,
    counter_evidence_json TEXT NOT NULL,
    key_risk TEXT NOT NULL,
    catalyst TEXT NOT NULL,
    invalidation_condition TEXT NOT NULL,
    entry_condition TEXT NOT NULL,
    conviction_score INTEGER NOT NULL CHECK (conviction_score BETWEEN 0 AND 100),
    position_review_status TEXT NOT NULL DEFAULT 'pending_position_review'
        CHECK (position_review_status IN ('pending_position_review', 'reviewed')),
    created_at TEXT NOT NULL,
    UNIQUE (report_id, rank),
    UNIQUE (report_id, symbol)
);

CREATE TABLE IF NOT EXISTS trading_decisions (
    id INTEGER PRIMARY KEY,
    report_stock_id INTEGER REFERENCES research_report_stocks(id),
    symbol TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('enter', 'skip', 'hold', 'exit_stop_loss', 'exit_take_profit')),
    reasoning TEXT NOT NULL,
    market_price REAL,
    rules_json TEXT NOT NULL,
    submitted INTEGER NOT NULL DEFAULT 0 CHECK (submitted IN (0, 1)),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS trading_daily_reviews (
    id INTEGER PRIMARY KEY,
    review_date TEXT NOT NULL UNIQUE,
    market_session TEXT NOT NULL,
    action TEXT NOT NULL CHECK (action IN ('invest', 'manage_positions', 'hold_cash')),
    reasoning TEXT NOT NULL,
    execution_status TEXT NOT NULL DEFAULT 'enabled'
        CHECK (execution_status IN ('enabled', 'disabled', 'error')),
    execution_error TEXT,
    portfolio_value REAL NOT NULL,
    cash REAL NOT NULL,
    buying_power REAL NOT NULL,
    decisions_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS positions (
    id INTEGER PRIMARY KEY,
    report_stock_id INTEGER REFERENCES research_report_stocks(id),
    symbol TEXT NOT NULL UNIQUE,
    belief TEXT NOT NULL DEFAULT 'The position is held only while its declared risk rules remain satisfied.',
    side TEXT NOT NULL DEFAULT 'long' CHECK (side IN ('long')),
    status TEXT NOT NULL CHECK (status IN ('pending_open', 'open', 'pending_close', 'closed')),
    qty REAL NOT NULL,
    avg_entry_price REAL,
    current_price REAL,
    stop_loss_price REAL,
    take_profit_price REAL,
    initial_risk REAL,
    belief_hash TEXT,
    opened_at TEXT,
    closed_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS paper_orders (
    id INTEGER PRIMARY KEY,
    decision_id INTEGER NOT NULL REFERENCES trading_decisions(id),
    position_id INTEGER REFERENCES positions(id),
    broker_order_id TEXT,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL CHECK (side IN ('buy', 'sell')),
    qty REAL,
    notional REAL,
    status TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS position_events (
    id INTEGER PRIMARY KEY,
    position_id INTEGER NOT NULL REFERENCES positions(id),
    event_type TEXT NOT NULL CHECK (event_type IN ('opened', 'synced', 'stop_loss', 'take_profit', 'closed')),
    price REAL,
    qty REAL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_channels_enabled ON channels(enabled);
CREATE INDEX IF NOT EXISTS idx_episodes_channel ON episodes(channel_id);
CREATE INDEX IF NOT EXISTS idx_narratives_research_status ON narratives(research_status);
CREATE INDEX IF NOT EXISTS idx_ranked_narratives_batch ON ranked_narratives(batch_id, rank);
CREATE INDEX IF NOT EXISTS idx_research_reports_date ON research_reports(report_date);
CREATE INDEX IF NOT EXISTS idx_research_report_stocks_review ON research_report_stocks(position_review_status);
CREATE INDEX IF NOT EXISTS idx_trading_daily_reviews_date ON trading_daily_reviews(review_date);
CREATE INDEX IF NOT EXISTS idx_positions_status ON positions(status);
"""


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def initialize(path: Path) -> None:
    with connect(path) as connection:
        connection.executescript(SCHEMA)
        _ensure_column(connection, "channels", "external_id", "TEXT")
        _ensure_column(connection, "episodes", "source_age_hours_at_processing", "REAL")
        _ensure_column(connection, "episodes", "trade_date", "TEXT")
        connection.execute(
            "UPDATE episodes SET trade_date = SUBSTR(published_at, 1, 10) "
            "WHERE (trade_date IS NULL OR trade_date = '') AND published_at IS NOT NULL AND published_at != ''"
        )
        connection.execute(
            "UPDATE episodes SET trade_date = SUBSTR(discovered_at, 1, 10) WHERE trade_date IS NULL OR trade_date = ''"
        )
        connection.execute("CREATE INDEX IF NOT EXISTS idx_episodes_trade_date ON episodes(trade_date)")
        _ensure_column(connection, "narratives", "story_body", "TEXT")
        _ensure_column(connection, "narratives", "narrative_date", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(connection, "narratives", "ranking_status", "TEXT NOT NULL DEFAULT 'pending_ranking'")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_narratives_ranking_status ON narratives(ranking_status)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_narratives_date ON narratives(narrative_date)")
        _ensure_column(connection, "narrative_ranking_batches", "filter_since_date", "TEXT")
        _ensure_column(connection, "narrative_ranking_batches", "filter_until_date", "TEXT")
        _ensure_column(connection, "research_batches", "ranked_narrative_id", "INTEGER REFERENCES ranked_narratives(id)")
        if _has_column(connection, "narratives", "summary"):
            connection.execute(
                "UPDATE narratives SET story_body = summary WHERE story_body IS NULL AND summary IS NOT NULL"
            )
        connection.execute(
            """
            UPDATE narratives
            SET narrative_date = COALESCE(
                (
                    SELECT MAX(SUBSTR(COALESCE(e.published_at, e.discovered_at), 1, 10))
                    FROM narrative_sources ns
                    JOIN episodes e ON e.id = ns.episode_id
                    WHERE ns.narrative_id = narratives.id
                ),
                SUBSTR(created_at, 1, 10)
            )
            WHERE narrative_date = ''
            """
        )
        _ensure_column(connection, "evidence_sources", "query", "TEXT")
        _ensure_column(connection, "evidence_sources", "excerpt", "TEXT")
        if _research_reports_needs_simplification(connection):
            _ensure_column(connection, "research_reports", "markdown_report", "TEXT NOT NULL DEFAULT ''")
            _backfill_markdown_reports(connection, path)
            _simplify_research_reports(connection)
        _ensure_column(connection, "trading_decisions", "report_stock_id", "INTEGER REFERENCES research_report_stocks(id)")
        _ensure_column(connection, "positions", "report_stock_id", "INTEGER REFERENCES research_report_stocks(id)")
        _ensure_column(
            connection,
            "positions",
            "belief",
            "TEXT NOT NULL DEFAULT 'The position is held only while its declared risk rules remain satisfied.'",
        )
        _ensure_column(connection, "positions", "initial_risk", "REAL")
        _ensure_column(connection, "positions", "belief_hash", "TEXT")
        _ensure_column(connection, "trading_daily_reviews", "execution_status", "TEXT NOT NULL DEFAULT 'enabled'")
        _ensure_column(connection, "trading_daily_reviews", "execution_error", "TEXT")
        _archive_trade_logics(connection)


def _ensure_column(connection: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    columns = {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}
    if column not in columns:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _has_column(connection: sqlite3.Connection, table: str, column: str) -> bool:
    return column in {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}


def _research_reports_needs_simplification(connection: sqlite3.Connection) -> bool:
    duplicated_columns = {
        "title",
        "status",
        "executive_summary",
        "narrative_body",
        "causal_chain_json",
        "supporting_evidence_json",
        "counter_evidence_json",
        "weakest_link",
        "confidence_score",
        "markdown_path",
        "raw_result_json",
    }
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(research_reports)")}
    return bool(columns & duplicated_columns)


def _backfill_markdown_reports(connection: sqlite3.Connection, database_path: Path) -> None:
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(research_reports)")}
    if not {"markdown_path", "raw_result_json"}.issubset(columns):
        return
    rows = connection.execute(
        """
        SELECT id, markdown_path, raw_result_json
        FROM research_reports
        WHERE markdown_report IS NULL OR markdown_report = ''
        """
    ).fetchall()
    for row in rows:
        markdown = _markdown_from_raw_result(row["raw_result_json"]) or _markdown_from_file(database_path, row["markdown_path"])
        if markdown:
            connection.execute("UPDATE research_reports SET markdown_report = ? WHERE id = ?", (markdown, row["id"]))


def _simplify_research_reports(connection: sqlite3.Connection) -> None:
    connection.commit()
    connection.execute("PRAGMA foreign_keys = OFF")
    try:
        connection.execute(
            """
            CREATE TABLE research_reports_new (
                id INTEGER PRIMARY KEY,
                batch_id INTEGER NOT NULL REFERENCES research_batches(id) ON DELETE CASCADE,
                ranked_narrative_id INTEGER NOT NULL REFERENCES ranked_narratives(id),
                report_date TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                markdown_report TEXT NOT NULL,
                UNIQUE (batch_id)
            )
            """
        )
        connection.execute(
            """
            INSERT INTO research_reports_new (
                id, batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
            )
            SELECT id, batch_id, ranked_narrative_id, report_date, generated_at, markdown_report
            FROM research_reports
            """
        )
        connection.execute("DROP TABLE research_reports")
        connection.execute("ALTER TABLE research_reports_new RENAME TO research_reports")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_research_reports_date ON research_reports(report_date)")
        connection.commit()
    finally:
        connection.execute("PRAGMA foreign_keys = ON")


def _markdown_from_raw_result(raw_result: str) -> str | None:
    try:
        payload = json.loads(raw_result)
    except json.JSONDecodeError:
        return None
    markdown = payload.get("markdown_report") if isinstance(payload, dict) else None
    return markdown if isinstance(markdown, str) and markdown.strip() else None


def _markdown_from_file(database_path: Path, markdown_path: str) -> str | None:
    candidate = Path(markdown_path)
    candidates = [candidate] if candidate.is_absolute() else [Path.cwd() / candidate, database_path.parent / candidate]
    for path in candidates:
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            continue
    return None


def _archive_trade_logics(connection: sqlite3.Connection) -> None:
    tables = {row["name"] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "legacy_trade_logics" in tables:
        return
    if "trade_logics" not in tables:
        referenced_ids = set()
        for table in ("trading_decisions", "positions"):
            if _has_column(connection, table, "trade_logic_id"):
                referenced_ids.update(
                    row["trade_logic_id"]
                    for row in connection.execute(f"SELECT trade_logic_id FROM {table} WHERE trade_logic_id IS NOT NULL")
                )
        if not referenced_ids:
            return
        connection.execute("CREATE TABLE trade_logics (id INTEGER PRIMARY KEY)")
        connection.executemany("INSERT INTO trade_logics (id) VALUES (?)", [(value,) for value in referenced_ids])
    connection.execute("ALTER TABLE trade_logics RENAME TO legacy_trade_logics")
