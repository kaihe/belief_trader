from __future__ import annotations

import json
import re
from pathlib import Path

from research_market_narratives.repository import complete_batch
from research_market_narratives.schemas import ResearchReport


class ResearchResultImporter:
    def __init__(self, database_path: Path, reports_dir: Path = Path("data/research_reports")) -> None:
        self.database_path = database_path
        self.reports_dir = reports_dir

    def import_artifact(self, artifact_path: Path) -> int:
        payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        batch_id = payload.get("batch_id")
        evidence_sources = payload.get("evidence_sources")
        if not isinstance(batch_id, int) or isinstance(batch_id, bool):
            raise ValueError("research result must contain its SQLite batch_id")
        if not isinstance(evidence_sources, list) or not evidence_sources:
            raise ValueError("research result must contain webpage evidence_sources")
        result = ResearchReport.from_dict(payload)
        report = {
            **{key: value for key, value in result.__dict__.items() if key != "stock_candidates"},
            "stock_candidates": [stock.to_dict() for stock in result.stock_candidates],
        }
        markdown_path = self._write_markdown(result)
        return complete_batch(
            self.database_path,
            batch_id,
            report,
            evidence_sources,
            markdown_path,
            json.dumps(payload, ensure_ascii=False),
        )

    def _write_markdown(self, result: ResearchReport) -> Path:
        directory = self.reports_dir / result.report_date
        directory.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-z0-9]+", "-", result.title.lower()).strip("-")[:80] or "report"
        path = directory / f"{result.ranked_narrative_id}-{slug}.md"
        path.write_text(result.markdown_report.rstrip() + "\n", encoding="utf-8")
        return path
