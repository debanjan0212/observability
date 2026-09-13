# HLD: Agentic Event Platform and End-to-End Observability

## Runtime path

The browser UI sends an event brief to the API. W3C trace context is propagated on the Fetch request. The API starts a server span and orchestrates nine specialized agents. Each agent creates a child span and emits duration/run/error metrics. JSON logs include the active trace and span IDs. SDK telemetry is sent to a local or sidecar Collector, which batches, retries, limits memory, and exports to the selected backend.

## RUM path

`web/rum-source.js` uses the OpenTelemetry Web SDK and Fetch instrumentation. It records page views, API Fetch spans, Web Vitals, and browser errors. In local development it exports to `http://localhost:4318/v1/traces`. In production, serve RUM from the same origin and reverse proxy `/otel/v1/traces` to an authenticated Collector receiver. This prevents browser exposure of backend credentials.

## Metrics

The service emits:

- `event_http_requests_total`
- `event_agent_runs_total`
- `event_agent_errors_total`
- `event_workflow_duration_ms`
- `event_agent_duration_ms`

The Collector receives metrics through OTLP and applies the same memory limiter and batch processor as traces. A production Collector should add a metrics backend exporter and monitor refused data, queue depth, retries, and process memory.

## Deployment options

| Runtime | Application | Collector | Browser endpoint |
|---|---|---|---|
| Docker Compose | Container | Compose service | `localhost:4318` |
| Kubernetes | Deployment | Sidecar or Operator | Ingress to Collector |
| ECS/Container Apps | Task/revision | Sidecar or gateway | Private ingress route |
| VM | Systemd/container | Local agent or gateway | Reverse proxy route |

The deployment must provide service identity, private network access to the Collector, secret injection for backend auth, health checks on `/health`, and graceful scaling. Use durable workflow storage and asynchronous queues before enabling real ticketing, payments, supplier booking, or external notifications.
