from __future__ import annotations

import _bootstrap

import unittest

from research_market_narratives.schemas import ResearchReport


def stock(rank: int, symbol: str = "VRT") -> dict:
    return {
        "rank": rank,
        "symbol": symbol,
        "company": "Vertiv",
        "exposure_type": "direct",
        "recommendation_state": "candidate",
        "why_it_fits": "Power infrastructure exposure.",
        "supporting_evidence": ["One supporting fact."],
        "counter_evidence": ["One counterpoint."],
        "key_risk": "Valuation is elevated.",
        "catalyst": "New orders.",
        "invalidation_condition": "Orders slow.",
        "entry_condition": "Hold above $300.",
        "conviction_score": 70,
    }


def report() -> dict:
    return {
        "ranked_narrative_id": 7,
        "report_date": "2026-06-02",
        "title": "Data-center power demand",
        "status": "partially_validated",
        "executive_summary": "Evidence supports the direction but valuation matters.",
        "narrative_body": "Data centers may increase demand for power equipment.",
        "causal_chain": ["AI demand raises electricity use.", "Grid constraints raise equipment orders."],
        "supporting_evidence": ["One supporting fact."],
        "counter_evidence": ["One counterpoint."],
        "weakest_link": "Order conversion is uncertain.",
        "confidence_score": 72,
        "markdown_report": "# Data-center power demand\n\nA complete report.",
        "stock_candidates": [stock(1)],
    }


class ResearchReportTest(unittest.TestCase):
    def test_validates_ranked_stock_candidates(self) -> None:
        result = ResearchReport.from_dict(report())
        self.assertEqual(result.stock_candidates[0].symbol, "VRT")

    def test_requires_stock_candidates(self) -> None:
        payload = report()
        payload["stock_candidates"] = []
        with self.assertRaises(ValueError):
            ResearchReport.from_dict(payload)


if __name__ == "__main__":
    unittest.main()
