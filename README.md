# Stocknify AI

Personal-use AI stock research and prediction application for Indian NSE/BSE equities.

Stocknify AI collects delayed public market data, runs research agents, trains local prediction models, and presents a signed-in dashboard. It does not place trades. It does not require a paid API key.

Yahoo Finance is an unofficial data interface. Quotes and candles are not guaranteed to be real-time, complete, or error-free.

## Stack

| Layer | Technology |
| --- | --- |
| Frontend | Next.js, TypeScript, Tailwind CSS, shadcn/ui |
| Backend | Python FastAPI |
| Database | PostgreSQL |
| ORM / migrations | SQLAlchemy, Alembic |
| ML | scikit-learn, XGBoost |
| AI | Ollama (local LLM) |
| Charts | TradingView Lightweight Charts |
| Scheduler | APScheduler |
| Deployment | Docker Compose |

## Security

- Dashboard routes require a signed-in session.
- Passwords are stored with bcrypt hashes.
- Sessions use an HTTP-only JWT cookie. API clients may also send `Authorization: Bearer`.
- Request bodies are validated. Financial uploads accept CSV/XLSX only.
- Login and API traffic are rate limited. Redis is optional.
- CORS is limited to configured origins.
- Secrets stay in `.env`. Database, Redis, and Ollama ports are not published.
- Automatic trading is disabled.

Public endpoints: `GET /api/v1/health`, `POST /api/v1/auth/login`, and `GET /api/v1/auth/session`.

## Repository layout

```text
Stocknify-AI/
├── frontend/                 # Next.js app
├── backend/                  # FastAPI app
├── docs/
│   ├── INSTALL.md            # Installation guide
│   ├── BACKUP.md             # Backup and restore
│   └── PRODUCTION.md         # Production deployment
├── docker-compose.yml
├── .env.example
└── README.md
```

## Quick start

```bash
cp .env.example .env
# replace POSTGRES_PASSWORD, AUTH_PASSWORD, and JWT_SECRET
```

Local processes:

```bash
cd backend && python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```bash
cd frontend && npm install && npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and sign in.

Docker Compose:

```bash
docker compose up --build
```

Full steps: [docs/INSTALL.md](docs/INSTALL.md)  
Backup and restore: [docs/BACKUP.md](docs/BACKUP.md)  
Production: [docs/PRODUCTION.md](docs/PRODUCTION.md)

## Environment variables

Copy `.env.example` and keep real secrets out of git.

- `AUTH_USERNAME` / `AUTH_PASSWORD` / `JWT_SECRET` — personal login
- `DATABASE_URL` / `DATABASE_URL_SYNC` — PostgreSQL connection strings
- `BACKEND_CORS_ORIGINS` — allowed browser origins
- `NEXT_PUBLIC_API_BASE_URL` — frontend API base, usually `/api/v1`
- `OLLAMA_BASE_URL` / `OLLAMA_MODEL` — local LLM settings
- `REDIS_URL` — optional rate-limit backend
- `MARKET_DATA_PROVIDER` — currently `yahoo`; no paid key required
- `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` — optional Reddit OAuth
- `TRADING_ENABLED` — ignored; trading stays off

## Tests

```bash
cd backend && source .venv/bin/activate && pytest
cd frontend && npm test
```

The suite covers backend units, API integration, migrations, ML features and inference, mocked data providers, frontend helpers, and the research workflow.

## Data and model notes

The research orchestrator resolves a symbol, reuses stored candles when they are fresh, then runs fundamental, news, social, technical, prediction, and validation agents independently. One unavailable source does not stop the workflow. Ollama may summarize text. It never generates or modifies ML probabilities.

The prediction engine trains independent XGBoost classifiers for intraday and 5-session swing direction. Predictions are rejected when inputs are incomplete or stale. Model estimates are not investment advice.

APScheduler runs in Asia/Kolkata. Exchange holidays skip market predictions. Closing evaluation stores outcomes after the prediction horizon finishes. Models are never retrained automatically.
