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
6. **Custom logs integration** for SkillRadar ECS JSON logs from the API container, split by dataset when possible:
   - `skillradar.api` for request/access logs.
   - `skillradar.business` for product and business telemetry events.
7. **APM integration** for Elastic APM traces, service maps, service metrics, and APM logs.
8. **Uptime/Synthetics later** for browser, frontend, and API availability checks.

## Monitoring PostgreSQL, Redis, Docker, and Elasticsearch with one Elastic Agent container

SkillRadar already runs one Fleet-managed Elastic Agent container through `docker-compose.elastic-agent.yml`. Use that same enrolled agent to collect metrics and logs for PostgreSQL, Redis, Docker containers, and the local SkillRadar Elasticsearch service. Do not install sidecar agents inside the `postgres` or `redis` containers.

The Elastic Agent container joins the Compose network, so it can reach other Compose services by service name. Configure Fleet integrations with Docker-internal addresses, not host-loopback addresses:

- PostgreSQL host from Elastic Agent: `postgres:5432`
- Redis host from Elastic Agent: `redis:6379`
- SkillRadar Elasticsearch host from Elastic Agent: `http://elasticsearch:9201`
- Docker socket: `unix:///var/run/docker.sock`

Do not use `localhost` in Fleet integration host settings from the Elastic Agent container. Inside that container, `localhost` means the agent container itself, not the PostgreSQL, Redis, Elasticsearch, or API containers. Use Compose service names for service integrations and the Unix socket path for Docker.

### PostgreSQL integration settings

Recommended local POC settings:

- Host: `postgres:5432`
- DSN alternative: `postgres://skillradar:skillradar@postgres:5432/skillradar?sslmode=disable`
- Username: `skillradar`
- Password: `skillradar`
- Database: `skillradar`
- Period: `10s`

The local application user is acceptable for a local POC. For a narrower monitoring account, create an optional PostgreSQL monitoring user:

```sql
CREATE USER skillradar_monitor WITH PASSWORD 'skillradar_monitor';
GRANT pg_monitor TO skillradar_monitor;
GRANT CONNECT ON DATABASE skillradar TO skillradar_monitor;
```

For richer `pg_stat_*` metrics, grant `SELECT` on relevant `pg_stat` views and consider enabling `pg_stat_statements`, but avoid capturing sensitive resume text or raw query parameters.

### Redis integration settings

Recommended local POC settings:

- Host: `redis:6379`
- Password: empty for the local POC Redis container
- Period: `10s`

### Elasticsearch integration settings

Recommended local POC settings:

- Host: `http://elasticsearch:9201`
- Security: disabled for the local POC SkillRadar Elasticsearch container
- Period: `10s`

### Docker integration settings

Recommended local POC settings:

- Docker socket path: `unix:///var/run/docker.sock`
- Use the existing Elastic Agent Docker socket mount and container log mount from `docker-compose.elastic-agent.yml`:
  - `/var/run/docker.sock:/var/run/docker.sock:ro`
  - `/var/lib/docker/containers:/var/lib/docker/containers:ro`

## Expected Kibana data streams

- `traces-apm*`
- `logs-apm*`
- `metrics-apm*`
- `logs-skillradar.api-*`
- `logs-skillradar.business-*`
- `metrics-system*`
- `metrics-postgresql.*`
- `logs-postgresql.*`
- `metrics-redis.*`
- `metrics-docker.*`
- `logs-docker.*`
- `metrics-elasticsearch.*`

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

## Troubleshooting local service integrations

Run these checks from the project root while the observability overlay is running.

### PostgreSQL metrics are missing

Verify that the Elastic Agent container can open a TCP connection to PostgreSQL over the Compose network:

```bash
docker compose exec elastic-agent sh -c 'nc -zv postgres 5432'
```

If the connection works but metrics are still missing, confirm that the PostgreSQL integration host is `postgres:5432` or that the DSN uses `postgres` as the hostname.

### Redis metrics are missing

Verify that the Elastic Agent container can open a TCP connection to Redis over the Compose network:

```bash
docker compose exec elastic-agent sh -c 'nc -zv redis 6379'
```

If the connection works but metrics are still missing, confirm that the Redis integration host is `redis:6379` and that the password is empty for the local POC.

### Elasticsearch metrics are missing

Verify that the Elastic Agent container can reach the SkillRadar Elasticsearch HTTP endpoint over the Compose network:

```bash
docker compose exec elastic-agent sh -c 'curl http://elasticsearch:9201'
```

If the request works but metrics are still missing, confirm that the Elasticsearch integration host is `http://elasticsearch:9201` and that security is disabled for the local POC.

### Fleet settings use `localhost`

If any Fleet integration uses `localhost`, change it to the Docker service name that the Elastic Agent container can resolve:

- PostgreSQL: use `postgres:5432`, not `localhost:5432`.
- Redis: use `redis:6379`, not `localhost:6379`.
- SkillRadar Elasticsearch: use `http://elasticsearch:9201`, not `http://localhost:9201`.
- Docker: use `unix:///var/run/docker.sock`, not a TCP localhost endpoint.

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
