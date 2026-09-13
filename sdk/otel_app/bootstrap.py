import logging
import os
import json
from datetime import datetime, timezone
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.trace.sampling import ParentBased, TraceIdRatioBased
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter as GrpcExporter
from opentelemetry.instrumentation.logging import LoggingInstrumentor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter

class JsonFormatter(logging.Formatter):
    def format(self, record):
        context = trace.get_current_span().get_span_context()
        return json.dumps({
            "time": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname, "logger": record.name,
            "message": record.getMessage(),
            "service.name": os.getenv("OTEL_SERVICE_NAME", "event-management-orchestrator"),
            "trace_id": format(context.trace_id, "032x"),
            "span_id": format(context.span_id, "016x"),
        })

def configure(service_name: str | None = None) -> trace.Tracer:
    name = service_name or os.getenv("OTEL_SERVICE_NAME", "python-service")
    resource = Resource.create({
        "service.name": name,
        "service.version": os.getenv("OTEL_SERVICE_VERSION", "unknown"),
        "deployment.environment.name": os.getenv("OTEL_ENVIRONMENT", "unknown"),
    })
    ratio = float(os.getenv("OTEL_TRACES_SAMPLER_ARG", "1.0"))
    provider = TracerProvider(resource=resource, sampler=ParentBased(TraceIdRatioBased(ratio)))
    provider.add_span_processor(BatchSpanProcessor(GrpcExporter()))
    trace.set_tracer_provider(provider)
    metric_reader = PeriodicExportingMetricReader(OTLPMetricExporter(), export_interval_millis=10000)
    from opentelemetry import metrics
    metrics.set_meter_provider(MeterProvider(resource=resource, metric_readers=[metric_reader]))
    LoggingInstrumentor().instrument(set_logging_format=False)
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format='{"time":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","message":"%(message)s","trace_id":"%(otelTraceID)s","span_id":"%(otelSpanID)s"}')
    for handler in logging.getLogger().handlers:
        handler.setFormatter(JsonFormatter())
    return trace.get_tracer(name)
