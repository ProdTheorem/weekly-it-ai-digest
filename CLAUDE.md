# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this app is

**Weekly IT & AI Digest**: a weekly, easy-to-digest summary of IT and AI news for students
and people working in IT. Each item is a short card: headline, a two-sentence summary, a
"why it matters" line and a source link.

- **Now (v1):** a weekly email newsletter produced by a scheduled script.
  See `docs/decisions/0001-start-as-newsletter.md`.
- **Later:** interest selection, a web page, swipeable cards, and eventually an app.
  Don't build any of that until the newsletter works end to end.

Pipeline: **collect → process → build → deliver**, with every step stored in SQLite.
`src/main.py` runs the whole pipeline.

## Stack

- **Python 3.12** (CI uses 3.12; see `.github/workflows/weekly.yml`)
- **SQLite** via the standard `sqlite3` module; schema in `src/db/schema.sql`
- `feedparser` + `requests` for RSS, `pyyaml` for config, `python-dotenv` for secrets
- `anthropic` for summarizing and ranking
- `pytest` for tests
- GitHub Actions for the weekly schedule (manual trigger only until the pipeline works)

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in keys locally; never commit .env
python -m src.db.init_db      # create the database
python -m src.collect         # run only the collect step
python -m src.main            # run the full pipeline
pytest                        # run the tests
```

## Folder layout

```text
config/          sources.yaml (feeds) and topics.yaml
prompts/         versioned AI prompts (*.v1.md, *.v2.md, ...)
src/main.py      runs the pipeline
src/collect/     fetch articles (rss.py)
src/process/     dedupe, rank, summarize
src/build/       render the issue
src/deliver/     send it by email
src/db/          schema.sql, connection.py, init_db.py
templates/       email and card layouts
tests/           pytest tests (no network, no real database)
docs/            architecture.md and decisions/ (ADRs)
data/            local SQLite database (gitignored)
.github/         weekly workflow
```

Database tables: `sources`, `articles`, `cards`, `issues`, `issue_cards`, `subscribers`,
`interests`.

## Build order (from the README roadmap)

1. Collect articles from 3 sources (done: RSS collector merged in `feat/collect-rss`)
2. Summarize into cards with the fixed prompt
3. Send one issue by email
4. Weekly schedule (GitHub Actions)
5. Sign-up form and subscriber list
6. Later: interest selection, web page, swipeable cards, app

Work on the next unfinished step only. Tick it off in the README roadmap and add a line to
`CHANGELOG.md` in the same pull request that finishes it.

## Rules

- **One feature at a time.** Finish, test and merge the current feature before starting the
  next. Don't add code for later roadmap steps "while you're there".
- **One branch and one pull request per feature.** Branch from an up-to-date `main` and
  name it after the commit type, e.g. `feat/summarize-cards`, `fix/rss-timeout`.
  Never commit directly to `main`.
- **Conventional Commits** for every commit message: `feat:`, `fix:`, `docs:`, `test:`,
  `refactor:`, `chore:`, `ci:` (e.g. `feat: summarize articles into cards`).
- **Never commit `.env` or API keys.** Secrets live in `.env` locally (gitignored) and in
  GitHub Actions secrets in CI. Add new settings to `.env.example` with an empty value.
  Don't hard-code keys, and don't print them in logs. Check `git diff --staged` before
  every commit.
- **Summarize news from the article text only.** Cards are built from the `text` stored
  for the article, never from the model's own knowledge or guesses. If the text doesn't
  support a statement, leave it out. Always keep the source link on the card.

## Conventions

- **Prompts are versioned.** Change a prompt by adding a new version file (`v2`), never by
  editing an existing one. Save the prompt version on every card (`cards.prompt_version`).
- **Tests don't touch the network or the real database.** Monkeypatch fetchers and API
  clients, and use `connect(":memory:")` or `tmp_path` for databases.
- **One broken source must not stop the run.** Log a warning and carry on.
- Read config and secrets through `config/*.yaml` and environment variables
  (`DATABASE_PATH`, `ANTHROPIC_API_KEY`, `EMAIL_API_KEY`, `EMAIL_FROM`).
- Record significant design choices as a new ADR in `docs/decisions/`.
