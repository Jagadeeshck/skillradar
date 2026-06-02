# Elastic-native DataObs observability pack

SkillRadar Milestone 4 uses Elastic as the observability platform. FastAPI traces are emitted through the Elastic APM Python agent, host/container/service telemetry is intended to be collected through Elastic Agent and Fleet, and SkillRadar business events are emitted as ECS-style JSON logs.

## Local development behavior

- Elastic APM is disabled by default with `ELASTIC_APM_ENABLED=false` so local development works without Elastic Cloud, Fleet, or a local APM Server.
- If APM is enabled but the server URL, token, or agent setup is invalid, the API logs a warning and continues to run.
- The optional Docker overlay is started with `make dev-observability`; normal `make dev` does not require Elastic Agent.
- Local host access to SkillRadar Elasticsearch uses `http://localhost:9201`; Docker-internal access, including API and Elastic Agent containers, uses `http://elasticsearch:9201`.

## Fleet policy

**Policy name:** `dataobs-skillradar-observability-pack`

Recommended Elastic integrations:

1. **System integration** for host CPU, memory, disk, network metrics, and host logs.
2. **Docker integration** for container metrics, container logs, and Docker metadata.
3. **PostgreSQL integration** for database metrics and logs.
4. **Redis integration** for cache/queue metrics and logs.
5. **Elasticsearch integration** for cluster, index, indexing, and search metrics.
6. **APM integration** for Elastic APM traces, service maps, service metrics, and APM logs.
7. **Custom logs integration** for SkillRadar ECS JSON logs from the API container, split by dataset when possible:
   - `skillradar.api` for request/access logs.
   - `skillradar.business` for product and business telemetry events.
8. **Uptime/Synthetics later** for browser, frontend, and API availability checks.

## Target data streams

- `traces-apm*`
- `logs-apm*`
- `metrics-apm*`
- `logs-skillradar.api-*`
- `logs-skillradar.business-*`
- `metrics-system*`
- `metrics-docker*`
- `metrics-postgresql*`
- `metrics-redis*`
- `metrics-elasticsearch*`

## SkillRadar ECS JSON log datasets

### API access dataset

`event.dataset=skillradar.api` captures one access event per API request with ECS-style fields including request ID, HTTP method, URL path, status code, duration in nanoseconds, user agent, client address, and Elastic APM trace identifiers when available.

### Business dataset

`event.dataset=skillradar.business` captures safe product events such as jobs created, jobs classified, resumes analysed, recommendations generated, Elasticsearch indexing outcomes, ingestion runs, and frontend events. Resume raw text, uploaded file contents, secrets, and tokens must not be logged.

## Custom logs integration notes

For a Fleet-managed Elastic Agent, configure the Custom logs integration to read API container JSON logs and preserve JSON keys. Use processors to route events by `event.dataset` into the desired namespace/data stream. For production, use an explicit log path or container label selector for the SkillRadar API container instead of collecting all containers into the custom dataset.

## Troubleshooting local Fleet enrollment

### Error: `connection to fleet-server is insecure`

Local DataObs POC environments may expose Fleet Server over plain HTTP, for example `http://host.docker.internal:8220`. Elastic Agent refuses insecure Fleet enrollment unless it is explicitly allowed.

For local POC enrollment only, set:

```env
FLEET_INSECURE=true
```

Keep `FLEET_URL` pointed at the DataObs Fleet Server and keep using the Fleet enrollment token from Kibana. In production, do not rely on insecure enrollment; run Fleet Server over HTTPS with a trusted CA/certificate chain.

## Screenshots to capture for DataObs website

- Elastic APM service map for SkillRadar.
- FastAPI latency p95 by endpoint.
- Resume analysis trace waterfall.
- Recommendation generation trace waterfall.
- Error overview.
- Docker container metrics.
- System CPU/memory/disk dashboard.
- Elasticsearch `jobs-v1` indexing/search metrics.
- Business KPI dashboard: jobs classified, resumes analysed, recommendations generated.
- Skill demand dashboard: top skills, top role families, remote/hybrid split.
