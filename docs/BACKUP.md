# Backup and restore

PostgreSQL holds research history, predictions, watchlists, and the hashed application user. Local fallback files under `backend/data/` are used only when the database is unavailable.

Do not publish database ports. Run backup commands from the host against the Compose service, or from a local PostgreSQL install.

## Backup

Docker Compose:

```bash
mkdir -p backups
docker compose exec -T postgres pg_dump -U stocknify stocknify > backups/stocknify-$(date +%Y%m%d-%H%M%S).sql
```

Or:

```bash
make backup
```

Also copy these directories if they exist:

- `backend/artifacts/` — trained model files
- `backend/data/` — local watchlist, monitoring, prediction, and evaluation stores
- `.env` — secrets; store this separately from the SQL dump

## Restore

Stop writers first:

```bash
docker compose stop backend frontend
```

Restore into an empty database:

```bash
docker compose exec -T postgres psql -U stocknify -d stocknify < backups/stocknify-YYYYMMDD-HHMMSS.sql
```

If the database already has objects, recreate it before restore:

```bash
docker compose exec postgres psql -U stocknify -d postgres -c "DROP DATABASE IF EXISTS stocknify;"
docker compose exec postgres psql -U stocknify -d postgres -c "CREATE DATABASE stocknify;"
docker compose exec -T postgres psql -U stocknify -d stocknify < backups/stocknify-YYYYMMDD-HHMMSS.sql
```

Then start the stack and confirm health:

```bash
docker compose start backend frontend
curl http://127.0.0.1:8000/api/v1/health
```

## Local PostgreSQL

```bash
pg_dump -U stocknify stocknify > backups/stocknify.sql
psql -U stocknify -d stocknify < backups/stocknify.sql
```

After restore, sign in with the same `AUTH_USERNAME`. If you changed `AUTH_PASSWORD`, the next successful login updates the stored password hash.
