# @skillradar/shared

Typed API client and types generated from the FastAPI OpenAPI schema. Used by `apps/web` and `apps/mobile`.

```ts
import { createApiClient } from "@skillradar/shared";

const api = createApiClient({
  baseUrl: "http://localhost:8000",
  getAccessToken: async () => session?.access_token, // Authorization header only when a token is returned
});
const jobs = await api.listJobs({ keyword: "python" });
```

Methods: `listJobs`, `getJob`, `getDashboardStats`, `getMe`, `registerMe`, `analyseResume(file)`, `getJobRecommendations`. Failed requests throw `ApiError` (with `status`).

## Regenerating after API changes

```bash
make gen-api
```

This runs `python services/api/scripts/export_openapi.py` (writes `openapi.json`, no database needed) and then `pnpm --filter @skillradar/shared generate` (writes `src/generated/schema.ts`). Both files are committed; CI fails if they drift.

The repo uses pnpm 12.31.0 and Node 26. The client sends `Authorization: Bearer <token>` when `getAccessToken` returns a token. Auth setup: `docs/auth-and-roles.md`.
