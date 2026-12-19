# Production deployment

Use this guide for a personal or private-network deployment. Stocknify AI is a research desk. Automatic trading stays disabled.

## Required secrets

Set these in `.env` before `docker compose up --build`:

| Variable | Requirement |
| --- | --- |
| `APP_ENV` | `production` |
| `APP_DEBUG` | `false` |
| `POSTGRES_PASSWORD` | unique, not the example value |
| `AUTH_PASSWORD` or `AUTH_PASSWORD_HASH` | password at least 10 characters |
| `JWT_SECRET` | at least 32 random characters, not the development default |
| `COOKIE_SECURE` | `true` when the site is served over HTTPS |
| `BACKEND_CORS_ORIGINS` | exact frontend origin only |
| `TRADING_ENABLED` | `false` |

The backend refuses to start in production if debug is on, the JWT secret is weak, or authentication is enabled without a password.

## Network exposure

- Publish frontend and backend on `127.0.0.1` only, or place them behind a reverse proxy you control.
- Do not publish PostgreSQL `5432`, Redis `6379`, or Ollama `11434`.
- Do not commit `.env`.
- Restrict CORS to the real frontend origin. Wildcard origins are rejected.

Example reverse-proxy origins:

```bash
BACKEND_CORS_ORIGINS=https://stocknify.local
NEXT_PUBLIC_API_BASE_URL=/api/v1
NEXT_PUBLIC_WS_BASE_URL=wss://stocknify.local/api/v1
COOKIE_SECURE=true
```

If the browser reaches the API through the Next.js rewrite, keep `NEXT_PUBLIC_API_BASE_URL=/api/v1`. Point the websocket URL at the same host you use for the UI.

## Start

```bash
docker compose up --build -d
docker compose exec ollama ollama pull llama3.2
curl http://127.0.0.1:8000/api/v1/health
```

Optional Redis:

```bash
REDIS_URL=redis://redis:6379/0
docker compose --profile redis up --build -d
```

## Operations

- Health: `GET /api/v1/health` (public)
- Sign in: `POST /api/v1/auth/login`
- All research, prediction, watchlist, and scheduler APIs require the session cookie or `Authorization: Bearer`
- Login is rate limited
- Financial uploads accept CSV/XLSX only, with a size limit
- Yahoo Finance data remains unofficial and delayed
- No paid API key is required

## Updates

```bash
git pull
docker compose up --build -d
```

Alembic migrations run when the backend container starts. Take a database backup before upgrading.

## Shutdown

```bash
docker compose down
```

`docker compose down -v` deletes PostgreSQL and Ollama volumes. Use it only when you intend to erase stored research data.
