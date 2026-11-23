"""Download each collected article's page and store its main text in articles.text.

RSS feeds often carry only a teaser, so cards would be summarized from too little text.
This step fetches the page itself and extracts the article body with trafilatura.

Pages that block us (robots.txt, 401/403/429/451) or fail (network errors, non-HTML,
no usable text) are skipped: the article keeps its RSS text and is not retried.

Run on its own with: python -m src.collect.article_text
"""
from __future__ import annotations

import logging
import sqlite3
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests
import trafilatura

from src.collect.rss import TIMEOUT_SECONDS, USER_AGENT
from src.db.connection import connect

log = logging.getLogger(__name__)

BLOCKED_STATUS_CODES = {401, 403, 429, 451}
MIN_TEXT_CHARS = 300  # shorter than this is a teaser, paywall or error page
MAX_PAGE_BYTES = 5_000_000
DELAY_SECONDS = 1.0  # pause between page downloads, to be polite


class Blocked(Exception):
    """The site refused us (robots.txt or an HTTP status that means 'go away')."""


class FetchFailed(Exception):
    """The page couldn't be downloaded or had no usable text."""


def robots_allows(url: str, cache: dict[str, RobotFileParser | None]) -> bool:
    """Check the site's robots.txt for our user agent. One fetch per site."""
    parts = urlsplit(url)
    site = f"{parts.scheme}://{parts.netloc}"
    if site not in cache:
        cache[site] = _load_robots(site)
    parser = cache[site]
    return parser is None or parser.can_fetch(USER_AGENT, url)


def _load_robots(site: str) -> RobotFileParser | None:
    """Return a parser, or None if there are no rules (everything allowed)."""
    try:
        response = requests.get(
            f"{site}/robots.txt",
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
    except requests.RequestException:
        return None  # can't read the rules; the page fetch will fail if the site is down
    parser = RobotFileParser()
    if response.status_code in (401, 403):
        parser.disallow_all = True  # same convention as urllib.robotparser
    elif response.status_code == 200:
        parser.parse(response.text.splitlines())
    else:
        return None
    return parser


def download(url: str) -> tuple[bytes, str]:
    """Return (page bytes, final URL after redirects)."""
    try:
        with requests.get(
            url,
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
            stream=True,
        ) as response:
            if response.status_code in BLOCKED_STATUS_CODES:
                raise Blocked(f"HTTP {response.status_code}")
            if response.status_code >= 400:
                raise FetchFailed(f"HTTP {response.status_code}")
            content_type = response.headers.get("Content-Type", "")
            if content_type and "html" not in content_type:
                raise FetchFailed(f"not a web page ({content_type})")
            body = b""
            for chunk in response.iter_content(64 * 1024):
                body += chunk
                if len(body) > MAX_PAGE_BYTES:
                    raise FetchFailed("page too large")
            return body, response.url
    except requests.RequestException as error:
        raise FetchFailed(str(error)) from error


def extract_text(page: bytes | str, url: str | None = None) -> str | None:
    """Return the article's main text, or None if there isn't enough of it."""
    text = trafilatura.extract(
        page, url=url, include_comments=False, include_tables=False
    )
    if not text or len(text) < MIN_TEXT_CHARS:
        return None
    return text.strip()


def fetch_article_text(url: str, robots_cache: dict) -> tuple[str, str | None]:
    """Return (status, text). Status is 'ok', 'blocked' or 'failed'."""
    try:
        if not robots_allows(url, robots_cache):
            raise Blocked("disallowed by robots.txt")
        page, final_url = download(url)
        text = extract_text(page, final_url)
        if text is None:
            raise FetchFailed("no article text found")
        return "ok", text
    except Blocked as reason:
        log.info("Blocked %s: %s", url, reason)
        return "blocked", None
    except FetchFailed as reason:
        log.info("Failed %s: %s", url, reason)
        return "failed", None


def pending_articles(conn: sqlite3.Connection, limit: int | None = None) -> list[sqlite3.Row]:
    """Articles whose page hasn't been tried yet, oldest first."""
    sql = "SELECT id, url FROM articles WHERE text_status IS NULL ORDER BY id"
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    return conn.execute(sql).fetchall()


def fetch_texts(
    db_path: str | None = None,
    limit: int | None = None,
    delay: float = DELAY_SECONDS,
) -> dict[str, int]:
    """Fetch text for every untried article. Returns {'ok': n, 'blocked': n, 'failed': n}."""
    conn = connect(db_path)
    counts = {"ok": 0, "blocked": 0, "failed": 0}
    robots_cache: dict[str, RobotFileParser | None] = {}
    for index, article in enumerate(pending_articles(conn, limit)):
        if index and delay:
            time.sleep(delay)
        status, text = fetch_article_text(article["url"], robots_cache)
        if status == "ok":
            conn.execute(
                "UPDATE articles SET text = ?, text_status = 'ok' WHERE id = ?",
                (text, article["id"]),
            )
        else:  # keep the RSS text we already have
            conn.execute(
                "UPDATE articles SET text_status = ? WHERE id = ?",
                (status, article["id"]),
            )
        conn.commit()
        counts[status] += 1
    conn.close()
    return counts


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = fetch_texts()
    print(
        f"Article text: {result['ok']} fetched, "
        f"{result['blocked']} blocked, {result['failed']} failed"
    )
