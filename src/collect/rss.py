"""Collect articles from the RSS feeds listed in config/sources.yaml."""
from __future__ import annotations

import html
import logging
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import feedparser
import requests
import yaml

from src.db.connection import connect

log = logging.getLogger(__name__)

SOURCES_FILE = Path("config/sources.yaml")
USER_AGENT = "weekly-it-ai-digest/0.1 (personal project)"
TIMEOUT_SECONDS = 20


def strip_html(raw: str | None) -> str:
    """Turn an HTML snippet into plain text."""
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def load_sources(path: Path = SOURCES_FILE) -> list[dict]:
    data = yaml.safe_load(path.read_text()) or {}
    return data.get("sources", [])


def fetch_feed(url: str) -> bytes:
    response = requests.get(
        url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
    )
    response.raise_for_status()
    return response.content


def parse_feed(content: bytes | str) -> list[dict]:
    """Return a list of {title, url, published_at, text} from raw feed content."""
    parsed = feedparser.parse(content)
    items = []
    for entry in parsed.entries:
        title = strip_html(entry.get("title"))
        url = entry.get("link")
        if not title or not url:
            continue
        body = ""
        if entry.get("content"):
            body = entry["content"][0].get("value", "")
        body = body or entry.get("summary", "")
        published = None
        if entry.get("published_parsed"):
            published = datetime(
                *entry.published_parsed[:6], tzinfo=timezone.utc
            ).isoformat()
        items.append(
            {
                "title": title,
                "url": url,
                "published_at": published,
                "text": strip_html(body),
            }
        )
    return items


def sync_sources(conn: sqlite3.Connection, sources: list[dict]) -> dict[str, int]:
    """Make the sources table match the config file. Returns {url: source_id}."""
    ids = {}
    for source in sources:
        conn.execute(
            """
            INSERT INTO sources (name, url, type, topic, active)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(url) DO UPDATE SET
                name = excluded.name,
                type = excluded.type,
                topic = excluded.topic,
                active = excluded.active
            """,
            (
                source["name"],
                source["url"],
                source.get("type", "rss"),
                source.get("topic"),
                1 if source.get("active", True) else 0,
            ),
        )
        row = conn.execute(
            "SELECT id FROM sources WHERE url = ?", (source["url"],)
        ).fetchone()
        ids[source["url"]] = row["id"]
    conn.commit()
    return ids


def store_articles(conn: sqlite3.Connection, source_id: int, items: list[dict]) -> int:
    """Insert new articles (skipping known URLs). Returns how many were new."""
    new = 0
    for item in items:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO articles (source_id, title, url, published_at, text)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                source_id,
                item["title"],
                item["url"],
                item["published_at"],
                item["text"],
            ),
        )
        new += cursor.rowcount
    conn.commit()
    return new


def collect(db_path: str | None = None, sources_path: Path = SOURCES_FILE) -> dict[str, int]:
    """Fetch every active source. Returns {source name: new article count}."""
    conn = connect(db_path)
    sources = load_sources(sources_path)
    ids = sync_sources(conn, sources)
    results: dict[str, int] = {}
    for source in sources:
        if not source.get("active", True):
            continue
        name = source["name"]
        try:
            items = parse_feed(fetch_feed(source["url"]))
        except Exception as error:  # one broken feed must not stop the others
            log.warning("Skipping %s: %s", name, error)
            results[name] = 0
            continue
        results[name] = store_articles(conn, ids[source["url"]], items)
    conn.close()
    return results
