from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from narrative_pipeline.alpaca import AlpacaClient

from belief_trading.service import BeliefExecutionManager


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="execute-beliefs")
    subparsers = parser.add_subparsers(dest="command", required=True)

    execute = subparsers.add_parser(
        "scan-market",
        help="scan active and pending beliefs for order triggers",
    )
    execute.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    execute.add_argument("--submit", action="store_true", help="place triggered Alpaca paper orders")
    execute.add_argument("--as-of", help="execute as of this ISO datetime/date; defaults to now")
    return parser


def _now_provider(as_of: str | None):
    if as_of is None:
        return None
    text = as_of.strip()
    moment = datetime.fromisoformat(text if "T" in text or " " in text else f"{text}T14:00:00")
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return lambda: moment


def main() -> None:
    args = create_parser().parse_args()
    manager = BeliefExecutionManager(args.database, AlpacaClient(), now_provider=_now_provider(args.as_of))
    result = manager.execute_review(submit=args.submit)
    print(json.dumps(result, indent=2, default=str))

