.PHONY: help up reset-demo bootstrap-demo dev dev-observability demo people-search-poc demo-traffic down api web seed seed-api seed-boards seed-resources reclassify-jobs backfill-companies backfill-logos reindex-jobs grant-role db-migrate test lint format logs-api logs-web logs-elasticsearch logs-agent ps smoke-test check-apm-data web-typecheck web-build gen-api supabase-up supabase-down supabase-status ollama-pull mobile extension-build extension-test licenses licenses-check

help:
	@echo "SkillRadar local commands"
	@echo "  make up      Full local spin-up: stack, schema, Supabase, demo admin/seeker/recruiter logins, seed data, first ingestion run"
	@echo "  make reset-demo Delete this project's containers AND volumes (type the project name to confirm; RESET_SUPABASE=yes also removes Supabase data)"
	@echo "  make bootstrap-demo Create or repair the local demo admin, job seeker and recruiter logins (local only)"
	@echo "  make dev     Start local Docker Compose stack"
	@echo "  make demo    Start Docker services, seed job data, and verify the local job demo"
	@echo "  make people-search-poc Start services, seed synthetic candidates, and verify recruiter search"
	@echo "  make dev-observability Start stack with optional Elastic Agent overlay"
	@echo "  make logs-api Follow API container logs"
	@echo "  make logs-web Follow web container logs"
	@echo "  make logs-elasticsearch Follow Elasticsearch container logs"
	@echo "  make logs-agent Follow Elastic Agent container logs"
	@echo "  make down    Stop local Docker Compose stack"
	@echo "  make api     Run FastAPI locally from services/api"
	@echo "  make web     Run Next.js locally from apps/web"
	@echo "  make seed    Seed 10 realistic sample jobs inside the API container"
	@echo "  make seed-api Seed sample jobs (the API route is admin-only, so this runs the seed script)"
	@echo "  make seed-boards Load the company career board registry when it is empty (idempotent)"
	@echo "  make seed-resources Load the learning resource catalog (idempotent)"
	@echo "  make reclassify-jobs Re-run skill extraction on stored jobs (add ARGS=--dry-run to preview)"
	@echo "  make backfill-companies Normalize company rows and report duplicates (ARGS=--apply writes and merges)"
	@echo "  make backfill-logos Fetch company logos from company websites (ARGS=\"--limit 25 --force\")"
	@echo "  make reindex-jobs Rebuild the jobs-v2 search index with embeddings and swap the alias (ARGS=--dry-run, --no-swap)"
	@echo "  make db-migrate Bring the database schema to Alembic head (also runs at API startup)"
	@echo "  make grant-role USER_ID=<uuid> ROLE=<job_seeker|recruiter|admin> Set a user's role"
	@echo "  make test    Run backend tests"
	@echo "  make licenses Regenerate THIRD_PARTY_LICENSES.md (run pnpm install first)"
	@echo "  make licenses-check Fail when THIRD_PARTY_LICENSES.md is out of date"
	@echo "  make smoke-test Run local API/Elasticsearch smoke checks"
	@echo "  make check-apm-data Verify APM transactions/spans in DataObs Elasticsearch"
	@echo "  make demo-traffic Generate APM/RUM/ingestion demo API traffic"
	@echo "  make web-typecheck Run frontend TypeScript checks"
	@echo "  make web-build Build the frontend"
	@echo "  make gen-api Regenerate packages/shared OpenAPI schema and types"
	@echo "  make supabase-up Start local Supabase (CLI via npx, needs Docker)"
	@echo "  make supabase-down Stop local Supabase"
	@echo "  make supabase-status Show local Supabase URLs and keys"
	@echo "  make ollama-pull Pull the default local model (Ollama on the host)"
	@echo "  make mobile  Start the Expo dev server for apps/mobile"
	@echo "  make extension-build Build the browser extension into apps/extension/dist (set SKILLRADAR_API_URL for a non-local API)"
	@echo "  make extension-test Run the browser extension tests"

up:
	bash ./scripts/up.sh
reset-demo:
	bash ./scripts/reset-demo.sh
bootstrap-demo:
	docker compose exec -T api python -m app.scripts.bootstrap_demo
dev:
	docker compose up --build

demo:
	./scripts/start-local-demo.sh

people-search-poc:
	bash ./scripts/start-people-search-poc.sh

demo-traffic:
	./scripts/generate-observability-demo-traffic.sh

dev-observability:
	docker compose -f docker-compose.yml -f docker-compose.elastic-agent.yml up --build

down:
	docker compose down

api:
	cd services/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web:
	pnpm --filter skillradar-web dev

seed:
	docker compose exec api python -m app.scripts.seed

seed-api: seed
seed-boards:
	docker compose exec api python -m app.scripts.seed_company_boards
seed-resources:
	docker compose exec api python -m app.scripts.seed_learning_resources
reclassify-jobs:
	docker compose exec api python -m app.scripts.reclassify_jobs $(ARGS)

backfill-companies:
	docker compose exec api python -m app.scripts.backfill_companies $(ARGS)
backfill-logos:
	docker compose exec api python -m app.scripts.backfill_logos $(ARGS)
reindex-jobs:
	docker compose exec api python -m app.scripts.reindex_jobs $(ARGS)

db-migrate:
	docker compose exec -T api python -m app.scripts.db_migrate
grant-role:
	docker compose exec api python -m app.scripts.grant_role $(USER_ID) $(ROLE)

test:
	cd services/api && python -m pytest

logs-api:
	docker compose logs -f api

logs-web:
	docker compose logs -f web

logs-elasticsearch:
	docker compose logs -f elasticsearch

ps:
	docker compose ps

logs-agent:
	docker compose -f docker-compose.yml -f docker-compose.elastic-agent.yml logs -f elastic-agent

smoke-test:
	./scripts/smoke-test.sh

check-apm-data:
	./scripts/check-apm-data.sh

web-typecheck:
	pnpm -r typecheck

web-build:
	pnpm --filter skillradar-web build

lint:
	pnpm --filter skillradar-web lint

format:
	@echo "Add formatter commands as the MVP matures."
gen-api:
	python services/api/scripts/export_openapi.py
	pnpm --filter @skillradar/shared generate
supabase-up:
	npx supabase@3.8.0 start
supabase-down:
	npx supabase@3.8.0 stop
supabase-status:
	npx supabase@3.8.0 status
ollama-pull:
	ollama pull qwen2.5:7b-instruct
mobile:
	pnpm --filter @skillradar/mobile start

extension-build:
	pnpm --filter @skillradar/extension build

extension-test:
	pnpm --filter @skillradar/extension test

licenses:
	python3 scripts/generate-third-party-licenses.py

licenses-check:
	python3 scripts/generate-third-party-licenses.py --check
