# Production Readiness

## Required deployment configuration

Set `EVENT_API_TOKEN` through a secret manager. Requests to `POST /events` must include `Authorization: Bearer <token>`. Put the service behind an identity-aware ingress for user authentication and use tenant authorization before allowing event access.

Set `EVENT_DB_PATH` only for local SQLite mode. Production deployments must replace the repository layer with managed PostgreSQL and enable automated backups, encryption, migrations, connection pooling, and least-privilege credentials.

The current in-process action queue is a local adapter. Production workers must use a durable queue such as SQS, Pub/Sub, Kafka, RabbitMQ, or a managed equivalent. Actions need an idempotency key, retry policy, dead-letter queue, timeout, and reconciliation job.

## Deployment sequence

1. Build and scan the image in CI.
2. Apply database migrations.
3. Create runtime secrets for API auth and Collector backend auth.
4. Deploy the Collector and validate its health and export metrics.
5. Deploy at least two application replicas with readiness and liveness checks.
6. Route the UI and API through HTTPS ingress.
7. Route `/otel/v1/traces` to an authenticated Collector HTTP receiver for browser RUM.
8. Enable dashboards and alerts from `observability/alerts.yaml`.
9. Run a synthetic event creation check and verify one browser-to-agent trace.

## Cloud mapping

The Kubernetes manifest in `infra/kubernetes/event-platform.yaml` is a portable starting point. On ECS use a task definition with app and Collector containers. On Cloud Run or Azure Container Apps use a private Collector gateway when sidecars are constrained. On VMs use systemd or a container supervisor. In every case the app only needs OTLP endpoint, service metadata, database configuration, and secret references.
