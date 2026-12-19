# Installation guide

Stocknify AI is a personal research application. It does not place trades and does not require a paid market-data API key.

## Prerequisites

- Python 3.12+
- Node.js 22+
- PostgreSQL 16, or Docker Compose
- Optional: Ollama for local summaries
- macOS: `libomp` if XGBoost fails to load

## 1. Copy environment files

```bash
cp .env.example .env
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

Edit `.env` and replace:

- `POSTGRES_PASSWORD`
- `AUTH_PASSWORD` (at least 10 characters)
- `JWT_SECRET` (at least 32 characters)

Keep `TRADING_ENABLED=false`. Leave `MARKET_DATA_API_KEY` empty. Yahoo Finance, Google News RSS, and optional Reddit public JSON work without a paid key.

## 2. Local development

Start PostgreSQL, then:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000) and sign in with `AUTH_USERNAME` and `AUTH_PASSWORD`.

The API health endpoint stays public at [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health). Every other API route requires a session.

## 3. Docker Compose

```bash
cp .env.example .env
# edit secrets in .env
docker compose up --build
```

The stack starts PostgreSQL, the backend, the frontend, and Ollama. Redis is optional:

```bash
docker compose --profile redis up --build
```

If you enable Redis, set `REDIS_URL=redis://redis:6379/0` in `.env`.

PostgreSQL and Ollama stay on the internal Docker network. Only the frontend and backend are published, and only on `127.0.0.1`.

Pull a local model after Ollama is healthy:

```bash
docker compose exec ollama ollama pull llama3.2
```

## 4. Verify

```bash
curl http://127.0.0.1:8000/api/v1/health
cd backend && source .venv/bin/activate && pytest
cd frontend && npm test
```
