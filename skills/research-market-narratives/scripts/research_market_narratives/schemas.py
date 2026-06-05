from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


def _require_string(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


def _string_list(value: Any, field_name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"{field_name} must be a list of non-empty strings")
    return [item.strip() for item in value]


@dataclass(frozen=True)
class StockCandidate:
    rank: int
    symbol: str
    company: str
    exposure_type: str
    recommendation_state: str
    why_it_fits: str
    supporting_evidence: list[str]
    counter_evidence: list[str]
    key_risk: str
    catalyst: str
    invalidation_condition: str
    entry_condition: str
    conviction_score: int

    @classmethod
    def from_dict(cls, data: Any) -> StockCandidate:
        if not isinstance(data, dict):
            raise ValueError("stock candidate entries must be objects")
        rank = data.get("rank")
        conviction = data.get("conviction_score")
        if not isinstance(rank, int) or isinstance(rank, bool) or rank < 1:
            raise ValueError("stock candidate rank must be a positive integer")
        if data.get("exposure_type") not in ("direct", "indirect", "speculative"):
            raise ValueError("exposure_type must be direct, indirect, or speculative")
        if data.get("recommendation_state") not in ("candidate", "watchlist", "reject"):
            raise ValueError("recommendation_state must be candidate, watchlist, or reject")
        if not isinstance(conviction, int) or isinstance(conviction, bool) or not 0 <= conviction <= 100:
            raise ValueError("conviction_score must be an integer between 0 and 100")
        return cls(
            rank=rank,
            symbol=_require_string(data.get("symbol"), "symbol").upper(),
            company=_require_string(data.get("company"), "company"),
            exposure_type=data["exposure_type"],
            recommendation_state=data["recommendation_state"],
            why_it_fits=_require_string(data.get("why_it_fits"), "why_it_fits"),
            supporting_evidence=_string_list(data.get("supporting_evidence"), "supporting_evidence"),
            counter_evidence=_string_list(data.get("counter_evidence"), "counter_evidence"),
            key_risk=_require_string(data.get("key_risk"), "key_risk"),
            catalyst=_require_string(data.get("catalyst"), "catalyst"),
            invalidation_condition=_require_string(data.get("invalidation_condition"), "invalidation_condition"),
            entry_condition=_require_string(data.get("entry_condition"), "entry_condition"),
            conviction_score=conviction,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ResearchReport:
    ranked_narrative_id: int
    report_date: str
    title: str
    status: str
    executive_summary: str
    narrative_body: str
    causal_chain: list[str]
    supporting_evidence: list[str]
    counter_evidence: list[str]
    weakest_link: str
    confidence_score: int
    markdown_report: str
    stock_candidates: list[StockCandidate]

    @classmethod
    def from_dict(cls, data: Any) -> ResearchReport:
        if not isinstance(data, dict):
            raise ValueError("research result must be an object")
        ranked_narrative_id = data.get("ranked_narrative_id")
        confidence = data.get("confidence_score")
        stocks = [StockCandidate.from_dict(item) for item in data.get("stock_candidates", [])]
        if not isinstance(ranked_narrative_id, int) or isinstance(ranked_narrative_id, bool):
            raise ValueError("ranked_narrative_id must be an integer")
        if data.get("status") not in ("validated", "partially_validated", "rejected", "unresolved"):
            raise ValueError("status must be validated, partially_validated, rejected, or unresolved")
        if not isinstance(confidence, int) or isinstance(confidence, bool) or not 0 <= confidence <= 100:
            raise ValueError("confidence_score must be an integer between 0 and 100")
        if not stocks:
            raise ValueError("research report must contain at least one stock candidate")
        if sorted(item.rank for item in stocks) != list(range(1, len(stocks) + 1)):
            raise ValueError("stock candidates must have unique consecutive ranks starting at 1")
        if len({item.symbol for item in stocks}) != len(stocks):
            raise ValueError("stock candidate symbols must be unique")
        return cls(
            ranked_narrative_id=ranked_narrative_id,
            report_date=_require_string(data.get("report_date"), "report_date"),
            title=_require_string(data.get("title"), "title"),
            status=data["status"],
            executive_summary=_require_string(data.get("executive_summary"), "executive_summary"),
            narrative_body=_require_string(data.get("narrative_body"), "narrative_body"),
            causal_chain=_string_list(data.get("causal_chain"), "causal_chain"),
            supporting_evidence=_string_list(data.get("supporting_evidence"), "supporting_evidence"),
            counter_evidence=_string_list(data.get("counter_evidence"), "counter_evidence"),
            weakest_link=_require_string(data.get("weakest_link"), "weakest_link"),
            confidence_score=confidence,
            markdown_report=_require_string(data.get("markdown_report"), "markdown_report"),
            stock_candidates=stocks,
        )
