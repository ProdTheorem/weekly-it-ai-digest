import sqlite3

import pytest
import requests

from src.collect import article_text
from src.collect.article_text import Blocked, FetchFailed
from src.db.connection import connect

PARAGRAPH = (
    "Researchers released a new open-source model that runs on a laptop and matches "
    "larger systems on common coding benchmarks, according to the team behind it. "
)
ARTICLE_HTML = f"""<html><head><title>New model</title></head><body>
<nav><a href="/">Home</a> <a href="/news">News</a> <a href="/login">Log in</a></nav>
<article>
  <h1>New model runs on a laptop</h1>
  <p>{PARAGRAPH * 2}</p>
  <p>{PARAGRAPH * 2}</p>
  <p>{PARAGRAPH * 2}</p>
</article>
<footer>Copyright Example Media. Subscribe to our newsletter.</footer>
</body></html>"""


class FakeResponse:
    def __init__(self, status=200, body=b"", content_type="text/html", url=None):
        self.status_code = status
        self.headers = {"Content-Type": content_type} if content_type else {}
        self._body = body.encode() if isinstance(body, str) else body
        self.text = self._body.decode(errors="replace")
        self.url = url

    def iter_content(self, size):
        for start in range(0, len(self._body), size):
            yield self._body[start : start + size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_get(pages):
    """Build a requests.get stand-in from {url: FakeResponse or Exception}."""

    def get(url, **kwargs):
        result = pages.get(url, FakeResponse(404))
        if isinstance(result, Exception):
            raise result
        if result.url is None:
            result.url = url
        return result

    return get


# --- extract_text -----------------------------------------------------------


def test_extract_text_keeps_the_article_and_drops_page_chrome():
    text = article_text.extract_text(ARTICLE_HTML, "https://news.test/a")
    assert "runs on a laptop and matches larger systems" in text
    assert "Log in" not in text
    assert "Subscribe to our newsletter" not in text


def test_extract_text_rejects_pages_with_too_little_text():
    assert article_text.extract_text("<html><body><p>Sign in to read.</p></body></html>") is None


# --- download ---------------------------------------------------------------


@pytest.mark.parametrize("status", [401, 403, 429, 451])
def test_download_raises_blocked_for_refusals(monkeypatch, status):
    monkeypatch.setattr(article_text.requests, "get", fake_get({"https://x.test/a": FakeResponse(status)}))
    with pytest.raises(Blocked):
        article_text.download("https://x.test/a")


@pytest.mark.parametrize(
    "result",
    [
        FakeResponse(500),
        FakeResponse(200, b"%PDF-1.7", content_type="application/pdf"),
        requests.Timeout("timed out"),
        requests.ConnectionError("no route"),
    ],
)
def test_download_raises_fetch_failed_for_errors(monkeypatch, result):
    monkeypatch.setattr(article_text.requests, "get", fake_get({"https://x.test/a": result}))
    with pytest.raises(FetchFailed):
        article_text.download("https://x.test/a")


def test_download_rejects_huge_pages(monkeypatch):
    monkeypatch.setattr(article_text, "MAX_PAGE_BYTES", 10)
    monkeypatch.setattr(article_text.requests, "get", fake_get({"https://x.test/a": FakeResponse(200, b"x" * 100)}))
    with pytest.raises(FetchFailed):
        article_text.download("https://x.test/a")


def test_download_returns_the_url_after_redirects(monkeypatch):
    page = FakeResponse(200, ARTICLE_HTML, url="https://x.test/final")
    monkeypatch.setattr(article_text.requests, "get", fake_get({"https://x.test/a": page}))
    body, final_url = article_text.download("https://x.test/a")
    assert final_url == "https://x.test/final"
    assert b"New model" in body


# --- robots.txt -------------------------------------------------------------


def test_robots_rules_are_respected_and_fetched_once_per_site(monkeypatch):
    calls = []
    robots = FakeResponse(200, "User-agent: *\nDisallow: /private/\n", content_type="text/plain")

    def get(url, **kwargs):
        calls.append(url)
        return robots

    monkeypatch.setattr(article_text.requests, "get", get)
    cache = {}
    assert article_text.robots_allows("https://x.test/news/1", cache)
    assert not article_text.robots_allows("https://x.test/private/2", cache)
    assert calls == ["https://x.test/robots.txt"]


@pytest.mark.parametrize(
    "result, allowed",
    [
        (FakeResponse(404), True),
        (requests.ConnectionError("down"), True),
        (FakeResponse(403), False),
    ],
)
def test_missing_or_forbidden_robots_txt(monkeypatch, result, allowed):
    monkeypatch.setattr(article_text.requests, "get", fake_get({"https://x.test/robots.txt": result}))
    assert article_text.robots_allows("https://x.test/a", {}) is allowed


# --- fetch_texts (end to end with a temp database) --------------------------


def seed(db_path, urls):
    conn = connect(db_path)
    conn.execute("INSERT INTO sources (name, url, type) VALUES ('Feed', 'https://feed.test/rss', 'rss')")
    for url in urls:
        conn.execute(
            "INSERT INTO articles (source_id, title, url, text) VALUES (1, 'T', ?, 'RSS teaser')",
            (url,),
        )
    conn.commit()
    conn.close()


def test_fetch_texts_stores_text_and_skips_failures(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    seed(db, [
        "https://good.test/a",
        "https://paywall.test/a",
        "https://down.test/a",
        "https://nobots.test/a",
        "https://empty.test/a",
    ])
    monkeypatch.setattr(article_text.requests, "get", fake_get({
        "https://good.test/a": FakeResponse(200, ARTICLE_HTML),
        "https://paywall.test/a": FakeResponse(403),
        "https://down.test/a": requests.ConnectionError("no route"),
        "https://nobots.test/robots.txt": FakeResponse(200, "User-agent: *\nDisallow: /\n"),
        "https://empty.test/a": FakeResponse(200, "<html><body>Loading...</body></html>"),
    }))

    counts = article_text.fetch_texts(db_path=db, delay=0)
    assert counts == {"ok": 1, "blocked": 2, "failed": 2}

    conn = connect(db)
    rows = {row["url"]: row for row in conn.execute("SELECT url, text, text_status FROM articles")}
    assert rows["https://good.test/a"]["text_status"] == "ok"
    assert "runs on a laptop" in rows["https://good.test/a"]["text"]
    assert rows["https://paywall.test/a"]["text_status"] == "blocked"
    assert rows["https://nobots.test/a"]["text_status"] == "blocked"
    assert rows["https://down.test/a"]["text_status"] == "failed"
    assert rows["https://empty.test/a"]["text_status"] == "failed"
    # Skipped articles keep the text they came with from the feed.
    for url in ("https://paywall.test/a", "https://down.test/a", "https://nobots.test/a"):
        assert rows[url]["text"] == "RSS teaser"


def test_fetch_texts_does_not_retry_articles_already_tried(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    seed(db, ["https://good.test/a", "https://paywall.test/a"])
    monkeypatch.setattr(article_text.requests, "get", fake_get({
        "https://good.test/a": FakeResponse(200, ARTICLE_HTML),
        "https://paywall.test/a": FakeResponse(403),
    }))
    article_text.fetch_texts(db_path=db, delay=0)

    def no_network(*args, **kwargs):
        raise AssertionError("should not fetch again")

    monkeypatch.setattr(article_text.requests, "get", no_network)
    assert article_text.fetch_texts(db_path=db, delay=0) == {"ok": 0, "blocked": 0, "failed": 0}


def test_fetch_texts_respects_limit(tmp_path, monkeypatch):
    db = str(tmp_path / "t.db")
    seed(db, ["https://good.test/a", "https://good.test/b", "https://good.test/c"])
    monkeypatch.setattr(article_text.requests, "get", fake_get({
        "https://good.test/a": FakeResponse(200, ARTICLE_HTML),
        "https://good.test/b": FakeResponse(200, ARTICLE_HTML),
    }))
    assert article_text.fetch_texts(db_path=db, limit=2, delay=0)["ok"] == 2


# --- schema migration -------------------------------------------------------


def test_connect_adds_text_status_to_an_older_database(tmp_path):
    db = tmp_path / "old.db"
    old = sqlite3.connect(db)
    old.execute(
        "CREATE TABLE articles (id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL, "
        "title TEXT NOT NULL, url TEXT NOT NULL UNIQUE, published_at TEXT, text TEXT, "
        "collected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
    )
    old.commit()
    old.close()

    conn = connect(db)
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(articles)")}
    assert "text_status" in columns
