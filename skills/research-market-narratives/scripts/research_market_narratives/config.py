from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parents[2] / "config.json"


@dataclass(frozen=True)
class DeepResearchConfig:
    """Tunable knobs for the deep-research loop.

    Time horizon sets the trading window the hypothesis must target; iteration
    budget controls how *deep* the loop goes; retrieval limits cap how much the web
    tool fetches per round; the quality gates decide when the loop is allowed to
    stop; model routing splits cheap gathering from strong synthesis.
    """

    # Opportunity horizon (大胆假设: the trading window the thesis must target)
    time_horizon: str = "medium-to-long term (several weeks to a few quarters)"

    # Iteration budget (depth x breadth)
    max_iterations: int = 4
    min_sub_questions: int = 3
    max_sub_questions: int = 6

    # Retrieval limits (passed to WebResearchClient)
    max_queries: int = 8
    results_per_query: int = 3
    max_pages: int = 16
    max_excerpt_chars: int = 8000

    # Termination / quality gates
    min_sources: int = 5
    confidence_threshold: int = 60
    require_contradictory_evidence: bool = True

    # Model routing
    research_model: str = "claude-haiku-4-5"
    synthesis_model: str = "claude-opus-4-8"

    @classmethod
    def load(cls, path: Path | None = None) -> "DeepResearchConfig":
        """Built-in defaults, overlaid with any keys in the JSON config file.

        Unknown keys are ignored; known keys are type-checked against the defaults.
        """
        config_path = path if path is not None else DEFAULT_CONFIG_PATH
        if not config_path.exists():
            return cls()
        raw = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("deep-research config must be a JSON object")
        known = {field.name: field.type for field in fields(cls)}
        overrides: dict[str, Any] = {}
        for key, value in raw.items():
            if key not in known:
                continue
            _check_type(key, value)
            overrides[key] = value
        return cls(**overrides)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _check_type(key: str, value: Any) -> None:
    if key == "require_contradictory_evidence":
        if not isinstance(value, bool):
            raise ValueError(f"{key} must be a boolean")
        return
    if key in {"research_model", "synthesis_model", "time_horizon"}:
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{key} must be a non-empty string")
        return
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        raise ValueError(f"{key} must be a non-negative integer")
