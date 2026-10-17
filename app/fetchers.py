"""Collects articles from RSS feeds and public APIs."""

import html
import logging
import re
from datetime import datetime, timedelta, timezone

import feedparser
import httpx

from app.models import Article

log = logging.getLogger(__name__)

USER_AGENT = "Mozilla/5.0 (Macintosh) ai-news-digest/0.1"
TIMEOUT = 20

AI_KEYWORDS = re.compile(
    r"\b(ai|a\.i\.|yapay zek[aâ]|artificial intelligence|machine learning|makine öğren\w*|"
    r"deep learning|derin öğren\w*|llm\w*|gpt[-\w]*|chatgpt|openai|anthropic|claude|gemini|"
    r"deepmind|mistral|llama|deepseek|qwen|grok|xai|copilot|hugging ?face|nvidia|"
    r"neural|transformer\w*|diffusion|data scien\w*|veri bilim\w*|veri anali\w*|"
    r"pytorch|tensorflow|pandas|polars|scikit|jupyter|agent\w*|ajan|model)\b",
    re.IGNORECASE,
)


def _clean_text(raw: str, limit: int = 400) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text[:limit]


def _entry_datetime(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime(*value[:6], tzinfo=timezone.utc)
    return None


def _get(client: httpx.Client, url: str, **kwargs) -> httpx.Response:
    response = client.get(url, **kwargs)
    response.raise_for_status()
    return response


def fetch_rss(client: httpx.Client, feed: dict, since: datetime) -> list[Article]:
    response = _get(client, feed["url"])
    parsed = feedparser.parse(response.content)
    articles = []
    for entry in parsed.entries:
        published = _entry_datetime(entry)
        if published is None or published < since:
            continue
        title = _clean_text(entry.get("title", ""), 300)
        snippet = _clean_text(entry.get("summary", ""))
        if feed.get("keyword_filter") and not AI_KEYWORDS.search(f"{title} {snippet}"):
            continue
        articles.append(Article(feed["name"], title, entry.get("link", ""), published, snippet))
    return articles


def fetch_hacker_news(client: httpx.Client, config: dict, since: datetime) -> list[Article]:
    params = {
        "tags": "story",
        "numericFilters": f"created_at_i>{int(since.timestamp())},points>={config['min_points']}",
        "hitsPerPage": 200,
    }
    hits = _get(client, "https://hn.algolia.com/api/v1/search_by_date", params=params).json()["hits"]
    articles = []
    for hit in hits:
        title = hit.get("title") or ""
        if not AI_KEYWORDS.search(title):
            continue
        discussion = f"https://news.ycombinator.com/item?id={hit['objectID']}"
        articles.append(Article(
            source="Hacker News",
            title=title,
            url=hit.get("url") or discussion,
            published=datetime.fromtimestamp(hit["created_at_i"], tz=timezone.utc),
            snippet=f"{hit['points']} puan, {hit.get('num_comments', 0)} yorum. Tartışma: {discussion}",
        ))
    return articles


def fetch_hf_daily_papers(client: httpx.Client, config: dict, since: datetime) -> list[Article]:
    papers = _get(client, "https://huggingface.co/api/daily_papers", params={"limit": 100}).json()
    articles = []
    for item in papers:
        paper = item["paper"]
        submitted = datetime.fromisoformat(paper["submittedOnDailyAt"].replace("Z", "+00:00"))
        if submitted < since - timedelta(days=1) or paper.get("upvotes", 0) < config["daily_papers_min_upvotes"]:
            continue
        articles.append(Article(
            source="HF Daily Papers",
            title=paper["title"],
            url=f"https://huggingface.co/papers/{paper['id']}",
            published=submitted,
            snippet=_clean_text(paper.get("ai_summary") or paper.get("summary", "")) + f" ({paper['upvotes']} oy)",
        ))
    return articles


def fetch_hf_trending_models(client: httpx.Client, config: dict, since: datetime) -> list[Article]:
    params = {"sort": "trendingScore", "limit": config["trending_models_limit"]}
    models = _get(client, "https://huggingface.co/api/models", params=params).json()
    max_age = datetime.now(timezone.utc) - timedelta(days=config["trending_models_max_age_days"])
    articles = []
    for model in models:
        created = datetime.fromisoformat(model["createdAt"].replace("Z", "+00:00"))
        if created < max_age:
            continue
        articles.append(Article(
            source="HF Trending Models",
            title=f"Trend olan yeni model: {model['id']}",
            url=f"https://huggingface.co/{model['id']}",
            published=created,
            snippet=(f"Görev: {model.get('pipeline_tag') or '-'}, {model.get('likes', 0)} beğeni, "
                     f"{model.get('downloads', 0)} indirme. Etiketler: {', '.join(model.get('tags', [])[:8])}"),
        ))
    return articles


# Stable releases look like "v2.3.1"; CI tags ("trunk/abc123") and pre-releases (rc, dev, beta) are skipped
RELEASE_TAG = re.compile(r"/releases/tag/v?\d+\.\d+[\w.\-]*$")
PRE_RELEASE = re.compile(r"(rc|dev|alpha|beta|nightly)\d*", re.IGNORECASE)


def fetch_github_release(client: httpx.Client, repo: str, since: datetime) -> list[Article]:
    feed = {"name": f"GitHub · {repo}", "url": f"https://github.com/{repo}/releases.atom"}
    articles = [a for a in fetch_rss(client, feed, since) if RELEASE_TAG.search(a.url) and not PRE_RELEASE.search(a.url.rsplit("/", 1)[-1])]
    for article in articles:
        article.title = f"{repo} {article.title} sürümü yayınlandı"
    return articles


def fetch_all(config: dict, since: datetime) -> tuple[list[Article], list[str]]:
    """Runs every fetcher; a failing source is logged and skipped instead of stopping the run."""
    jobs = [(feed["name"], fetch_rss, feed) for feed in config.get("rss_feeds", [])]

    hn = config.get("hacker_news", {})
    if hn.get("enabled"):
        jobs.append(("Hacker News", fetch_hacker_news, hn))

    hf = config.get("huggingface", {})
    if hf.get("daily_papers"):
        jobs.append(("HF Daily Papers", fetch_hf_daily_papers, hf))
    if hf.get("trending_models"):
        jobs.append(("HF Trending Models", fetch_hf_trending_models, hf))

    for repo in config.get("github_releases", []):
        jobs.append((f"GitHub · {repo}", fetch_github_release, repo))

    articles, failures = [], []
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(headers=headers, timeout=TIMEOUT, follow_redirects=True) as client:
        for name, fetcher, arg in jobs:
            try:
                found = fetcher(client, arg, since)
                log.info("%-32s %3d haber", name, len(found))
                articles.extend(found)
            except Exception as exc:
                log.warning("%-32s HATA: %s", name, exc)
                failures.append(name)
    return articles, failures
