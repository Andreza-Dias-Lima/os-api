from contextvars import ContextVar

correlation_id: ContextVar[str] = ContextVar(
    "correlation_id",
    default=""
)

trace_id: ContextVar[str] = ContextVar(
    "trace_id",
    default=""
)