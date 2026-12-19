.PHONY: help env backend-install frontend-install backend-dev frontend-dev migrate seed db-init up down logs test backup

help:
	@echo "Stocknify AI"
	@echo "  make env               Copy .env.example files"
	@echo "  make backend-install   Create venv and install backend deps"
	@echo "  make frontend-install  Install frontend deps"
	@echo "  make backend-dev       Run FastAPI locally"
	@echo "  make frontend-dev      Run Next.js locally"
	@echo "  make migrate           Apply Alembic migrations"
	@echo "  make seed              Load idempotent test seed data"
	@echo "  make db-init           Migrate and seed an empty database"
	@echo "  make up                Start Docker Compose stack"
	@echo "  make down              Stop Docker Compose stack"
	@echo "  make test              Run backend and frontend tests"
	@echo "  make backup            Dump PostgreSQL to backups/"

env:
	cp -n .env.example .env || true
	cp -n backend/.env.example backend/.env || true
	cp -n frontend/.env.example frontend/.env.local || true

backend-install:
	cd backend && python3.12 -m venv .venv && . .venv/bin/activate && pip install -U pip && pip install -r requirements.txt

frontend-install:
	cd frontend && npm install

backend-dev:
	cd backend && . .venv/bin/activate && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

frontend-dev:
	cd frontend && npm run dev

migrate:
	cd backend && . .venv/bin/activate && alembic upgrade head

seed:
	cd backend && . .venv/bin/activate && python -m app.db.seed

db-init:
	cd backend && . .venv/bin/activate && python -m app.db.init_db

up:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f

test:
	cd backend && . .venv/bin/activate && pytest
	cd frontend && npm test

backup:
	mkdir -p backups
	docker compose exec -T postgres pg_dump -U $${POSTGRES_USER:-stocknify} $${POSTGRES_DB:-stocknify} > backups/stocknify-$$(date +%Y%m%d-%H%M%S).sql

