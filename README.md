# Weekly IT & AI Digest

A weekly, easy-to-digest summary of AI and IT news, aimed at students and people working in IT.
Each item is a short card: headline, a two-sentence summary, a "why it matters" line and a source link.

**Status:** v0.1 in progress. First version is a newsletter run by a scheduled script.

## How it works

1. **Collect** articles from the sources in `config/sources.yaml`
2. **Process**: remove duplicates, rank, and summarize with the fixed prompt in `prompts/`
3. **Build** the issue from `templates/`
4. **Deliver** by email on a weekly schedule

## Project layout

See `docs/architecture.md`.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # then fill in your keys
python -m src.db.init_db
python -m src.main
```

To browse the collected articles and their text, run `python -m src.viewer` and open
http://127.0.0.1:8000.

## Roadmap

- [ ] Collect articles from 3 sources
- [ ] Summarize into cards with the fixed prompt
- [ ] Send one issue by email
- [ ] Weekly schedule (GitHub Actions)
- [ ] Sign-up form and subscriber list
- [ ] Later: interest selection, web page, swipeable cards, app
