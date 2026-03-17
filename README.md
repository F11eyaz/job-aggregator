# job aggregator

a python + fastapi backend service that pulls job postings from greenhouse and lever, filters them against a developer profile, and writes the matching ones into a notion page as a table. runs on a schedule, but you can also trigger it manually via api.

## stack

| tool | what for |
|---|---|
| fastapi | web framework, REST api |
| httpx | async http client for provider requests |
| apscheduler | scheduled sync runs |
| sqlalchemy + aiosqlite | local db for deduplication and sync logs |
| notion-client | writing jobs to a notion page |
| pydantic-settings | config from `.env` |
| docker | containerization |

## how to run

```bash
# install dependencies
pip install -r requirements.txt

# run
python -m uvicorn app.main:app --reload --port 8000
```

or with docker:

```bash
docker compose up --build
```

## config

create a `.env` file in the project root:

```env
NOTION_TOKEN=
NOTION_PAGE_ID=
SYNC_INTERVAL=30
SCORE_THRESHOLD=50
DATABASE_URL=sqlite+aiosqlite:///./jobs.db
GREENHOUSE_ENABLED=true
LEVER_ENABLED=true
```

`NOTION_PAGE_ID` is the page id from the notion url (not a database). the table gets created automatically on the first sync run.

## api

| method | path | description |
|---|---|---|
| GET | `/health` | check that the service is alive |
| GET | `/health/notion` | validate token and page access |
| POST | `/jobs/sync` | trigger sync manually |
| GET | `/jobs/sync/status` | status of the last sync |
| GET | `/jobs/preview` | preview filtered jobs without writing |
| GET | `/config/filters` | current filter config |
| POST | `/config/filters` | update filter config |

## how filtering works

jobs go through two levels:

1. **rule-based** — hard filters on title, location, remote flag, keywords, seniority, and stack
2. **scoring** — a 0–100 score based on stack match, seniority fit, remote availability, and general relevance

jobs below `SCORE_THRESHOLD` don't get written to notion.

good signals: `react, typescript, frontend, full-stack, backend, nestjs, fastapi, django, node.js, next.js`

bad signals: strictly senior/staff/lead, 3d/webgl, onsite-only, irrelevant stack (php, android, devops-only)

## project structure

```
app/
  main.py              — entrypoint, scheduler setup
  core/
    config.py          — settings from .env
    logging.py         — logging config
  providers/
    base.py            — abstract provider interface
    greenhouse.py      — greenhouse job board api
    lever.py           — lever postings api
  services/
    fetch_jobs.py      — provider orchestration
    filter_jobs.py     — filtering and scoring
    notion_writer.py   — writing to notion
    deduplication.py   — duplicate checking
  models/              — sqlalchemy models
  schemas/             — pydantic schemas
  api/routes/          — fastapi route handlers
```

## deduplication

before writing to notion, the service checks the local database first. primary key is `source + source_job_id`. if there's no job id, it falls back to `company + title + url`. notion is not the source of truth.
