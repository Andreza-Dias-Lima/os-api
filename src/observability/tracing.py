import atexit
from collections.abc import Mapping
from typing import Any

from opentelemetry import propagate, trace
from opentelemetry.baggage.propagation import W3CBaggagePropagator
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter
)
from opentelemetry.propagators.composite import CompositePropagator
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace.propagation.tracecontext import (
    TraceContextTextMapPropagator
)
from sqlalchemy.engine import Engine

from src.core.config import settings


_tracer_provider: TracerProvider | None = None
_instrumented_engines: set[int] = set()


def configure_tracing(service_name: str) -> TracerProvider:
    global _tracer_provider

    if _tracer_provider is not None:
        return _tracer_provider

    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name})
    )
    endpoint = settings.otel_exporter_otlp_endpoint
    if endpoint:
        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
        )

    trace.set_tracer_provider(provider)
    propagate.set_global_textmap(
        CompositePropagator(
            [
                TraceContextTextMapPropagator(),
                W3CBaggagePropagator()
            ]
        )
    )
    _tracer_provider = provider
    atexit.register(provider.shutdown)
    return provider


def instrument_sqlalchemy(engine: Engine) -> None:
    engine_id = id(engine)
    if engine_id in _instrumented_engines:
        return

    from opentelemetry.instrumentation.sqlalchemy import (
        SQLAlchemyInstrumentor
    )

    SQLAlchemyInstrumentor().instrument(
        engine=engine,
        tracer_provider=trace.get_tracer_provider()
    )
    _instrumented_engines.add(engine_id)


def inject_trace_context() -> dict[str, str]:
    carrier: dict[str, str] = {}
    propagate.inject(carrier)
    return carrier


def extract_trace_context(
    payload: Mapping[str, Any] | None = None
) -> Context:
    if payload is None:
        return propagate.extract({})

    carrier = payload.get("trace_context")
    if not isinstance(carrier, dict):
        return propagate.extract({})

    valid_carrier = {
        key: value
        for key, value in carrier.items()
        if isinstance(key, str) and isinstance(value, str)
    }
    return propagate.extract(valid_carrier)
