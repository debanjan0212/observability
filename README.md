# Agentic Event Platform with OpenTelemetry

Cloud-neutral reference implementation for an event-management application. It combines a browser UI, agent orchestration, persistence, asynchronous action boundaries, OpenTelemetry traces/metrics/logs, browser RUM, Collector-based export, Docker, Kubernetes, Terraform/OpenTofu, Terragrunt, CI, and production-readiness guidance.

## What this repository provides

- Browser event-planning UI.
- Python HTTP API on port `8000`.
- Nine domain agents: planning, budget, venue, catering, accessibility, risk, schedule, registration, and notification.
- Idempotent event creation using `Idempotency-Key`.
- Local SQLite persistence.
- Production store contract for managed PostgreSQL.
- Local in-process action worker.
- Production durable queue contract for SQS, Pub/Sub, Kafka, RabbitMQ, or equivalent.
- JSON logs containing trace and span IDs.
- OTLP traces and metrics from the Python service.
- Browser RUM for page views, Fetch calls, Web Vitals, and browser errors.
- OpenTelemetry Collector with bounded batching, retry, queue, and memory protection.
- Vendor-neutral export to Grafana Cloud/LGTM, New Relic, Dynatrace, Elastic, Datadog, Splunk, cloud backends, or any OTLP-compatible system.
- Docker Compose local deployment.
- Kubernetes deployment template.
- Terraform/OpenTofu and Terragrunt foundation.
- Prometheus-compatible alert examples.
- GitHub Actions validation workflow.

## Architecture

```text
Browser UI + RUM
      | HTTPS / Fetch with W3C trace context
      v
Ingress / API authentication
      v
Python event API
      |
      +--> event.create span
      |      +--> planning agent
      |      +--> budget agent
      |      +--> venue agent
      |      +--> catering agent
      |      +--> accessibility agent
      |      +--> risk agent
      |      +--> schedule agent
      |      +--> registration agent
      |      +--> notification agent
      |
      +--> PostgreSQL or local SQLite
      +--> durable queue or local worker
      |
      +--> OTLP traces/metrics + JSON stdout logs
                     |
                     v
             OpenTelemetry Collector
                     |
                     v
             SaaS/backend exporters
```

## Local quick start

Prerequisites: Docker with Compose. No cloud account or model API key is required because the reference agents are deterministic.

```bash
docker compose up --build
```

Open `http://localhost:8000` for the UI.

Health check:

```bash
curl http://localhost:8000/health
```

Create an event:

```bash
curl -X POST http://localhost:8000/events \
  -H 'content-type: application/json' \
  -H 'Idempotency-Key: ai-summit-2026-001' \
  -d '{"name":"AI Summit","city":"Seattle","date":"2026-10-15","attendees":250,"budget":50000}'
```

If `EVENT_API_TOKEN` is configured, add:

```bash
-H "Authorization: Bearer $EVENT_API_TOKEN"
```

Repeat the request with the same idempotency key and the existing event is returned instead of creating a duplicate.

## Application flow

1. Browser loads the UI and RUM creates a page-view span.
2. User submits an event brief.
3. Fetch instrumentation adds W3C trace context.
4. API validates authentication, body size, date, attendees, budget, and idempotency key.
5. API creates an `event.create` parent span.
6. Orchestrator runs the nine agents and records a child span for each.
7. Event plan is persisted.
8. External actions are published to the configured queue or local worker.
9. API returns the plan.
10. SDK sends traces and metrics to the Collector over OTLP.
11. Collector batches, retries, queues, and exports telemetry.
12. Platform logging captures JSON stdout records and indexes `trace_id`/`span_id`.

## Observability

### Trace hierarchy

```text
browser.page_view
browser Fetch
POST /events
└── event.create
    ├── agent.planning
    ├── agent.budget
    ├── agent.venue
    ├── agent.catering
    ├── agent.accessibility
    ├── agent.risk
    ├── agent.schedule
    ├── agent.registration
    ├── agent.notification
    └── event.external_actions
```

### Metrics

- `event_http_requests_total`
- `event_agent_runs_total`
- `event_agent_errors_total`
- `event_workflow_duration_ms`
- `event_agent_duration_ms`

The Collector applies a memory limiter and batch processor to telemetry. The production configuration uses 1,024-item batches, a 2,048-item maximum, a five-second timeout, bounded sending queues, and retry backoff. Tune these values against backend quotas and workload volume.

### Logs

Application logs are JSON and include timestamp, level, logger, message, service name, `trace_id`, and `span_id`. Do not log prompts, tokens, authorization headers, attendee PII, payment data, or unrestricted request bodies.

### RUM

`web/rum-source.js` captures page views, browser Fetch spans, LCP, INP, CLS, browser errors, and unhandled promise rejections. The Docker build bundles it into `web/rum.js` (`npm run build` in `web/`), and the API serves that bundle at `/rum.js`. Local RUM sends to `http://localhost:4318/v1/traces`. Production should expose a same-origin authenticated route such as `/otel/v1/traces`; backend credentials must remain in the Collector secret store.

## Configuration

### Application

| Variable | Purpose | Local default |
|---|---|---|
| `OTEL_SERVICE_NAME` | Service identity | `event-management-orchestrator` |
| `OTEL_SERVICE_VERSION` | Release identity | `unknown` |
| `OTEL_ENVIRONMENT` | Environment | `unknown` |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Collector gRPC endpoint | `http://collector:4317` |
| `OTEL_TRACES_SAMPLER_ARG` | Trace ratio | `1.0` |
| `EVENT_API_TOKEN` | Bearer token when set | unset locally |
| `EVENT_STORE` | `sqlite` or `postgres` | `sqlite` |
| `EVENT_DB_PATH` | SQLite path | `events.db` (`/app/data/events.db` in the image) |
| `DATABASE_URL` | PostgreSQL connection string | unset |
| `QUEUE_MODE` | `local` or `durable` | `local` |

### Collector

| Variable | Purpose |
|---|---|
| `OTEL_BACKEND_OTLP_ENDPOINT` | Backend OTLP endpoint |
| `OTEL_BACKEND_AUTHORIZATION` | Backend authorization value |

Store production values in a secret manager, Kubernetes Secret, ECS secret, or equivalent. Do not commit `.env` files or tokens.

## Backend exporters

The application never changes for backend selection. Change the Collector exporter and pipeline:

```yaml
exporters:
  otlphttp/backend:
    endpoint: ${env:OTEL_BACKEND_OTLP_ENDPOINT}
    headers:
      authorization: ${env:OTEL_BACKEND_AUTHORIZATION}
```

This works with OTLP-compatible Grafana Cloud, New Relic, Dynatrace, Honeycomb, Elastic, and many hosted systems. Collector Contrib also provides platform-specific exporters such as Prometheus Remote Write, Loki, Elasticsearch, Datadog, Splunk, AWS, Azure, and Google Cloud integrations. Verify exporter availability against the selected Collector release before production rollout.

## Production deployment

### Kubernetes

The starting manifest is `infra/kubernetes/event-platform.yaml`:

```bash
kubectl apply -f infra/kubernetes/event-platform.yaml
```

Before applying it:

1. Replace the example image with your registry image.
2. Create `event-secrets` with `api-token`.
3. Create `otel-backend` with Collector backend environment variables.
4. Replace SQLite with the PostgreSQL adapter and migrations.
5. Replace the local queue with a durable queue adapter and worker Deployment.
6. Add TLS ingress and route `/otel/v1/traces` to the Collector.
7. Configure resource requests/limits, PodDisruptionBudget, NetworkPolicy, and autoscaling.

### Managed container runtimes

Use the same image on ECS, Cloud Run, Azure Container Apps, or another managed runtime. Run the Collector as a sidecar where supported; otherwise send OTLP to a private, horizontally scaled gateway Collector. The runtime must provide HTTPS ingress, secret injection, health checks, private backend connectivity, and at least two replicas for production availability.

### VM deployment

Run the application and Collector under a supervisor such as systemd or a container runtime. Use a reverse proxy for HTTPS, a private Collector endpoint, managed database connectivity, and a durable queue service.

## Persistence and queue adapters

`app/persistence.py` defines the contracts:

- `SQLiteEventStore`: local development adapter.
- `PostgresEventStore`: production adapter boundary selected by `EVENT_STORE=postgres`.
- Local `Queue`: development-only action worker.
- `DurableQueue`: production adapter boundary selected by `QUEUE_MODE=durable`.

Production implementations must include migrations, connection pooling, transactional idempotency, retry policy, dead-letter handling, visibility timeouts, action idempotency, and reconciliation jobs. Select a concrete cloud adapter once the target provider is chosen.

## Security

- Use HTTPS everywhere outside local development.
- Require API authentication and tenant authorization.
- Keep backend and model credentials out of browser and application source.
- Redact secrets and personal data before logging or telemetry export.
- Use least-privilege database and queue identities.
- Restrict Collector receivers to private networks or authenticated ingress.
- Add rate limits and request quotas.
- Scan images and dependencies in CI.

## CI/CD

`.github/workflows/ci.yml` performs Python compilation, unit tests, Terraform formatting, and Docker image build. Add dependency scanning, container vulnerability scanning, Collector config validation, browser bundle tests, database migration checks, and deployment smoke tests before production release.

## Infrastructure

- `infra/terraform`: Docker reference module.
- `infra/terragrunt/dev`: Terragrunt example.
- `infra/kubernetes/event-platform.yaml`: cloud-portable Kubernetes starting point.
- OpenTofu can use the same HCL as Terraform.

Cloud-specific modules should provision network, IAM, secrets, PostgreSQL, queue, runtime, ingress, TLS, and Collector gateway while preserving the application OTLP contract.

## Cost model

See `docs/COST-MODEL.md`. The monthly formula is:

```text
compute + database + queue + load balancer/egress
+ model inference + telemetry ingestion + telemetry retention
```

Local development is effectively `$0` beyond the developer machine. A small proof of concept commonly starts in the `$25-$150/month` platform range before model and hosted observability usage. Small production commonly starts around `$150-$800/month` before model and telemetry usage. LLM tokens and telemetry retention are usually the largest variable costs.

## Documentation map

- `docs/ADR-001.md`: OTLP and Collector boundary.
- `docs/ADR-002.md`: multi-agent workflow decision.
- `docs/HLD.md`: core high-level design.
- `docs/HLD-AGENT-PLATFORM.md`: agent, RUM, metrics, and deployment design.
- `docs/PRODUCTION-READINESS.md`: production rollout checklist.
- `docs/COST-MODEL.md`: cost assumptions and formulas.
- `infra/README.md`: infrastructure usage.

## Development limitations

The default agents are deterministic and do not call an LLM. The PostgreSQL and durable queue classes are explicit production adapter contracts, not provider-specific implementations. Choose the target cloud and managed services before implementing those adapters so transaction semantics, retries, authentication, and operational guarantees match the selected services.
