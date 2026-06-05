from __future__ import annotations

import json
from pathlib import Path

from rank_market_narratives.repository import batch_narrative_ids, complete_batch
from rank_market_narratives.schemas import RankingResult


class RankingResultImporter:
    def __init__(self, database_path: Path) -> None:
        self.database_path = database_path

    def import_artifact(self, artifact_path: Path) -> int:
        payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        batch_id = payload.get("batch_id")
        if not isinstance(batch_id, int) or isinstance(batch_id, bool):
            raise ValueError("ranking result must contain its SQLite batch_id")
        candidate_ids = payload.get("candidate_narrative_ids")
        if (
            not isinstance(candidate_ids, list)
            or not all(isinstance(item, int) and not isinstance(item, bool) for item in candidate_ids)
            or sorted(candidate_ids) != batch_narrative_ids(self.database_path, batch_id)
        ):
            raise ValueError("candidate_narrative_ids do not match the claimed ranking batch")
        result = RankingResult.from_dict(payload)
        complete_batch(
            self.database_path,
            batch_id,
            json.dumps(payload, ensure_ascii=False),
            [item.to_dict() for item in result.ranked_narratives],
            artifact_path,
        )
        return batch_id
