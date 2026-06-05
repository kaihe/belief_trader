from __future__ import annotations

import argparse
import json
from pathlib import Path

from rank_market_narratives.repository import (
    batch_context,
    batch_narrative_ids,
    claim_pending_narratives,
    discard_batch,
    recent_top_stories,
)
from rank_market_narratives.service import RankingResultImporter


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="rank-market-narratives")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_job = subparsers.add_parser("create-job", help="atomically claim unranked narrative leads")
    create_job.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    create_job.add_argument(
        "--date",
        help="target trade day YYYY-MM-DD; rolls the window back --window-days ending on this day "
        "(e.g. --date 2026-06-03 => 2026-06-01..2026-06-03). Defaults to today.",
    )
    create_job.add_argument("--since-date", help="include narratives on or after YYYY-MM-DD (overrides --date)")
    create_job.add_argument("--until-date", help="include narratives on or before YYYY-MM-DD (overrides --date)")
    create_job.add_argument(
        "--window-days",
        type=int,
        default=3,
        help="rolling window size (days) used with --date or when no explicit bounds are given; default 3",
    )
    export_job = subparsers.add_parser("export-job", help="print claimed candidates as JSON")
    export_job.add_argument("batch_id", type=int)
    export_job.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    export_job.add_argument(
        "--awareness-days",
        type=int,
        default=7,
        help="look-back window (days) for recent top stories shown to avoid duplicate topics; default 7",
    )
    import_result = subparsers.add_parser("import-result", help="persist ranked narrative JSON")
    import_result.add_argument("artifact", type=Path)
    import_result.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    discard = subparsers.add_parser("discard-batch", help="invalidate a ranking batch")
    discard.add_argument("batch_id", type=int)
    discard.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    return parser


def main() -> None:
    args = create_parser().parse_args()
    if args.command == "create-job":
        print(f"batch_id={claim_pending_narratives(args.database, since_date=args.since_date, until_date=args.until_date, window_days=args.window_days, anchor_date=args.date)}")
    elif args.command == "export-job":
        print(json.dumps({
            "batch_id": args.batch_id,
            "candidate_narrative_ids": batch_narrative_ids(args.database, args.batch_id),
            "narratives": batch_context(args.database, args.batch_id),
            "recent_top_stories": recent_top_stories(args.database, args.batch_id, args.awareness_days),
        }, ensure_ascii=False, indent=2))
    elif args.command == "import-result":
        print(f"batch_id={RankingResultImporter(args.database).import_artifact(args.artifact)}")
    elif args.command == "discard-batch":
        discard_batch(args.database, args.batch_id)
        print(f"discarded_batch_id={args.batch_id}")


if __name__ == "__main__":
    main()
