# Cost Model

There is no single price for this platform. The monthly bill is driven by runtime, model usage, telemetry volume, and retention. The implementation runs locally at no cloud cost; production estimates should be calculated with the provider's current pricing calculator.

## Formula

```text
monthly cost = compute
              + database/storage
              + load balancer/egress
              + model inference
              + telemetry ingestion
              + telemetry retention
              + managed queue/secrets/domain
```

## Planning scenarios

| Scenario | Workload assumption | Typical architecture | Planning range |
|---|---|---|---:|
| Local development | Docker Compose, debug exporter, no hosted model | Laptop | $0 plus developer machine |
| Small proof of concept | 1-2 containers, managed database, low traffic, sampled telemetry | Managed container + Collector sidecar | $25-$150/month plus model usage |
| Production small | 2 app replicas, gateway/sidecar Collector, backups, 1-5M spans/month | Managed containers + managed DB | $150-$800/month plus model and observability backend |
| Production growth | Multiple replicas, HA database/queue, gateway Collectors, longer retention | Kubernetes or managed containers | $800+/month; capacity model required |

These are budgeting ranges, not quotes. The largest variable is usually LLM token usage and observability ingestion/retention, not the Python container.

## Example variable estimate

For a rough estimate, define:

```text
events_per_month = 10,000
agent_calls_per_event = 9
input_tokens_per_call = 1,000
output_tokens_per_call = 500
```

Then:

```text
input_tokens = events_per_month * agent_calls_per_event * input_tokens_per_call
output_tokens = events_per_month * agent_calls_per_event * output_tokens_per_call
model_cost = input_tokens / 1,000,000 * input_price
           + output_tokens / 1,000,000 * output_price
```

Use the selected model provider's current input/output rates. Deterministic local agents in this repository have zero model cost.

## Telemetry estimation

```text
monthly telemetry bytes = requests * spans/request * average span bytes
telemetry cost = ingested GB * ingestion price
               + retained GB-month * retention price
```

Reduce cost with parent-based sampling, tail sampling at the gateway, bounded attributes, low-cardinality labels, shorter debug retention, and separate production/error sampling policies. Never sample away all failed or high-latency traces.

## Controls

- Set per-tenant and per-user quotas for model calls.
- Cache stable planning results where correctness permits.
- Use deterministic agents for validation and routing; reserve LLM calls for ambiguous tasks.
- Cap prompt and output tokens.
- Monitor `event_agent_duration_ms`, agent errors, token usage, Collector queue depth, and telemetry ingestion.
- Add budget alerts before enabling paid model or hosted observability providers.
