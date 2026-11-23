from src.collect import rss
from src.db.connection import connect

SAMPLE_FEED = """<?xml version="1.0"?>
<rss version="2.0"><channel><title>Test</title>
<item>
  <title>First &amp; best</title>
  <link>https://example.com/1</link>
  <pubDate>Mon, 17 Nov 2025 10:00:00 GMT</pubDate>
  <description>&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;.&lt;/p&gt;</description>
</item>
<item>
  <title>Second</title>
  <link>https://example.com/2</link>
  <description>Plain text</description>
</item>
<item><title></title><link>https://example.com/3</link></item>
</channel></rss>"""

SOURCE = {"name": "Test", "url": "https://example.com/feed", "type": "rss", "topic": "ai"}


def test_parse_feed_cleans_html_and_skips_incomplete_items():
    items = rss.parse_feed(SAMPLE_FEED)
    assert [i["title"] for i in items] == ["First & best", "Second"]
    assert items[0]["text"] == "Hello world ."
    assert items[0]["published_at"].startswith("2025-11-17T10:00:00")
    assert items[1]["published_at"] is None


def test_store_articles_skips_duplicates():
    conn = connect(":memory:")
    ids = rss.sync_sources(conn, [SOURCE])
    items = rss.parse_feed(SAMPLE_FEED)
    assert rss.store_articles(conn, ids[SOURCE["url"]], items) == 2
    assert rss.store_articles(conn, ids[SOURCE["url"]], items) == 0


def test_collect_survives_a_broken_feed(tmp_path, monkeypatch):
    sources_file = tmp_path / "sources.yaml"
    sources_file.write_text(
        "sources:\n"
        "  - {name: Good, url: 'https://good.test/feed', topic: ai}\n"
        "  - {name: Bad, url: 'https://bad.test/feed', topic: ai}\n"
        "  - {name: Off, url: 'https://off.test/feed', active: false}\n"
    )

    def fake_fetch(url):
        if "bad" in url:
            raise RuntimeError("boom")
        return SAMPLE_FEED

    monkeypatch.setattr(rss, "fetch_feed", fake_fetch)
    results = rss.collect(db_path=str(tmp_path / "t.db"), sources_path=sources_file)
    assert results == {"Good": 2, "Bad": 0}
