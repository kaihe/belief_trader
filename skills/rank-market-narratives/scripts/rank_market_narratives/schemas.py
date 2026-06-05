from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class RankedNarrative:
    rank: int
    title: str
    story_body: str
    ranking_reason: str
    source_narrative_ids: list[int]

    @classmethod
    def from_dict(cls, data: Any) -> RankedNarrative:
        if not isinstance(data, dict):
            raise ValueError("ranked narrative entries must be objects")
        rank = data.get("rank")
        source_ids = data.get("source_narrative_ids")
        if not isinstance(rank, int) or isinstance(rank, bool) or not 1 <= rank <= 5:
            raise ValueError("rank must be an integer between 1 and 5")
        if (
            not isinstance(source_ids, list)
            or not source_ids
            or not all(isinstance(item, int) and not isinstance(item, bool) for item in source_ids)
            or len(source_ids) != len(set(source_ids))
        ):
            raise ValueError("source_narrative_ids must be a non-empty list of unique integers")
        return cls(
            rank=rank,
            title=_require_string(data.get("title"), "title"),
            story_body=_require_string(data.get("story_body"), "story_body"),
            ranking_reason=_require_string(data.get("ranking_reason"), "ranking_reason"),
            source_narrative_ids=source_ids,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RankingResult:
    ranked_narratives: list[RankedNarrative]

    @classmethod
    def from_dict(cls, data: Any) -> RankingResult:
        if not isinstance(data, dict) or not isinstance(data.get("ranked_narratives"), list):
            raise ValueError("ranking result must contain ranked_narratives")
        narratives = [RankedNarrative.from_dict(item) for item in data["ranked_narratives"]]
        ranks = sorted(item.rank for item in narratives)
        if not 1 <= len(narratives) <= 5 or ranks != list(range(1, len(narratives) + 1)):
            raise ValueError("ranking result must contain one to five consecutively ranked narratives")
        source_ids = [source_id for item in narratives for source_id in item.source_narrative_ids]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("a source narrative id may appear in only one ranked narrative")
        return cls(ranked_narratives=sorted(narratives, key=lambda item: item.rank))
