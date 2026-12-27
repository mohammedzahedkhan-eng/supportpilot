# SupportPilot

[![CI](https://github.com/mohammedzahedkhan-eng/supportpilot/actions/workflows/ci.yml/badge.svg)](https://github.com/mohammedzahedkhan-eng/supportpilot/actions/workflows/ci.yml)

**A support-ticket triage dashboard for a small e-commerce team.** It turns a
messy helpdesk CSV export into a clean database. It labels every ticket by
category, sentiment and urgency, and shows the team what to handle first.

Built as a forward-deployed-engineering exercise for a fictional client,
**Brew & Bean**, an online coffee subscription business with four support
agents and about 2,000 tickets a month. The data is synthetic: no real
customer data is in this repo.

> **What it found:** of 8,795 tickets, **368 open tickets are overdue (48h+)**,
> **263 open tickets have no agent assigned**, and **113 urgent tickets are
> still open**. Ticket volume roughly **doubled from September to November**.

---

## The problem

From the discovery interview with the Head of Operations
([full requirements](docs/REQUIREMENTS.md)):

- Urgent tickets (double charges, allergic reactions, cancellations) get buried.
- Nobody can see which complaints are most common.
- The weekly CEO report takes about 3 hours of manual Excel work.

**Success means** no ticket waits more than 48 hours, and the top complaint
categories come with real numbers.

## How it works

```mermaid
flowchart LR
    A[Helpdesk CSV export<br/>messy, duplicated] --> B[Clean<br/>pandas]
    B --> C[(SQLite)]
    C --> D[Label<br/>rules engine]
    D --> C
    C --> E[FastAPI<br/>API-key protected]
    E --> F[Streamlit dashboard]
```

| Stage | File | What it does |
|---|---|---|
| Generate | `scripts/generate_data.py` | Creates a realistic, messy export: 8,970 rows with duplicates, mixed date formats, email signatures and blank subjects |
| Clean | `src/supportpilot/cleaning.py` | Removes duplicates, parses 4 date formats, normalises status and emails, strips signatures, runs data checks |
| Load | `src/supportpilot/db.py` | Upserts into SQLite, so re-running is safe |
| Label | `src/supportpilot/rules.py`, `classify.py` | Category, sentiment and urgency for every ticket. Free keyword rules by default; optional Claude engine with personal data redacted first |
| Report | `src/supportpilot/queries.py` | SQL reports: overdue, categories (window function), workload, repeat customers |
| Serve | `src/supportpilot/api.py` | FastAPI: `/summary`, `/overdue`, `/urgent`, `/categories`, `/agents`, `/weekly-volume`, `/repeat-customers` |
| Show | `src/supportpilot/dashboard.py` | Streamlit: key numbers, the urgent queue, trends, workload and the overdue list |

## Run it

**With Docker (easiest).** Needs Docker Desktop.

```bash
cp .env.example .env        # then put a long random value in SUPPORTPILOT_API_KEY
docker compose up -d
```

Open the dashboard at http://localhost:8501 and the API docs at
http://localhost:8000/docs. Stop it with `docker compose down`.

The image builds the demo database itself (generate → clean → load → label),
so there's nothing else to set up.

**Without Docker.** Needs [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run python scripts/generate_data.py
uv run python -m supportpilot.cleaning
uv run python -m supportpilot.db
uv run python -m supportpilot.classify --limit 100000
uv run fastapi dev src/supportpilot/api.py            # terminal 1
uv run streamlit run src/supportpilot/dashboard.py    # terminal 2
```

**Tests**

```bash
uv run pytest -v      # 33 passed, 1 expected failure (a known rule gap, kept visible)
```

## Design decisions

| Decision | Why |
|---|---|
| **Rules engine first, LLM optional** | It costs $0 and is explainable: every label says which keyword matched. It's a baseline an LLM has to beat before it's worth paying for. |
| **Redact personal data before any LLM call** | Tickets contain names, emails and partial card numbers. The client's legal sign-off was an open question. |
| **SQLite, not a database server** | One file, no ops. Right-sized for about 2,000 tickets a month. Moving to Postgres later means changing the connection and a few SQLite-only date functions, all kept in `db.py` and `queries.py`. |
| **API between the data and the dashboard** | One secure door to the data. Other tools (a CEO email, a Slack bot) can reuse it. |
| **API key in an env var; fail closed** | No key configured means 503, a wrong key means 401. The key is never in Git or the image; keys are compared in constant time. |
| **Tests use a temporary database and a fake key** | They run anywhere, CI included, with no secrets and no real data. |
| **Docker with a non-root user and a healthcheck** | Runs the same everywhere. The dashboard waits until the API is healthy. |

## Engineering practices

- **CI** ([`ci.yml`](.github/workflows/ci.yml)): every push runs the tests and
  builds the Docker image, then smoke-tests it (health 200, no key 401, key 200).
- **Reproducible environment**: dependencies are pinned in `uv.lock`, and CI
  fails if the lock file is out of date.
- **Infrastructure as code**: [`render.yaml`](render.yaml) describes the cloud
  deployment (free plan).
- **Secrets**: `.env` is git-ignored and Docker-ignored; `.env.example`
  documents what's needed.

## Project layout

```
src/supportpilot/   app code: cleaning, db, rules, classify, queries, api, dashboard
scripts/            data generator, container start scripts
tests/              pytest: API, cleaning, rules (conftest builds a temp DB)
docs/               client requirements, demo script
Dockerfile, compose.yaml, render.yaml, .github/workflows/ci.yml
```

## What's next

- **Weekly CEO summary**: a one-page report emailed every Monday (in scope,
  not built yet).
- **Fix the known rule gap**: "skip next month's delivery" is labelled wrongly.
  The test is marked `xfail` so it stays visible.
- **Compare against an LLM**: label a sample with Claude, measure agreement
  with the rules, and switch only if it's clearly better.
- **Smaller image**: use a multi-stage build (currently 2.55 GB).
- **Dashboard login** before real client data goes in.

## Tech

Python 3.12 · uv · pandas · SQLite · Pydantic · FastAPI · Streamlit · httpx ·
pytest · Docker · GitHub Actions · Render
