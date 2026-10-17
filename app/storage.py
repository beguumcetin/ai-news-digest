"""SQLite store: remembers which articles were already sent, and archives every digest item."""

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.dedupe import normalize_url
from app.models import Article

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_articles (
    url TEXT PRIMARY KEY,
    title TEXT,
    first_seen TEXT
);
CREATE TABLE IF NOT EXISTS digest_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    digest_date TEXT,
    source TEXT,
    url TEXT,
    title TEXT,
    title_tr TEXT,
    summary_tr TEXT,
    category TEXT,
    importance INTEGER,
    published TEXT
);
"""


class Storage:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path)
        self.conn.executescript(SCHEMA)

    def filter_unseen(self, articles: list[Article]) -> list[Article]:
        seen = {row[0] for row in self.conn.execute("SELECT url FROM seen_articles")}
        return [a for a in articles if normalize_url(a.url) not in seen]

    def mark_seen(self, articles: list[Article]) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.conn.executemany(
            "INSERT OR IGNORE INTO seen_articles VALUES (?, ?, ?)",
            [(normalize_url(a.url), a.title, now) for a in articles],
        )
        self.conn.commit()

    def save_digest(self, digest_date: str, articles: list[Article]) -> None:
        self.conn.executemany(
            "INSERT INTO digest_items (digest_date, source, url, title, title_tr, summary_tr, "
            "category, importance, published) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(digest_date, a.source, a.url, a.title, a.title_tr, a.summary_tr,
              a.category, a.importance, a.published.isoformat()) for a in articles],
        )
        self.conn.commit()
