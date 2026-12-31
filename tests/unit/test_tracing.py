from opentelemetry import trace
from opentelemetry.trace import (
    NonRecordingSpan,
    SpanContext,
    TraceFlags,
    TraceState
)

from src.observability.tracing import (
    extract_trace_context,
    inject_trace_context
)


def test_w3c_trace_context_survives_outbox_payload_round_trip():
    expected_trace_id = 0x1234567890ABCDEF1234567890ABCDEF
    expected_span_id = 0x1234567890ABCDEF
    span_context = SpanContext(
        trace_id=expected_trace_id,
        span_id=expected_span_id,
        is_remote=False,
        trace_flags=TraceFlags(TraceFlags.SAMPLED),
        trace_state=TraceState()
    )

    with trace.use_span(
        NonRecordingSpan(span_context),
        end_on_exit=False
    ):
        carrier = inject_trace_context()

    extracted_context = extract_trace_context({"trace_context": carrier})
    extracted_span_context = trace.get_current_span(
        extracted_context
    ).get_span_context()

    assert carrier["traceparent"].endswith(
        f"-{expected_trace_id:032x}-{expected_span_id:016x}-01"
    )
    assert extracted_span_context.trace_id == expected_trace_id
    assert extracted_span_context.span_id == expected_span_id
