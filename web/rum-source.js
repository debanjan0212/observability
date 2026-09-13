import { WebTracerProvider, BatchSpanProcessor } from '@opentelemetry/sdk-trace-web';
import { resourceFromAttributes } from '@opentelemetry/resources';
import { OTLPTraceExporter } from '@opentelemetry/exporter-trace-otlp-http';
import { registerInstrumentations } from '@opentelemetry/instrumentation';
import { FetchInstrumentation } from '@opentelemetry/instrumentation-fetch';
import { onCLS, onINP, onLCP } from 'web-vitals';

const endpoint = location.hostname === 'localhost'
  ? 'http://localhost:4318/v1/traces' : `${location.origin}/otel/v1/traces`;
const provider = new WebTracerProvider({
  resource: resourceFromAttributes({'service.name': 'event-management-browser'}),
  spanProcessors: [new BatchSpanProcessor(new OTLPTraceExporter({url: endpoint}))],
});
provider.register();
registerInstrumentations({instrumentations: [new FetchInstrumentation({
  propagateTraceHeaderCorsUrls: [new RegExp(`^${location.origin}/events$`)],
  ignoreUrls: [/\/v1\/traces$/],
})]});
const tracer = provider.getTracer('event-rum');
const view = tracer.startSpan('browser.page_view');
view.end();
for (const observe of [onCLS, onINP, onLCP]) observe(metric => {
  const span = tracer.startSpan('browser.web_vital');
  span.setAttributes({'web_vital.name': metric.name, 'web_vital.value': metric.value,
    'web_vital.rating': metric.rating});
  span.end();
});
for (const name of ['error', 'unhandledrejection']) window.addEventListener(name, () => {
  const span = tracer.startSpan('browser.error');
  span.setAttribute('error.type', name);
  span.setStatus({code: 2});
  span.end();
});
document.addEventListener('visibilitychange', () => {
  if (document.visibilityState === 'hidden') void provider.forceFlush();
});
