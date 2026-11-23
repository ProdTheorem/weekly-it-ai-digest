"""A small local web page for browsing collected articles and their extracted text.

Read-only, standard library only, and bound to 127.0.0.1 so it's never reachable from
other machines. Run with: python -m src.viewer
"""
from __future__ import annotations

import sqlite3
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

from src.db.connection import connect

HOST = "127.0.0.1"
STATUSES = ("ok", "blocked", "failed", "pending")
STATUS_LABELS = {
    "ok": "Text fetched",
    "blocked": "Blocked",
    "failed": "Failed",
    "pending": "Not fetched yet",
}

CSS = """
:root { --bg:#f7f7f5; --card:#fff; --text:#1d1d1f; --muted:#6b6b70; --line:#e3e3e0;
  --accent:#2f5bd3; --ok:#1f7a3f; --blocked:#b3261e; --failed:#a15c00; --pending:#6b6b70; }
@media (prefers-color-scheme: dark) { :root { --bg:#161618; --card:#202024; --text:#ececef;
  --muted:#9c9ca3; --line:#33333a; --accent:#8aa8ff; --ok:#5fcf86; --blocked:#ff8a80;
  --failed:#f0b45a; --pending:#9c9ca3; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text);
  font:16px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
main { max-width:860px; margin:0 auto; padding:24px 16px 64px; }
a { color:var(--accent); text-decoration:none; } a:hover { text-decoration:underline; }
h1 { font-size:1.6rem; margin:0 0 4px; line-height:1.25; }
.muted { color:var(--muted); font-size:.9rem; }
.stats { display:flex; gap:8px; flex-wrap:wrap; margin:16px 0; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:8px 12px; }
.stat b { display:block; font-size:1.3rem; }
.filters { display:flex; gap:6px; flex-wrap:wrap; margin:8px 0; }
.chip { border:1px solid var(--line); border-radius:999px; padding:3px 10px; font-size:.85rem;
  background:var(--card); color:var(--text); }
.chip.on { background:var(--accent); border-color:var(--accent); color:var(--bg); }
.list { list-style:none; padding:0; margin:16px 0 0; }
.item { background:var(--card); border:1px solid var(--line); border-radius:10px;
  padding:12px 14px; margin-bottom:8px; }
.item a.title { font-weight:600; color:var(--text); }
.preview { color:var(--muted); font-size:.9rem; margin:4px 0 0; }
.badge { font-size:.75rem; font-weight:600; text-transform:uppercase; letter-spacing:.03em; }
.badge.ok { color:var(--ok); } .badge.blocked { color:var(--blocked); }
.badge.failed { color:var(--failed); } .badge.pending { color:var(--pending); }
article.text { background:var(--card); border:1px solid var(--line); border-radius:10px;
  padding:8px 20px; margin-top:16px; overflow-wrap:anywhere; }
.note { border-left:3px solid var(--failed); padding:4px 12px; margin:16px 0; }
"""


def page(title: str, body: str) -> str:
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{escape(title)}</title><style>{CSS}</style></head>"
        f"<body><main>{body}</main></body></html>"
    )


def badge(status: str | None) -> str:
    status = status or "pending"
    return f"<span class='badge {status}'>{escape(STATUS_LABELS[status])}</span>"


def _status_sql(status: str) -> tuple[str, tuple]:
    if status == "pending":
        return "a.text_status IS NULL", ()
    return "a.text_status = ?", (status,)


def render_index(conn: sqlite3.Connection, status: str | None = None, source: int | None = None) -> str:
    counts = {s: 0 for s in STATUSES}
    for row in conn.execute(
        "SELECT COALESCE(text_status, 'pending') AS s, COUNT(*) AS n FROM articles GROUP BY 1"
    ):
        counts[row["s"]] = row["n"]
    total = sum(counts.values())
    sources = conn.execute(
        "SELECT s.id, s.name, COUNT(a.id) AS n FROM sources s "
        "LEFT JOIN articles a ON a.source_id = s.id GROUP BY s.id ORDER BY s.name"
    ).fetchall()

    where, params = [], []
    if status in STATUSES:
        clause, extra = _status_sql(status)
        where.append(clause)
        params.extend(extra)
    if source is not None:
        where.append("a.source_id = ?")
        params.append(source)
    sql = (
        "SELECT a.id, a.title, a.text, a.text_status, a.published_at, s.name AS source "
        "FROM articles a JOIN sources s ON s.id = a.source_id"
        + (" WHERE " + " AND ".join(where) if where else "")
        + " ORDER BY COALESCE(a.published_at, a.collected_at) DESC, a.id DESC"
    )
    articles = conn.execute(sql, params).fetchall()

    def link(new_status=status, new_source=source) -> str:
        query = {k: v for k, v in (("status", new_status), ("source", new_source)) if v is not None}
        return "/" + ("?" + urlencode(query) if query else "")

    def chip(label: str, href: str, on: bool) -> str:
        return f"<a class='chip{' on' if on else ''}' href='{escape(href)}'>{escape(label)}</a>"

    stats = "".join(
        f"<div class='stat'><b>{counts[s]}</b><span class='muted'>{STATUS_LABELS[s]}</span></div>"
        for s in STATUSES
        if counts[s] or s != "pending"
    )
    status_chips = chip("All statuses", link(new_status=None), status is None) + "".join(
        chip(STATUS_LABELS[s], link(new_status=s), status == s) for s in STATUSES
    )
    source_chips = chip("All sources", link(new_source=None), source is None) + "".join(
        chip(f"{r['name']} ({r['n']})", link(new_source=r["id"]), source == r["id"]) for r in sources
    )

    items = []
    for a in articles:
        text = a["text"] or ""
        preview = text[:220] + ("…" if len(text) > 220 else "")
        date = (a["published_at"] or "")[:10]
        items.append(
            "<li class='item'>"
            f"<a class='title' href='/article/{a['id']}'>{escape(a['title'])}</a>"
            f"<div class='muted'>{badge(a['text_status'])} · {escape(a['source'])}"
            f"{' · ' + escape(date) if date else ''} · {len(text):,} chars</div>"
            f"<p class='preview'>{escape(preview)}</p></li>"
        )

    body = (
        "<h1>Article text</h1>"
        f"<p class='muted'>{total} articles collected. What the summarizer will get to work with.</p>"
        f"<div class='stats'>{stats}</div>"
        f"<div class='filters'>{status_chips}</div>"
        f"<div class='filters'>{source_chips}</div>"
        f"<p class='muted'>Showing {len(articles)}</p>"
        f"<ul class='list'>{''.join(items) or '<li class=muted>No articles match.</li>'}</ul>"
    )
    return page("Article text", body)


def render_article(conn: sqlite3.Connection, article_id: int) -> str | None:
    a = conn.execute(
        "SELECT a.*, s.name AS source FROM articles a JOIN sources s ON s.id = a.source_id "
        "WHERE a.id = ?",
        (article_id,),
    ).fetchone()
    if a is None:
        return None
    text = a["text"] or ""
    paragraphs = "".join(f"<p>{escape(p)}</p>" for p in text.split("\n") if p.strip())
    note = ""
    if a["text_status"] != "ok":
        note = (
            "<p class='note muted'>The page wasn't fetched, so this is only the text "
            "from the RSS feed.</p>"
        )
    date = (a["published_at"] or "")[:10]
    url = a["url"] if a["url"].startswith(("http://", "https://")) else "#"
    body = (
        "<p><a href='/'>← All articles</a></p>"
        f"<h1>{escape(a['title'])}</h1>"
        f"<div class='muted'>{badge(a['text_status'])} · {escape(a['source'])}"
        f"{' · ' + escape(date) if date else ''} · {len(text):,} chars · "
        f"<a href='{escape(url)}' target='_blank' rel='noopener noreferrer'>Original ↗</a></div>"
        f"{note}<article class='text'>{paragraphs or '<p class=muted>No text.</p>'}</article>"
    )
    return page(a["title"], body)


class Handler(BaseHTTPRequestHandler):
    db_path: str | None = None  # set by serve()

    def do_GET(self) -> None:
        parts = urlsplit(self.path)
        query = parse_qs(parts.query)
        conn = connect(self.db_path)
        try:
            if parts.path == "/":
                status = query.get("status", [None])[0]
                source = query.get("source", [None])[0]
                html = render_index(
                    conn,
                    status if status in STATUSES else None,
                    int(source) if source and source.isdigit() else None,
                )
            elif parts.path.startswith("/article/") and parts.path[9:].isdigit():
                html = render_article(conn, int(parts.path[9:]))
            else:
                html = None
        finally:
            conn.close()
        if html is None:
            self._send(HTTPStatus.NOT_FOUND, page("Not found", "<h1>Not found</h1><p><a href='/'>← All articles</a></p>"))
        else:
            self._send(HTTPStatus.OK, html)

    def _send(self, status: HTTPStatus, html: str) -> None:
        data = html.encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args) -> None:  # keep the terminal quiet
        pass


def make_server(port: int = 8000, db_path: str | None = None) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (Handler,), {"db_path": db_path})
    return ThreadingHTTPServer((HOST, port), handler)
