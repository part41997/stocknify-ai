# Database initialization

Stocknify AI uses PostgreSQL 16+, SQLAlchemy 2.0, and Alembic. The schema migration creates every table on an empty database. Seed data is a separate, idempotent step for local testing.

## Tables

| Table | Primary key | Notes |
| --- | --- | --- |
| `stocks` | UUID | Unique `(exchange, symbol)` and ISIN; `instrument_type` and `provider_symbol` |
| `stock_prices` | BIGSERIAL | Unique candle `(stock_id, interval, timestamp)`; provider, source/retrieval timestamps, quality |
| `intraday_prices` | BIGSERIAL | Unique candle `(stock_id, interval, timestamp)`; provider, source/retrieval timestamps, quality |
| `financial_results` | UUID | Versioned standalone and consolidated statements; source URL, publication date, balance-sheet and ratio fields |
| `company_fundamentals` | UUID | Snapshot by date and statement type |
| `shareholding_patterns` | UUID | Quarterly ownership mix; source URL and publication date |
| `news_articles` | UUID | Unique news URL |
| `social_posts` | UUID | Unique `(platform, external_id)` |
| `sentiment_analysis` | UUID | Decimal score and confidence |
| `technical_indicators` | UUID | Unique indicator snapshot |
| `research_reports` | UUID | JSONB research content |
| `research_jobs` | UUID | Orchestrator job status, steps, coverage, and warnings |
| `predictions` | UUID | Decimal probabilities |
| `prediction_features` | UUID | JSONB feature snapshot |
| `prediction_outcomes` | UUID | Realized result for one prediction |
| `model_versions` | UUID | Model artifact metadata |
| `model_metrics` | UUID | Evaluation metrics |
| `watchlists` | UUID | Named lists |
| `watchlist_items` | UUID | Membership of a stock in a watchlist |
| `data_source_logs` | UUID | Ingestion audit log |
| `scheduled_jobs` | UUID | Scheduler registry |

Timestamps are `timestamptz`. Application sessions set `TIME ZONE 'UTC'`.

## 1. Create an empty database

With Docker:

```bash
cp .env.example .env
docker compose up postgres -d
```

Without Docker, create the role and database yourself:

```sql
CREATE USER stocknify WITH PASSWORD 'stocknify_dev_password';
CREATE DATABASE stocknify OWNER stocknify;
```

Point `backend/.env` at that instance:

```text
DATABASE_URL=postgresql+asyncpg://stocknify:stocknify_dev_password@localhost:5432/stocknify
DATABASE_URL_SYNC=postgresql+psycopg://stocknify:stocknify_dev_password@localhost:5432/stocknify
```

## 2. Apply migrations

From `backend/` with the virtualenv active:

```bash
cd backend
source .venv/bin/activate
alembic upgrade head
```

`alembic upgrade head` is safe on an empty database. It creates the tables, indexes, unique constraints, and the Alembic version table. Revision `7c4e1a9b2d10` adds provider, retrieval, and quality fields used by market-data collection. Revision `9f2a6c1d4e80` adds fundamental-research fields, source URLs, and publication dates.

## 3. Load test seed data

```bash
python -m app.db.seed
```

The seed inserts three NSE symbols (`RELIANCE`, `TCS`, `INFY`) plus sample candles, versioned financials, news, sentiment, predictions, and a watchlist. Running it again does nothing if the seed stock already exists.

## 4. One-step local initialization

```bash
python -m app.db.init_db
```

That command runs `alembic upgrade head` and then the seed loader.

From the repository root:

```bash
make migrate
make seed
```

## Useful checks

```bash
alembic current
alembic history
```

Downgrade the schema with:

```bash
alembic downgrade base
```
