# Architecture

Flow: collect -> process -> build -> deliver, with every step stored in SQLite.

```text
config/        sources and topics
prompts/       versioned AI prompts
src/collect    fetch articles
src/process    dedupe, rank, summarize
src/build      render the issue
src/deliver    send it
src/db         schema and queries
src/viewer     local read-only page for browsing articles (dev tool)
templates/     email and card layouts
data/          local database (gitignored)
```

Database tables: sources, articles, cards, issues, issue_cards, subscribers, interests.
See `src/db/schema.sql`.
