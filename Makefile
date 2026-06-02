.PHONY: help dev dev-observability down api web seed test lint format logs-api logs-agent smoke-test web-typecheck web-build

help:
	@echo "SkillRadar local commands"
	@echo "  make dev     Start local Docker Compose stack"
	@echo "  make dev-observability Start stack with optional Elastic Agent overlay"
	@echo "  make logs-api Follow API container logs"
	@echo "  make logs-agent Follow Elastic Agent container logs"
	@echo "  make down    Stop local Docker Compose stack"
	@echo "  make api     Run FastAPI locally from services/api"
	@echo "  make web     Run Next.js locally from apps/web"
	@echo "  make seed    Seed 10 realistic sample jobs"
	@echo "  make test    Run backend tests"
	@echo "  make smoke-test Run local API/Elasticsearch smoke checks"
	@echo "  make web-typecheck Run frontend TypeScript checks"
	@echo "  make web-build Build the frontend"

dev:
	docker compose up --build

dev-observability:
	docker compose -f docker-compose.yml -f docker-compose.elastic-agent.yml up --build

down:
	docker compose down

api:
	cd services/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web:
	cd apps/web && npm run dev

seed:
	cd services/api && python -m app.scripts.seed

test:
	cd services/api && python -m pytest

logs-api:
	docker compose logs -f api

logs-agent:
	docker compose -f docker-compose.yml -f docker-compose.elastic-agent.yml logs -f elastic-agent

smoke-test:
	./scripts/smoke-test.sh

web-typecheck:
	cd apps/web && npm run typecheck

web-build:
	cd apps/web && npm run build

lint:
	cd apps/web && npm run lint

format:
	@echo "Add formatter commands as the MVP matures."
