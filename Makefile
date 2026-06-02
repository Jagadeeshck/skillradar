.PHONY: help dev down api web test lint format

help:
	@echo "SkillRadar local commands"
	@echo "  make dev     Start local Docker Compose stack"
	@echo "  make down    Stop local Docker Compose stack"
	@echo "  make api     Run FastAPI locally from services/api"
	@echo "  make web     Run Next.js locally from apps/web"
	@echo "  make test    Run backend tests placeholder"

dev:
	docker compose up --build

down:
	docker compose down

api:
	cd services/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web:
	cd apps/web && npm run dev

test:
	cd services/api && python -m pytest

lint:
	cd apps/web && npm run lint

format:
	@echo "Add formatter commands as the MVP matures."
