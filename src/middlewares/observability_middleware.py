import re
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from src.middlewares.exception_handler import create_problem_response
from src.observability.correlation import correlation_id, trace_id
from src.observability.logger import logger
from src.observability.metrics import observe_http_request


_CORRELATION_ID = re.compile(r"[A-Za-z0-9._-]{1,128}\Z")
_TRACE_ID = re.compile(r"[0-9a-fA-F]{32}\Z")


def _request_header(scope: Scope, name: bytes) -> str | None:
    for header_name, value in scope.get("headers", []):
        if header_name.lower() == name:
            return value.decode("latin-1")
    return None


def _route_template(scope: Scope) -> str:
    route = scope.get("route")
    path = getattr(route, "path", None)
    return path if isinstance(path, str) else "<unmatched>"


class ObservabilityMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        requested_correlation_id = _request_header(
            scope,
            b"x-correlation-id"
        )
        requested_trace_id = _request_header(scope, b"x-trace-id")
        cid = (
            requested_correlation_id
            if requested_correlation_id
            and _CORRELATION_ID.fullmatch(requested_correlation_id)
            else str(uuid.uuid4())
        )
        tid = (
            requested_trace_id.lower()
            if requested_trace_id
            and _TRACE_ID.fullmatch(requested_trace_id)
            and requested_trace_id != "0" * 32
            else uuid.uuid4().hex
        )
        correlation_token = correlation_id.set(cid)
        trace_token = trace_id.set(tid)
        started_at = time.perf_counter()
        status_code = 500
        response_started = False
        is_metrics_request = scope.get("path") == "/metrics"

        async def send_with_trace_headers(message: Message) -> None:
            nonlocal response_started, status_code
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                response_headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() not in (
                        b"x-correlation-id",
                        b"x-trace-id"
                    )
                ]
                response_headers.extend((
                    (b"x-correlation-id", cid.encode("ascii")),
                    (b"x-trace-id", tid.encode("ascii"))
                ))
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            try:
                await self.app(scope, receive, send_with_trace_headers)
            except Exception as error:
                self._record_request(
                    scope,
                    status_code=500,
                    duration_seconds=time.perf_counter() - started_at,
                    error=error,
                    record_metrics=not is_metrics_request
                )
                if response_started:
                    raise
                response = create_problem_response(
                    status_code=500,
                    problem_type="urn:os-api:problem:internal-error",
                    title="Erro interno",
                    detail="Ocorreu um erro interno ao processar a solicitação.",
                    instance=scope.get("path", "/")
                )
                await response(scope, receive, send_with_trace_headers)
            else:
                if not is_metrics_request:
                    self._record_request(
                        scope,
                        status_code=status_code,
                        duration_seconds=time.perf_counter() - started_at
                    )
        finally:
            trace_id.reset(trace_token)
            correlation_id.reset(correlation_token)

    @staticmethod
    def _record_request(
        scope: Scope,
        status_code: int,
        duration_seconds: float,
        error: Exception | None = None,
        record_metrics: bool = True
    ) -> None:
        method = scope.get("method", "UNKNOWN")
        route = _route_template(scope)
        if record_metrics:
            observe_http_request(
                method,
                route,
                status_code,
                duration_seconds
            )
        fields = {
            "http_method": method,
            "http_route": route,
            "http_status_code": status_code,
            "duration_ms": round(duration_seconds * 1000, 3)
        }
        if error is not None:
            fields["exception_type"] = type(error).__name__
            logger.exception("http_request_failed", extra=fields)
        else:
            log = logger.error if status_code >= 500 else (
                logger.warning if status_code >= 400 else logger.info
            )
            message = (
                "http_request_failed"
                if status_code >= 500
                else "http_request"
            )
            log(message, extra=fields)
