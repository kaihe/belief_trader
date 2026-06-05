from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass, asdict
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from research_market_narratives.config import DeepResearchConfig

SEARCH_BASE_URL = "https://www.bing.com/search"
USER_AGENT = "Mozilla/5.0"


@dataclass(frozen=True)
class WebEvidence:
    source_type: str
    title: str
    url: str
    query: str
    excerpt: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg"}:
            self.skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg"} and self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            text = " ".join(data.split())
            if text:
                self.parts.append(text)


class WebResearchClient:
    def __init__(
        self,
        max_queries: int = 8,
        results_per_query: int = 3,
        max_pages: int = 16,
        max_excerpt_chars: int = 8000,
    ) -> None:
        self.max_queries = max_queries
        self.results_per_query = results_per_query
        self.max_pages = max_pages
        self.max_excerpt_chars = max_excerpt_chars

    @classmethod
    def from_config(cls, config: DeepResearchConfig) -> "WebResearchClient":
        return cls(
            max_queries=config.max_queries,
            results_per_query=config.results_per_query,
            max_pages=config.max_pages,
            max_excerpt_chars=config.max_excerpt_chars,
        )

    def collect(self, queries: list[str]) -> list[dict[str, str]]:
        evidence = []
        seen_urls = set()
        for query in queries[: self.max_queries]:
            for title, url in self.search(query)[: self.results_per_query]:
                if len(evidence) >= self.max_pages:
                    return evidence
                if url in seen_urls or not self._is_fetchable(url):
                    continue
                seen_urls.add(url)
                try:
                    excerpt = self.fetch_excerpt(url)
                except Exception:
                    continue
                if excerpt:
                    evidence.append(WebEvidence("web_page", title, url, query, excerpt).to_dict())
        return evidence

    def search(self, query: str) -> list[tuple[str, str]]:
        url = f"{SEARCH_BASE_URL}?{urlencode({'q': query})}"
        request = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(request, timeout=15) as response:
            page = response.read().decode("utf-8", "replace")
        results = []
        for block in re.findall(r'<li class="b_algo".*?</li>', page, re.S):
            match = re.search(r'<h2[^>]*><a[^>]*href="([^"]+)"[^>]*>(.*?)</a>', block, re.S)
            if not match:
                continue
            target = self._decode_bing_url(html.unescape(match.group(1)))
            title = re.sub(r"<.*?>", "", html.unescape(match.group(2))).strip()
            results.append((title, target))
        return results

    def fetch_excerpt(self, url: str) -> str:
        request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US"})
        with urlopen(request, timeout=15) as response:
            content_type = response.headers.get("Content-Type", "")
            if "text/html" not in content_type:
                return ""
            page = response.read(750_000).decode("utf-8", "replace")
        parser = _TextExtractor()
        parser.feed(page)
        return " ".join(parser.parts)[: self.max_excerpt_chars]

    @staticmethod
    def _decode_bing_url(url: str) -> str:
        parsed = urlparse(url)
        encoded = parse_qs(parsed.query).get("u", [""])[0]
        if parsed.netloc == "www.bing.com" and encoded.startswith("a1"):
            payload = encoded[2:]
            payload += "=" * (-len(payload) % 4)
            try:
                return base64.urlsafe_b64decode(payload).decode()
            except Exception:
                return url
        return url

    @staticmethod
    def _is_fetchable(url: str) -> bool:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and parsed.netloc not in {
            "www.bing.com",
            "bing.com",
            "www.youtube.com",
            "youtube.com",
        }
