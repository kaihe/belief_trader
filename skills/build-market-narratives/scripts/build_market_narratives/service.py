from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import parse_qs, urlparse

from build_market_narratives.repository import (
    enabled_channels,
    known_episode,
    processed_episode_artifact,
    save_extraction,
)
from build_market_narratives.schemas import NarrativeExtraction
from build_market_narratives.youtube import YouTubeMetadataClient


class NarrativeExtractor(Protocol):
    def extract(self, youtube_url: str) -> NarrativeExtraction: ...


def youtube_video_id(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    if host == "youtube.com" and parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    elif host == "youtu.be":
        video_id = parsed.path.removeprefix("/").split("/", 1)[0]
    else:
        video_id = ""
    if not video_id:
        raise ValueError("expected a YouTube watch or youtu.be URL")
    return video_id


class NarrativeBuilder:
    def __init__(
        self,
        extractor: NarrativeExtractor | None,
        output_dir: Path,
        database_path: Path,
        metadata_client: YouTubeMetadataClient | None = None,
    ) -> None:
        self.extractor = extractor
        self.output_dir = output_dir
        self.database_path = database_path
        self.metadata_client = metadata_client or YouTubeMetadataClient()

    def build(self, youtube_url: str) -> Path:
        video_id = youtube_video_id(youtube_url)
        existing_artifact = processed_episode_artifact(self.database_path, video_id)
        if existing_artifact is not None:
            return Path(existing_artifact)
        video = self.metadata_client.fetch(youtube_url, video_id)
        if self.extractor is None:
            raise ValueError("an extractor is required to build narratives")
        extraction = self.extractor.extract(youtube_url)
        created_at = datetime.now(UTC)
        payload = {
            "video_id": video_id,
            "video_url": youtube_url,
            "created_at": created_at.isoformat(),
            **extraction.to_dict(),
        }
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / f"{created_at:%Y%m%dT%H%M%SZ}_{video_id}.json"
        output_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        save_extraction(self.database_path, video, extraction, output_path)
        return output_path

    def import_artifact(self, artifact_path: Path) -> None:
        payload = json.loads(artifact_path.read_text(encoding="utf-8"))
        youtube_url = payload["video_url"]
        video_id = youtube_video_id(youtube_url)
        video = self.metadata_client.fetch(youtube_url, video_id)
        extraction = NarrativeExtraction.from_dict(payload)
        save_extraction(self.database_path, video, extraction, artifact_path)

    def poll_channels(self, max_results: int = 1) -> list[Path]:
        # Only the single most recent upload per channel is considered, regardless of max_results.
        outputs = []
        for channel in enabled_channels(self.database_path):
            if not channel["external_id"]:
                continue
            urls = self.metadata_client.latest_video_urls(channel["external_id"], 1)
            if not urls:
                continue
            url = urls[0]
            if known_episode(self.database_path, youtube_video_id(url)):
                continue
            outputs.append(self.build(url))
        return outputs
