import threading
import urllib.error
import urllib.request

import pytest

from src.db.connection import connect
from src.viewer.app import make_server, render_article, render_index


def seed(conn):
    conn.execute("INSERT INTO sources (id, name, url, type) VALUES (1, 'Feed A', 'https://a.test/rss', 'rss')")
    conn.execute("INSERT INTO sources (id, name, url, type) VALUES (2, 'Feed B', 'https://b.test/rss', 'rss')")
    rows = [
        (1, 1, "Full story", "https://a.test/1", "First paragraph.\nSecond paragraph.", "ok"),
        (2, 1, "Paywalled", "https://a.test/2", "RSS teaser", "blocked"),
        (3, 2, "<script>alert(1)</script>", "https://b.test/3", "Tom & Jerry <b>", "failed"),
        (4, 2, "New one", "https://b.test/4", "Not fetched", None),
    ]
    conn.executemany(
        "INSERT INTO articles (id, source_id, title, url, text, text_status) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )
    conn.commit()


@pytest.fixture
def conn():
    c = connect(":memory:")
    seed(c)
    yield c
    c.close()


def test_index_lists_every_article_with_counts(conn):
    html = render_index(conn)
    for title in ("Full story", "Paywalled", "New one"):
        assert title in html
    assert "4 articles collected" in html
    assert "Showing 4" in html


def test_index_filters_by_status_and_source(conn):
    html = render_index(conn, status="ok")
    assert "Full story" in html and "Paywalled" not in html

    html = render_index(conn, status="pending")
    assert "New one" in html and "Full story" not in html

    html = render_index(conn, source=2)
    assert "New one" in html and "Full story" not in html


def test_titles_and_text_are_escaped(conn):
    assert "<script>alert(1)</script>" not in render_index(conn)
    html = render_article(conn, 3)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "Tom &amp; Jerry &lt;b&gt;" in html


def test_article_page_shows_paragraphs_and_original_link(conn):
    html = render_article(conn, 1)
    assert "<p>First paragraph.</p><p>Second paragraph.</p>" in html
    assert "href='https://a.test/1'" in html
    assert "only the text from the RSS feed" not in html


def test_article_page_warns_when_text_is_only_from_the_feed(conn):
    assert "only the text from the RSS feed" in render_article(conn, 2)


def test_missing_article_returns_none(conn):
    assert render_article(conn, 999) is None


def test_server_serves_pages_on_localhost(tmp_path):
    db = str(tmp_path / "t.db")
    c = connect(db)
    seed(c)
    c.close()

    server = make_server(port=0, db_path=db)
    assert server.server_address[0] == "127.0.0.1"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with urllib.request.urlopen(base + "/?status=ok") as response:
            assert response.status == 200
            assert "Full story" in response.read().decode()
        with urllib.request.urlopen(base + "/article/1") as response:
            assert "Second paragraph." in response.read().decode()
        for path in ("/article/999", "/article/abc", "/nope"):
            with pytest.raises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(base + path)
            assert error.value.code == 404
    finally:
        server.shutdown()
        server.server_close()
