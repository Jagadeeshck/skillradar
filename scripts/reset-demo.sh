#!/usr/bin/env bash
# Removes this Compose project's containers AND volumes (database, search index, model cache).
# Needs the project name typed back (or CONFIRM=<project> for non-interactive use).
# Supabase data is removed only when RESET_SUPABASE=yes.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
PROJECT="${COMPOSE_PROJECT_NAME:-$(basename "$PWD" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9_-')}"
printf 'This will delete the containers and VOLUMES of Compose project "%s":\n' "$PROJECT"
docker compose -p "$PROJECT" config --volumes 2>/dev/null | sed 's/^/  volume: /' || true
docker volume ls --filter "label=com.docker.compose.project=$PROJECT" --format '  existing volume: {{.Name}}' || true
if [[ "${RESET_SUPABASE:-}" == "yes" ]]; then
  printf 'It will also stop local Supabase and delete its data (RESET_SUPABASE=yes).\n'
else
  printf 'Supabase data is kept (set RESET_SUPABASE=yes to remove it too).\n'
fi
answer="${CONFIRM:-}"
if [[ -z "$answer" ]]; then
  read -r -p "Type the project name ($PROJECT) to continue: " answer
fi
if [[ "$answer" != "$PROJECT" ]]; then
  echo "Aborted: confirmation did not match. Nothing was removed." >&2
  exit 1
fi
docker compose -p "$PROJECT" down -v --remove-orphans
if [[ "${RESET_SUPABASE:-}" == "yes" ]]; then
  npx --yes supabase@3.8.0 stop --no-backup
fi
echo "Reset done. Run make up to rebuild the demo."
