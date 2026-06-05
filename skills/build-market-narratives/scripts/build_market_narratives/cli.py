from __future__ import annotations

import argparse
from pathlib import Path

from build_market_narratives.gemini_extractor import GeminiNarrativeExtractor
from build_market_narratives.service import NarrativeBuilder
from narrative_pipeline.database import initialize


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="build-market-narratives")
    subparsers = parser.add_subparsers(dest="command", required=True)
    process = subparsers.add_parser("process-video", help="extract and persist narratives from a YouTube video")
    process.add_argument("--url", required=True, help="public YouTube video URL")
    process.add_argument("--output-dir", type=Path, default=Path("data/narratives"))
    process.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    import_artifact = subparsers.add_parser("import-artifact", help="import an existing extraction JSON artifact")
    import_artifact.add_argument("artifact", type=Path)
    import_artifact.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    init_db = subparsers.add_parser("init-db", help="initialize the shared SQLite database")
    init_db.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    poll = subparsers.add_parser("poll-channels", help="process unseen uploads from enabled channels")
    poll.add_argument("--max-results", type=int, default=5)
    poll.add_argument("--output-dir", type=Path, default=Path("data/narratives"))
    poll.add_argument("--database", type=Path, default=Path("data/narrative_agent.db"))
    return parser


def main() -> None:
    args = create_parser().parse_args()
    if args.command == "process-video":
        output_path = NarrativeBuilder(
            extractor=GeminiNarrativeExtractor(),
            output_dir=args.output_dir,
            database_path=args.database,
        ).build(args.url)
        print(output_path)
    elif args.command == "import-artifact":
        NarrativeBuilder(None, Path("data/narratives"), args.database).import_artifact(args.artifact)
        print(args.artifact)
    elif args.command == "init-db":
        initialize(args.database)
        print(args.database)
    elif args.command == "poll-channels":
        outputs = NarrativeBuilder(
            extractor=GeminiNarrativeExtractor(),
            output_dir=args.output_dir,
            database_path=args.database,
        ).poll_channels(args.max_results)
        for output in outputs:
            print(output)


if __name__ == "__main__":
    main()
