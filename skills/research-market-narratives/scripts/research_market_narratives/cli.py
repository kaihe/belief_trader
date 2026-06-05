from __future__ import annotations

import argparse
import json
from pathlib import Path

from research_market_narratives.config import DeepResearchConfig
from research_market_narratives.repository import (
    batch_context,
    claim_top_story,
    discard_batch,
    record_evidence,
)
from research_market_narratives.service import ResearchResultImporter
from research_market_narratives.web import WebResearchClient


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="research-market-narratives")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_job = subparsers.add_parser("create-job", help="claim the highest-ranked pending top story for deep research")
    create_job.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    create_job.add_argument("--date", help="research top stories for YYYY-MM-DD; defaults to today")
    create_job.add_argument("--config", type=Path, help="deep-research config JSON; defaults to the skill's config.json")
    export_job = subparsers.add_parser("export-job", help="print the claimed top-story context as JSON")
    export_job.add_argument("batch_id", type=int)
    export_job.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    collect = subparsers.add_parser("collect-evidence", help="run config-bounded webpage research for a running batch")
    collect.add_argument("batch_id", type=int)
    collect.add_argument("--query", action="append", default=[], dest="queries", help="search query; repeat for several")
    collect.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    collect.add_argument("--config", type=Path, help="deep-research config JSON; defaults to the skill's config.json")
    collect.add_argument("--no-store", action="store_true", help="print evidence without persisting it to the batch")
    import_result = subparsers.add_parser("import-result", help="persist a completed research subagent JSON result")
    import_result.add_argument("artifact", type=Path)
    import_result.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    discard = subparsers.add_parser("discard-batch", help="invalidate a research batch")
    discard.add_argument("batch_id", type=int)
    discard.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    show_config = subparsers.add_parser("show-config", help="print the active deep-research config knobs as JSON")
    show_config.add_argument("--config", type=Path, help="deep-research config JSON; defaults to the skill's config.json")
    return parser


def main() -> None:
    args = create_parser().parse_args()
    if args.command == "create-job":
        config = DeepResearchConfig.load(args.config)
        batch_id = claim_top_story(args.database, args.date, config.research_model, config.synthesis_model)
        print(f"batch_id={batch_id}")
    elif args.command == "export-job":
        print(json.dumps(batch_context(args.database, args.batch_id), ensure_ascii=False, indent=2))
    elif args.command == "collect-evidence":
        config = DeepResearchConfig.load(args.config)
        if not args.queries:
            raise SystemExit("collect-evidence requires at least one --query")
        evidence = WebResearchClient.from_config(config).collect(args.queries)
        if not args.no_store:
            record_evidence(args.database, args.batch_id, evidence)
        print(json.dumps({"batch_id": args.batch_id, "stored": not args.no_store, "evidence_sources": evidence}, ensure_ascii=False, indent=2))
    elif args.command == "import-result":
        print(f"batch_id={ResearchResultImporter(args.database).import_artifact(args.artifact)}")
    elif args.command == "discard-batch":
        discard_batch(args.database, args.batch_id)
        print(f"discarded_batch_id={args.batch_id}")
    elif args.command == "show-config":
        print(json.dumps(DeepResearchConfig.load(args.config).to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
