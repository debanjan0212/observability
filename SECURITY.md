# Security

## Reporting a problem

Use **Report a vulnerability** on this repository's **Security** tab (GitHub private vulnerability reporting),
with what you found and how to reproduce it. Please do not open a public issue for anything exploitable.

## What this service is trusted with

The event API takes event requests (name, city, date, attendees, budget) and stores the plan. The agents are
deterministic: they call no AI model and no outside service. The app holds only `EVENT_API_TOKEN`. The
Collector holds the telemetry backend credential (`OTEL_BACKEND_AUTHORIZATION`); the app never sees it.

## What is enforced, and where

| Rule | Where | Test |
|---|---|---|
| `POST /events` needs `Authorization: Bearer <EVENT_API_TOKEN>` when the variable is set | `event_app.py` `handle_event` | none |
| Empty bodies and bodies over 16 KB are refused before they are read | `event_app.py` `handle_event` | none |
| Every request needs an `Idempotency-Key` of 128 characters or fewer. A repeat returns the stored result, never a second plan | `event_app.py` `handle_event`, `app/persistence.py` | `test_idempotency_storage_round_trip`, `test_ui_request_is_accepted` |
| The date must be ISO, attendees and budget must be positive. Bad input is a 400 | `event_app.py` `handle_event` | none |
| Unexpected errors return `internal error`; the detail goes to the trace only | `event_app.py` `handle_event` | none |
| SQL uses bound parameters only | `event_app.py`, `app/persistence.py` `SQLiteEventStore` | none |
| The UI shows API answers with `textContent`, never as HTML | `web/index.html` | none |
| Browser telemetry sends page views, web vitals and the error type. No error messages, form data or request bodies | `web/rum-source.js` | none |
| Logs carry the event id and the request line, not the body or headers | `event_app.py`, `sdk/otel_app/bootstrap.py` `JsonFormatter` | none |
| The API token and the backend credential come from Kubernetes secrets, not the manifest | `infra/kubernetes/event-platform.yaml` (`event-secrets`, `otel-backend`) | none |
| The container runs as user 65532, not root, and copies only the files it needs | `Dockerfile` | none |
| Docker Compose publishes the Collector ports on `127.0.0.1` only | `docker-compose.yml` | none |
| The Collector accepts browser telemetry from `http://localhost:8000` only (CORS) and caps its memory | `collector/otel-collector.yaml`, `collector/local.yaml` | none |
| `.env` and local state (`*.db`, `terraform.tfstate*`) stay out of Git; `.env` also stays out of the image build | `.gitignore`, `.dockerignore` | none |

## What is checked on every change

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every push and pull request:

| Check | Tool | Fails the run when |
|---|---|---|
| Python compiles | `py_compile` | a syntax error |
| Unit tests | `unittest` | any failing test |
| Terraform format | `terraform fmt -check` | unformatted files |
| Image builds | `docker build` | the build breaks |

None of these is a security scan.

## What is not covered yet

- Auth is off when `EVENT_API_TOKEN` is unset. Docker Compose does not set it and publishes port 8000 on every interface.
- One shared token, compared with `!=`, not in constant time. No users, roles or tenants: any token holder can
  read any stored result by its idempotency key. The identity-aware ingress and tenant checks that
  [`docs/PRODUCTION-READINESS.md`](docs/PRODUCTION-READINESS.md) asks for are not in this repository.
- The Collector's OTLP receivers listen on `0.0.0.0` with no authentication in every config, and
  `infra/terraform/main.tf` publishes ports 4317 and 4318 on the host. Anything that reaches them can send
  telemetry, which is forwarded with the backend credential. The authenticated `/otel/v1/traces` route is not built.
- No TLS in the app or between the app and the Collector. No Ingress manifest is included.
- No rate limiting.
- Incoming trace context is trusted, so a caller can pick its trace id and force sampling.
- Spans carry the event name and budget from the request. ADR-002 bans attendee PII in telemetry, but no
  Collector processor filters or redacts attributes.
- The UI is served without security headers or a Content-Security-Policy.
- The Kubernetes manifest sets no `securityContext`, no resource limits and no NetworkPolicy.
- The Collector image is `latest` in Compose, Kubernetes and Terraform. Base images are pinned by tag, not digest.
- Python dependencies are lower bounds only (`sdk/pyproject.toml`) and the browser build has no lock file.
- CI has no pip-audit, npm audit, Bandit, gitleaks, Trivy or CodeQL. Actions are pinned by tag, not commit SHA,
  and the workflow does not set `permissions`.
- The Postgres store and the durable queue are stubs (`app/persistence.py`). Backups, encryption at rest and
  least-privilege database credentials are not built.
- No test covers the auth check, the body limit or input validation.
