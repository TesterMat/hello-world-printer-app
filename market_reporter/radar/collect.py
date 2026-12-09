"""Zbieranie kandydatów na wypowiedzi: RSS agencji (Google News), oficjalne RSS (Fed, blogi spółek),
komunikaty 8-K z SEC, YouTube (opcjonalnie, z kluczem API). Dopasowanie osób i spółek, deduplikacja."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import feedparser

from .. import config
from ..news import google_news_url
from .sec_ext import html_to_text

log = logging.getLogger(__name__)
HERE = Path(__file__).parent
SOURCES = json.loads((HERE / "sources.json").read_text(encoding="utf-8"))
UA = {"User-Agent": "Mozilla/5.0 (RationalInvestor radar)"}
STATEMENT_VERBS = re.compile(
    r"\b(said|says|say|told|tells|warn(?:s|ed)?|expect(?:s|ed)?|predict(?:s|ed)?|according to|interview|remarks|"
    r"speech|testif(?:y|ies|ied)|keynote|announc(?:e|es|ed)|plans?|forecast|guidance|outlook|commented|"
    r"upgrade[sd]?|downgrade[sd]?|price target|podcast|letter|memo|blog)\b", re.I)


@dataclass
class Item:
    source: str
    source_type: str
    official: bool
    url: str
    title: str
    text: str
    published: str
    people: list = field(default_factory=list)
    companies: list = field(default_factory=list)

    @property
    def id(self) -> str:
        return hashlib.sha1((self.url or norm(self.title)).encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {**asdict(self), "id": self.id}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip()


def tokens(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]{3,}", norm(s))} - {"the", "and", "for", "with", "that", "from", "says", "said"}


def jaccard(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def verify_quote(quote: str, source_text: str) -> bool:
    """Cytat jest dosłowny, jeśli (po normalizacji znaków) występuje w tekście źródła."""
    q = norm(quote).strip(" \"'.,")
    return len(q) >= 12 and q in norm(source_text)


def _published(e) -> str:
    for k in ("published_parsed", "updated_parsed"):
        if e.get(k):
            return datetime(*e[k][:6], tzinfo=timezone.utc).isoformat()
    return datetime.now(timezone.utc).isoformat()


def fetch_page(url: str, max_chars: int = 40000) -> str:
    host = urllib.parse.urlparse(url).hostname or ""
    if not any(host == d or host.endswith("." + d) for d in SOURCES["official_domains"]):
        return ""
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return html_to_text(resp.read(3_000_000).decode("utf-8", "ignore"))[:max_chars]


def people_index(people: list[dict]) -> list[tuple[re.Pattern, dict]]:
    idx = []
    for p in people:
        names = [p["name"]] + [a for a in p.get("aliases", []) if len(a) > 3]
        idx.append((re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b", re.I), p))
    return idx


def company_index() -> list[tuple[re.Pattern, str]]:
    out = []
    for c in config.WATCHLIST:
        words = [c["name"]] + [w for w in c.get("query", "").split() if len(w) > 3]
        out.append((re.compile(r"\b(" + "|".join(re.escape(w) for w in set(words)) + r")\b", re.I), c["ticker"]))
    return out


def tag(item: Item, pidx, cidx) -> Item:
    hay = f"{item.title}\n{item.text[:20000]}"
    item.people = sorted({p["name"] for rx, p in pidx if rx.search(hay)})
    found = {t for rx, t in cidx if rx.search(hay)}
    for rx, p in pidx:
        if rx.search(hay):
            found |= {c for c in p.get("companies", []) if c != "*"}
    item.companies = sorted(set(item.companies) | found)
    return item


def _batched(xs: list, n: int):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def from_news(people: list[dict], roles: list[dict], now: datetime) -> tuple[list[Item], str]:
    items, errors = [], 0
    queries = [(" OR ".join(f'"{p["name"]}"' for p in batch), "agencja prasowa") for batch in _batched(people, 3)]
    queries += [(r["query"], r["type"]) for r in roles]
    for q, typ in queries:
        try:
            feed = feedparser.parse(google_news_url(q))
            for e in feed.entries[:15]:
                title = e.get("title", "")
                src = e.get("source", {}).get("title", "") if isinstance(e.get("source"), dict) else ""
                if src and title.endswith(f" - {src}"):
                    title = title[: -len(src) - 3]
                items.append(Item(source=src or "Google News", source_type=typ, official=False, url=e.get("link", ""),
                                  title=title, text="", published=_published(e)))
        except Exception as exc:
            errors += 1
            log.warning("Radar news %s: %s", q, exc)
    return items, f"OK ({len(items)})" if not errors else f"Częściowo ({errors} błędów)"


def from_official_rss(status: dict, page_budget: list[int]) -> list[Item]:
    items = []
    for s in SOURCES["rss"]:
        try:
            feed = feedparser.parse(s["url"], request_headers=UA)
            if feed.bozo and not feed.entries:
                raise RuntimeError(str(feed.get("bozo_exception", "brak wpisów")))
            for e in feed.entries[:10]:
                text = html_to_text(e.get("summary", "") or "")
                items.append(Item(source=s["name"], source_type=s["type"], official=True, url=e.get("link", ""),
                                  title=e.get("title", ""), text=text, published=_published(e),
                                  companies=[c for c in s["companies"] if c != "*"]))
            status[s["name"]] = f"OK ({len(feed.entries)})"
        except Exception as exc:
            status[s["name"]] = f"Niedostępne: {str(exc)[:80]}"
    return items


def enrich_pages(items: list[Item], page_budget: int = 8) -> None:
    """Dociąga pełną treść tylko ze stron oficjalnych (domeny z listy), w ramach limitu."""
    fetchers = {s["name"] for s in SOURCES["rss"] if s.get("fetch_page")}
    for it in items:
        if page_budget <= 0:
            break
        if it.official and it.source in fetchers and len(it.text) < 1500:
            try:
                it.text = fetch_page(it.url) or it.text
                page_budget -= 1
            except Exception as exc:
                log.warning("Strona %s: %s", it.url, exc)


def from_youtube(people: list[dict], state: dict, now: datetime, status: dict) -> list[Item]:
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key:
        status["YouTube"] = "Nie skonfigurowano (dodaj YOUTUBE_API_KEY - darmowy klucz Google Cloud)"
        return []
    last = state.get("youtube_last")
    if last and now - datetime.fromisoformat(last) < timedelta(hours=2):
        return []  # oszczędzanie dziennego limitu API
    state["youtube_last"] = now.isoformat()
    items = []
    after = (now - timedelta(hours=26)).strftime("%Y-%m-%dT%H:%M:%SZ")
    names = [p["name"] for p in people if p.get("type") in ("zarząd", "konkurencja", "dostawca")][:8]
    try:
        for name in names:
            q = urllib.parse.quote(SOURCES["youtube_queries"][0].format(name=name))
            url = (f"https://www.googleapis.com/youtube/v3/search?part=snippet&type=video&order=date&maxResults=5"
                   f"&publishedAfter={after}&q={q}&key={key}")
            data = json.loads(urllib.request.urlopen(url, timeout=20).read())
            for v in data.get("items", []):
                sn = v["snippet"]
                items.append(Item(source=f"YouTube: {sn['channelTitle']}", source_type="wideo", official=False,
                                  url=f"https://www.youtube.com/watch?v={v['id']['videoId']}", title=sn["title"],
                                  text=sn.get("description", ""), published=sn["publishedAt"].replace("Z", "+00:00")))
        status["YouTube"] = f"OK ({len(items)}) - tylko tytuły i opisy, bez transkrypcji"
    except Exception as exc:
        status["YouTube"] = f"Błąd: {str(exc)[:80]}"
    return items


def relevant(it: Item) -> bool:
    if not (it.people or it.companies or it.source_type in ("bank centralny", "polityk", "regulator", "analityk")):
        return False
    if it.official:
        return True
    return bool(STATEMENT_VERBS.search(it.title + " " + it.text[:500]))


def dedupe(items: list[Item], seen: dict, recent_titles: list[tuple[str, str]], threshold: float = 0.55):
    """Usuwa znane wpisy (po id) i powtórzenia tej samej historii z innych źródeł (podobieństwo tytułów).
    Zwraca (nowe, duplikaty jako [(item, id_oryginału)])."""
    fresh, dups, batch_titles = [], [], list(recent_titles)
    for it in sorted(items, key=lambda x: (not x.official, x.published)):
        if it.id in seen:
            continue
        match = next((sid for sid, t in batch_titles if jaccard(t, it.title) >= threshold), None)
        if match:
            dups.append((it, match))
            continue
        fresh.append(it)
        batch_titles.append((it.id, it.title))
    return fresh, dups
