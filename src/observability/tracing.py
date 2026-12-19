from __future__ import annotations

import logging

from opentelemetry import trace
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from src.config import settings

logger = logging.getLogger(__name__)

_tracer_provider: TracerProvider | None = None


def setup_tracing(app) -> None:
    """Wire OpenTelemetry tracing per spec 6.3: request -> retrieval -> embedding ->
    LLM -> response spans, exported to an OTLP collector when configured."""
    global _tracer_provider

    resource = Resource.create({SERVICE_NAME: settings.OTEL_SERVICE_NAME})
    provider = TracerProvider(resource=resource)

    if settings.OTEL_EXPORTER_OTLP_ENDPOINT:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        exporter = OTLPSpanExporter(endpoint=settings.OTEL_EXPORTER_OTLP_ENDPOINT)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        logger.info("OTel tracing exporting to %s", settings.OTEL_EXPORTER_OTLP_ENDPOINT)
    else:
        logger.info("OTEL_EXPORTER_OTLP_ENDPOINT not set, spans created but not exported")

    trace.set_tracer_provider(provider)
    _tracer_provider = provider

    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    FastAPIInstrumentor.instrument_app(app, tracer_provider=provider)


def get_tracer(name: str = "ai_tutor"):
    return trace.get_tracer(name)
