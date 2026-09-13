# High-Level Design: Cloud-Agnostic OpenTelemetry Platform

## 1. Purpose

This design provides a reusable observability path for Python services. It standardizes instrumentation and telemetry transport while allowing each environment to choose its runtime and observability backend.

## 2. Goals and non-goals

### Goals

- Provide traces and metrics through OpenTelemetry SDKs and OTLP.
- Correlate application JSON logs with active traces.
- Support local development, sidecars, daemon agents, and centralized gateways.
- Keep backend credentials and exporter-specific behavior out of application code.
- Provide repeatable Terraform/OpenTofu and Terragrunt infrastructure workflows.
- Make failure behavior bounded through batching, queues, retries, and memory limits.

### Non-goals

- Selecting or provisioning a specific commercial observability backend.
- Defining one cloud provider's network, IAM, or container service resources.
- Replacing the platform's existing log collection system.
- Guaranteeing lossless telemetry during an application or infrastructure outage.

## 3. Logical architecture

```text
                                        +----------------------+
                                        | OTLP-compatible       |
                                        | backend(s)            |
                                        +----------^-----------+
                                                   |
                                                   | OTLP/HTTP or gRPC
                                        +----------+-----------+
                                        | OpenTelemetry         |
                                        | Collector             |
                                        | receive/process/export|
                                        +----^-------------^----+
                                             |             |
                                     OTLP    |             | metrics/health
                                             |             |
                                +------------+--+      +---+----------------+
                                | Python service |      | Collector platform |
                                | SDK + spans    |      | monitoring         |
                                | JSON logs      |      +--------------------+
                                +-------+--------+
                                        |
                                        | stdout/stderr
                                        v
                                Platform log agent -> log backend
```

## 4. Components

### 4.1 Python application SDK

`sdk/otel_app/bootstrap.py` creates a `TracerProvider` with:

- Service name, version, and environment resources.
- Parent-based trace ID ratio sampling.
- Batch span processing.
- OTLP gRPC export using `OTEL_EXPORTER_OTLP_ENDPOINT`.
- Python logging instrumentation that injects `otelTraceID` and `otelSpanID`.
- JSON-compatible logging output.

Framework-specific instrumentation, such as FastAPI, requests, database clients, and messaging libraries, is installed by application-specific extras and initialized at the application boundary.

### 4.2 Collector

The Collector receives OTLP over gRPC or HTTP. Its baseline pipeline applies:

1. `memory_limiter` to bound process memory and protect the host.
2. `resource` enrichment for common telemetry metadata.
3. `batch` with bounded batch sizes and timeout to reduce network calls and backend overhead.
4. Backend exporters defined through deployment configuration.

Production overlays may add authentication extensions, TLS, filtering, redaction, persistent queues, tail sampling, load balancing, and metrics pipelines.

### 4.3 Backend

The backend is any system supporting the selected Collector exporter, including hosted OTLP services, self-managed systems, or cloud-native observability platforms. Backend-specific configuration is deliberately isolated from application repositories.

### 4.4 Log pipeline

Applications write structured JSON logs to stdout/stderr. The runtime or node log agent ships logs to the selected log backend. The following fields are recommended:

| Field | Purpose |
|---|---|
| `time` | Event timestamp |
| `level` | Severity |
| `logger` | Source logger |
| `message` | Human-readable event |
| `trace_id` | Trace correlation |
| `span_id` | Span correlation |
| `service.name` | Service identity |
| `deployment.environment.name` | Environment identity |

## 5. Deployment topologies

### Local development

Docker Compose runs the application and Collector on a shared network. The Collector exposes OTLP ports on localhost and uses the debug exporter or a configured development backend.

### Sidecar

Each workload runs an application container and Collector container in the same task, pod, or service unit. The application sends OTLP over the local network. This provides isolation and workload-specific policy but increases per-workload resource use.

### Daemon or node agent

A Collector runs once per node and receives telemetry from workloads over a protected node-local endpoint. This reduces sidecar overhead and is appropriate when the runtime provides reliable local networking.

### Gateway tier

A horizontally scaled Collector gateway receives telemetry from agents or sidecars. It owns backend credentials, tail sampling, tenant routing, and centralized policy. The gateway must be load-balanced and monitored as a production service.

## 6. Telemetry flows

### Trace flow

1. Application code starts or propagates a span.
2. The SDK records span data in memory.
3. The batch processor sends spans over OTLP.
4. The Collector validates, enriches, batches, and exports spans.
5. The backend indexes the trace using service and deployment resource attributes.

### Metric flow

Metrics follow the same OTLP boundary when metric instrumentation is enabled. Collector metric pipelines should be added alongside the trace pipeline and should include the same memory and batch controls.

### Log flow

1. The application emits JSON to stdout/stderr.
2. The runtime log agent captures and transports the record.
3. The log backend indexes structured fields.
4. Operators pivot from `trace_id` or `span_id` between logs and traces.

## 7. Configuration contract

The following environment variables are the baseline application contract:

| Variable | Description |
|---|---|
| `OTEL_SERVICE_NAME` | Stable logical service name |
| `OTEL_SERVICE_VERSION` | Deployable version or build identifier |
| `OTEL_ENVIRONMENT` | Environment name |
| `OTEL_RESOURCE_ATTRIBUTES` | Additional resource attributes |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Collector OTLP endpoint |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `grpc` or `http/protobuf` |
| `OTEL_TRACES_SAMPLER` | Sampling strategy |
| `OTEL_TRACES_SAMPLER_ARG` | Sampling parameter |

Backend endpoint and authorization variables belong to the Collector runtime, not the application.

## 8. Reliability and failure behavior

- Batch processors reduce request overhead and smooth bursts. The baseline flushes at 1,024 items, caps batches at 2,048 items, or flushes after five seconds.
- Memory limiters prevent unbounded Collector growth.
- The backend exporter uses a bounded queue and exponential retry window; production deployments should tune these values against backend quotas and workload volume.
- Applications should continue serving business traffic if telemetry export is unavailable.
- Local buffers are finite; telemetry loss is expected during prolonged outages.
- Gateway tiers should run multiple replicas across failure domains.
- Collector configuration changes should be validated before rollout.

## 9. Performance and capacity

Capacity depends on span volume, attribute cardinality, payload size, sampling rate, and backend latency. Establish per-service baselines for spans per second and bytes per second. Scale Collectors horizontally when CPU, memory, queue depth, or export latency approaches the platform threshold. Avoid unbounded high-cardinality attributes such as raw URLs, user IDs, or request bodies.

## 10. Security and compliance

- Use private networking where possible.
- Use TLS for application-to-Collector and Collector-to-backend traffic outside local development.
- Store credentials in cloud secret managers, Kubernetes Secrets with appropriate controls, or equivalent runtime facilities.
- Apply least-privilege access to backend ingestion endpoints.
- Redact sensitive attributes before export.
- Define retention, deletion, residency, and access policies in the selected backend.
- Do not log secrets or unrestricted payloads.

## 11. Observability of the observability stack

Monitor:

- Collector CPU, memory, restarts, and availability.
- Received, processed, refused, and dropped telemetry.
- Export request errors, latency, retries, and queue depth.
- Application SDK export failures and span queue saturation.
- Log ingestion delay and parsing failures.

Alert on sustained export failure, data refusal, memory pressure, queue growth, and missing telemetry from critical services.

## 12. Infrastructure and delivery

The repository provides a Docker-based Terraform module in `infra/terraform` and a Terragrunt development wrapper in `infra/terragrunt/dev`. OpenTofu can consume the same HCL. Cloud-specific modules should supply the runtime, network, IAM, secret, and load-balancing resources while reusing the Collector configuration and application OTLP contract.

Recommended delivery stages are:

1. Validate Python, YAML, Terraform/OpenTofu, and Collector configuration.
2. Deploy to a development environment with the debug exporter.
3. Validate trace-log correlation and resource attributes.
4. Configure production backend authentication through secrets.
5. Roll out incrementally and compare application overhead and telemetry completeness.

## 13. Open decisions for a production implementation

- Target cloud/runtime and its network boundary.
- Primary and secondary telemetry backends.
- Required retention and data residency.
- Tail sampling policy and error/latency sampling rules.
- Whether logs should later move to the OpenTelemetry Logs pipeline.
- Collector deployment model: sidecar, daemon, gateway, or hybrid.
