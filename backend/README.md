# OutageNet backend

FastAPI, SQLAlchemy, Alembic, PostgreSQL, Redis and Celery. All commands run from the repository root.

## Start

    cp .env.example .env        # then set JWT_SECRET, for example with: openssl rand -hex 32
    docker compose up -d --build

- API documentation: http://localhost:8000/docs
- Emails sent in development: http://localhost:8025

The API container applies new migrations when it starts.

## First accounts and house categories

    docker compose exec api python -m app.cli create-account --role staff --name "Office" --email office@example.com
    docker compose exec api python -m app.cli add-category --name "10 Marla" --fee 5000

The office then adds its blocks and imports the register, a CSV file with the columns
`house_number, block, category, owner_name, owner_email`.

## Tests

The tests need their own database, created once:

    docker compose up -d db redis
    docker compose exec db createdb -U outagenet outagenet_test
    docker compose run --rm test

## New migration

    docker compose run --rm test alembic revision --autogenerate -m "describe the change"

## Folders

| Folder | Holds |
|---|---|
| `app/api` | Routers, the authentication dependency and the role guard |
| `app/schemas` | Request and response models |
| `app/services` | Business rules, one package for each module |
| `app/workers` | Celery tasks and the email gateway |
| `app/models`, `app/db` | ORM models, the database session and the migrations |
| `app/core` | Settings, security helpers and errors |

## Response time of the report endpoint

The target is under 200 ms at the 95th percentile. The script files 500 real reports as the given resident, so use
it on a development stack only:

    docker compose run --rm -e REPORT_EMAIL=... -e REPORT_PASSWORD=... test python scripts/measure_reports.py
