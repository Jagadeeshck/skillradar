#!/usr/bin/env bash
set -euo pipefail

require_line() {
  local file="$1"
  local pattern="$2"
  if ! rg -q --fixed-strings "$pattern" "$file"; then
    echo "Missing expected line in ${file}: ${pattern}" >&2
    exit 1
  fi
}

require_line .env.example "API_INTERNAL_URL=http://api:8000"
require_line .env.example "NEXT_PUBLIC_API_URL=http://localhost:8000"
require_line docker-compose.yml "API_INTERNAL_URL: http://api:8000"
require_line docker-compose.yml "NEXT_PUBLIC_API_URL: http://localhost:8000"
require_line apps/web/lib/api.ts "const SERVER_API_URL ="
require_line apps/web/lib/api.ts 'fetch(`${SERVER_API_URL}${path}`'
require_line apps/web/lib/api.ts "createApiClient({ baseUrl: BROWSER_API_URL })"
require_line packages/shared/src/client.ts 'request<ResumeAnalyseResponse>("/resume/analyse"'
require_line docs/testing.md "Set `API_INTERNAL_URL=http://api:8000`"

echo "Docker networking configuration check passed."
