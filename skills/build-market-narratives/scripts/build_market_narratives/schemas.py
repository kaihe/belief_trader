from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class Narrative:
    title: str
    story_body: str

    @classmethod
    def from_dict(cls, data: Any) -> Narrative:
        if not isinstance(data, dict):
            raise ValueError("narrative entries must be objects")
        return cls(
            title=_require_string(data.get("title"), "title"),
            # Accept earlier artifact fields when importing existing output.
            story_body=_require_string(
                data.get("story_body") or data.get("story") or data.get("summary"),
                "story_body",
            ),
        )


@dataclass(frozen=True)
class NarrativeExtraction:
    video_summary: str
    narratives: list[Narrative]

    @classmethod
    def from_dict(cls, data: Any) -> NarrativeExtraction:
        if not isinstance(data, dict):
            raise ValueError("extraction result must be an object")
        narratives = data.get("narratives")
        if not isinstance(narratives, list):
            raise ValueError("narratives must be a list")
        return cls(
            video_summary=_require_string(data.get("video_summary"), "video_summary"),
            narratives=[Narrative.from_dict(item) for item in narratives],
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
