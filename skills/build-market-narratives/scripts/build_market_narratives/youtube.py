from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class YouTubeVideo:
    video_id: str
    url: str
    title: str
    channel_name: str
    channel_url: str
    channel_id: str
    published_at: str

    def source_age_hours(self, now: datetime | None = None) -> float:
        published = datetime.fromisoformat(self.published_at)
        return round(((now or datetime.now(UTC)) - published).total_seconds() / 3600, 2)


class YouTubeMetadataClient:
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or os.environ.get("YOUTUBE_API_KEY")

    def fetch(self, url: str, video_id: str) -> YouTubeVideo:
        if self.api_key:
            return self._fetch_from_data_api(url, video_id)
        return self._fetch_from_public_page(url, video_id)

    def latest_video_urls(self, channel_id: str, max_results: int = 5) -> list[str]:
        if not self.api_key:
            raise ValueError("YOUTUBE_API_KEY is required to poll channel uploads")
        channel_endpoint = "https://www.googleapis.com/youtube/v3/channels?" + urlencode(
            {"part": "contentDetails", "id": channel_id, "key": self.api_key}
        )
        with urlopen(channel_endpoint, timeout=10) as response:
            payload = json.load(response)
        if not payload.get("items"):
            raise ValueError(f"YouTube Data API returned no channel metadata for {channel_id}")
        uploads_id = payload["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        playlist_endpoint = "https://www.googleapis.com/youtube/v3/playlistItems?" + urlencode(
            {
                "part": "contentDetails",
                "playlistId": uploads_id,
                "maxResults": max_results,
                "key": self.api_key,
            }
        )
        with urlopen(playlist_endpoint, timeout=10) as response:
            playlist = json.load(response)
        return [
            f"https://www.youtube.com/watch?v={item['contentDetails']['videoId']}"
            for item in playlist.get("items", [])
        ]

    def _fetch_from_data_api(self, url: str, video_id: str) -> YouTubeVideo:
        endpoint = "https://www.googleapis.com/youtube/v3/videos?" + urlencode(
            {"part": "snippet", "id": video_id, "key": self.api_key}
        )
        with urlopen(endpoint, timeout=10) as response:
            payload = json.load(response)
        if not payload.get("items"):
            raise ValueError(f"YouTube Data API returned no metadata for {video_id}")
        snippet = payload["items"][0]["snippet"]
        return YouTubeVideo(
            video_id=video_id,
            url=url,
            title=snippet["title"],
            channel_name=snippet["channelTitle"],
            channel_url=self._oembed_channel_url(url),
            channel_id=snippet["channelId"],
            published_at=snippet["publishedAt"],
        )

    def _fetch_from_public_page(self, url: str, video_id: str) -> YouTubeVideo:
        endpoint = f"https://www.youtube.com/oembed?format=json&url={quote(url, safe='')}"
        with urlopen(endpoint, timeout=10) as response:
            payload = json.load(response)
        request = Request(url, headers={"Accept-Language": "en-US", "User-Agent": "Mozilla/5.0"})
        with urlopen(request, timeout=15) as response:
            html = response.read().decode("utf-8", "replace")
        publish_date = self._match(html, r'"publishDate":\{"simpleText":"([^"]+)"', "publish date")
        channel_id = self._match(html, r'"channelId":"(UC[^"]+)"', "channel id")
        return YouTubeVideo(
            video_id=video_id,
            url=url,
            title=payload["title"],
            channel_name=payload["author_name"],
            channel_url=payload["author_url"],
            channel_id=channel_id,
            published_at=datetime.strptime(publish_date, "%b %d, %Y").replace(tzinfo=UTC).isoformat(),
        )

    @staticmethod
    def _oembed_channel_url(url: str) -> str:
        endpoint = f"https://www.youtube.com/oembed?format=json&url={quote(url, safe='')}"
        with urlopen(endpoint, timeout=10) as response:
            return json.load(response)["author_url"]

    @staticmethod
    def _match(html: str, pattern: str, field_name: str) -> str:
        match = re.search(pattern, html)
        if not match:
            raise ValueError(f"YouTube page did not expose {field_name}")
        return match.group(1)
