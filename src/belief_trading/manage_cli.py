from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from narrative_pipeline.alpaca import AlpacaClient

from belief_trading.service import PaperPortfolioManager


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="manage-beliefs")
    subparsers = parser.add_subparsers(dest="command", required=True)

    review = subparsers.add_parser("daily-review", help="refresh active beliefs and propose the pending belief book")
    review.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    review.add_argument("--as-of", help="review as of this ISO datetime/date; defaults to now")

    evaluate = subparsers.add_parser("evaluate", help="print the belief review without writing it")
    evaluate.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    evaluate.add_argument("--as-of", help="evaluate as of this ISO datetime/date; defaults to now")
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
    manager = PaperPortfolioManager(args.database, AlpacaClient(), now_provider=_now_provider(args.as_of))
    if args.command == "daily-review":
        result = manager.daily_review(submit=False)
    else:
        result = manager.evaluate(submit=False)
    print(json.dumps(result, indent=2, default=str))

