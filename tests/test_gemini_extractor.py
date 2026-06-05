from __future__ import annotations

import _bootstrap

import json
import sys
import types
import unittest
from unittest.mock import patch

from build_market_narratives.gemini_extractor import GeminiNarrativeExtractor


class FakeModels:
    def __init__(self, responses: list[dict]) -> None:
        self.responses = responses
        self.calls: list[dict] = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        return types.SimpleNamespace(text=json.dumps(self.responses.pop(0)))


class GeminiExtractorTest(unittest.TestCase):
    def test_extracts_titled_narrative_stories_with_one_flash_call(self) -> None:
        models = FakeModels(
            [
                {
                    "video_summary": "Data centers may increase power demand.",
                    "narratives": [
                        {
                            "title": "Power demand",
                            "story_body": "Data centers may increase power demand.",
                        }
                    ],
                },
            ]
        )
        client = types.SimpleNamespace(models=models)
        fake_types = types.SimpleNamespace(
            Content=lambda **kwargs: types.SimpleNamespace(**kwargs),
            Part=lambda **kwargs: types.SimpleNamespace(**kwargs),
            FileData=lambda **kwargs: types.SimpleNamespace(**kwargs),
        )
        fake_genai = types.ModuleType("google.genai")
        fake_genai.Client = lambda api_key: client
        fake_genai.types = fake_types
        fake_google = types.ModuleType("google")
        fake_google.genai = fake_genai

        with patch.dict(sys.modules, {"google": fake_google, "google.genai": fake_genai}):
            extraction = GeminiNarrativeExtractor(
                api_key="test-key",
                model="flash-model",
            ).extract("https://www.youtube.com/watch?v=abc123")

        self.assertEqual(extraction.narratives[0].title, "Power demand")
        self.assertEqual(extraction.narratives[0].story_body, "Data centers may increase power demand.")
        self.assertEqual([call["model"] for call in models.calls], ["flash-model"])
        schema = models.calls[0]["config"]["response_json_schema"]
        self.assertEqual(schema["properties"]["narratives"]["items"]["required"], ["title", "story_body"])


if __name__ == "__main__":
    unittest.main()
