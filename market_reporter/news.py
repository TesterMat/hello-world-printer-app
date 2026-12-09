"""Pobieranie newsów z RSS (Google News + wybrane kanały)."""
from __future__ import annotations

import hashlib
import logging
import re
import urllib.parse
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

import feedparser

from . import config

log = logging.getLogger(__name__)


@dataclass
class NewsItem:
    section: str
    title: str
    link: str
    source: str
    published: str  # ISO 8601 UTC

    @property
    def key(self) -> str:
        norm = re.sub(r"\W+", " ", self.title.lower()).strip()
        return hashlib.sha1(norm.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        d = asdict(self)
        d["key"] = self.key
        return d


def google_news_url(query: str) -> str:
    q = urllib.parse.quote(f"{query} when:1d")
    return f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en"


def _parse_date(entry) -> datetime | None:
    for attr in ("published", "updated"):
        raw = entry.get(attr)
        if raw:
            try:
                dt = parsedate_to_datetime(raw)
                return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                pass
    return None


def parse_feed(section: str, content, now: datetime) -> list[NewsItem]:
    """Parsuje treść/URL kanału RSS do listy NewsItem (tylko świeże)."""
    feed = feedparser.parse(content)
    cutoff = now - timedelta(hours=config.NEWS_LOOKBACK_HOURS)
    items = []
    for e in feed.entries:
        published = _parse_date(e)
        if published and published < cutoff:
            continue
        title = (e.get("title") or "").strip()
        source = ""
        if e.get("source") and isinstance(e.source, dict):
            source = e.source.get("title", "")
        # Google News dokleja " - Źródło" do tytułu
        if " - " in title and not source:
            title, source = title.rsplit(" - ", 1)
        elif source and title.endswith(f" - {source}"):
            title = title[: -len(source) - 3]
        if not source:
            source = feed.feed.get("title", "")
        items.append(NewsItem(
            section=section,
            title=title,
            link=e.get("link", ""),
            source=source,
            published=(published or now).astimezone(timezone.utc).isoformat(),
        ))
    return items


def fetch_all(now: datetime | None = None) -> dict[str, list[NewsItem]]:
    now = now or datetime.now(timezone.utc)
    result: dict[str, list[NewsItem]] = {}
    for section in config.NEWS_QUERIES.keys() | config.EXTRA_FEEDS.keys():
        urls = [google_news_url(q) for q in config.NEWS_QUERIES.get(section, [])]
        urls += config.EXTRA_FEEDS.get(section, [])
        seen, items = set(), []
        for url in urls:
            try:
                for item in parse_feed(section, url, now):
                    if item.key not in seen:
                        seen.add(item.key)
                        items.append(item)
            except Exception as exc:  # jeden zły kanał nie psuje raportu
                log.warning("Błąd kanału %s: %s", url, exc)
        items.sort(key=lambda i: i.published, reverse=True)
        result[section] = items[: config.MAX_NEWS_PER_SECTION]
    # stała kolejność sekcji
    order = list(config.NEWS_QUERIES) + [s for s in config.EXTRA_FEEDS if s not in config.NEWS_QUERIES]
    return {s: result.get(s, []) for s in order}
