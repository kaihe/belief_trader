from __future__ import annotations

import json
import os
from importlib.resources import files
from typing import Any

from build_market_narratives.schemas import NarrativeExtraction

DEFAULT_MODEL = "gemini-3-flash-preview"

NARRATIVE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "video_summary": {
            "type": "string",
            "description": "A concise summary of the video's market discussion.",
        },
        "narratives": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "story_body": {"type": "string"},
                },
                "required": ["title", "story_body"],
            },
        },
    },
    "required": ["video_summary", "narratives"],
}


class GeminiNarrativeExtractor:
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is required")
        self.model = (
            model
            or os.environ.get("GEMINI_MODEL")
            or DEFAULT_MODEL
        )

    def extract(self, youtube_url: str) -> NarrativeExtraction:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        prompt = files("build_market_narratives.prompts").joinpath("narrative_builder.md").read_text()
        response = client.models.generate_content(
            model=self.model,
            contents=types.Content(
                parts=[
                    types.Part(file_data=types.FileData(file_uri=youtube_url)),
                    types.Part(text=prompt),
                ]
            ),
            config={
                "response_mime_type": "application/json",
                "response_json_schema": NARRATIVE_SCHEMA,
            },
        )
        if not response.text:
            raise ValueError("Gemini returned an empty response")
        return NarrativeExtraction.from_dict(json.loads(response.text))
