"""Removes exact and near-duplicate articles before they reach the LLM.

Same story told by different outlets with different headlines is grouped later by the LLM;
here we only catch the cheap cases (same URL, almost identical title).
"""

import re
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.models import Article

TRACKING_PARAMS = re.compile(r"^(utm_\w+|ref|source|fbclid|gclid|mc_\w+)$", re.IGNORECASE)
TITLE_SIMILARITY = 0.88


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query) if not TRACKING_PARAMS.match(k)]
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit(("https", host, parts.path.rstrip("/"), urlencode(query), ""))


def _normalize_title(title: str) -> str:
    return re.sub(r"[^\w ]+", "", title.lower()).strip()


def deduplicate(articles: list[Article]) -> list[Article]:
    # Newer first, so the most recent copy of a story is kept
    articles = sorted(articles, key=lambda a: a.published, reverse=True)
    kept: list[Article] = []
    seen_urls: set[str] = set()
    for article in articles:
        url = normalize_url(article.url)
        if url in seen_urls:
            continue
        title = _normalize_title(article.title)
        twin = next((k for k in kept
                     if SequenceMatcher(None, title, _normalize_title(k.title)).ratio() >= TITLE_SIMILARITY), None)
        if twin:
            twin.related_sources.append(article.source)
            continue
        seen_urls.add(url)
        kept.append(article)
    return kept
