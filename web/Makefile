# Marine AI web platform (docker). On Windows without make, use dev.ps1.
COMPOSE = docker compose -f docker-compose.yml
BACKEND = $(COMPOSE) exec backend

.PHONY: dev up down migrate seed test logs snapshot

dev:            ## build and start the whole stack
	$(COMPOSE) up --build

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down

migrate:        ## apply database migrations
	$(BACKEND) alembic upgrade head

seed:           ## demo user (demo@example.org / reefdemo2026) + site + analyses
	$(BACKEND) python scripts/seed.py

test:           ## backend tests (SQLite + local storage, no services needed)
	$(BACKEND) python -m pytest -q

logs:
	$(COMPOSE) logs -f backend worker
