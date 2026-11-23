CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    type TEXT NOT NULL,
    topic TEXT,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES sources(id),
    title TEXT NOT NULL,
    url TEXT NOT NULL UNIQUE,
    published_at TEXT,
    text TEXT,
    -- NULL = page not fetched yet, then 'ok', 'blocked' or 'failed'
    text_status TEXT,
    collected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS cards (
    id INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id),
    headline TEXT NOT NULL,
    summary TEXT NOT NULL,
    why_it_matters TEXT,
    prompt_version TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    week TEXT NOT NULL UNIQUE,
    sent_at TEXT,
    status TEXT NOT NULL DEFAULT 'draft'
);

CREATE TABLE IF NOT EXISTS issue_cards (
    issue_id INTEGER NOT NULL REFERENCES issues(id),
    card_id INTEGER NOT NULL REFERENCES cards(id),
    position INTEGER NOT NULL,
    PRIMARY KEY (issue_id, card_id)
);

CREATE TABLE IF NOT EXISTS subscribers (
    id INTEGER PRIMARY KEY,
    email TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS interests (
    subscriber_id INTEGER NOT NULL REFERENCES subscribers(id),
    topic TEXT NOT NULL,
    PRIMARY KEY (subscriber_id, topic)
);
