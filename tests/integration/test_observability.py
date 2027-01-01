import asyncio
import json
import logging
import re

from fastapi.testclient import TestClient
from starlette.requests import Request
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.api.dependencies import get_database_health_check
from src.middlewares.exception_handler import http_exception
from src.main import app
from src.observability.logger import JsonLogFormatter


def test_request_propagates_ids_and_writes_structured_log(client, caplog):
    correlation = "integration-observability-01"
    trace = "abcdef1234567890abcdef1234567890"
    caplog.set_level(logging.INFO, logger="os-api")

    response = client.get(
        "/health",
        headers={
            "X-Correlation-Id": correlation,
            "X-Trace-Id": trace
        }
    )

    assert response.status_code == 200
    assert response.headers["X-Correlation-Id"] == correlation
    assert response.headers["X-Trace-Id"] == trace
    record = next(
        item for item in caplog.records
        if item.getMessage() == "http_request"
        and getattr(item, "correlation_id", None) == correlation
    )
    structured = json.loads(JsonLogFormatter().format(record))
    assert structured["trace_id"] == trace
    assert structured["method"] == "GET"
    assert structured["route"] == "/health"
    assert structured["status_code"] == 200
    assert isinstance(structured["duration_ms"], float)


def test_invalid_or_missing_ids_are_replaced_with_valid_ids(client):
    response = client.get(
        "/health",
        headers={
            "X-Correlation-Id": "invalid value",
            "X-Trace-Id": "not-a-trace"
        }
    )

    assert response.status_code == 200
    assert re.fullmatch(
        r"[0-9a-f-]{36}",
        response.headers["X-Correlation-Id"]
    )
    assert re.fullmatch(r"[0-9a-f]{32}", response.headers["X-Trace-Id"])


def test_w3c_trace_id_is_written_to_structured_logs(client, caplog):
    trace = "abcdef1234567890abcdef1234567890"
    span = "1234567890abcdef"
    caplog.set_level(logging.INFO, logger="os-api")

    response = client.get(
        "/health",
        headers={
            "traceparent": f"00-{trace}-{span}-01"
        }
    )

    assert response.status_code == 200
    record = next(
        item for item in caplog.records
        if item.getMessage() == "http_request"
        and getattr(item, "otel_trace_id", None)
    )
    structured = json.loads(JsonLogFormatter().format(record))
    assert structured["otel_trace_id"] == trace
    assert structured["otel_span_id"] != ""


def test_exception_handler_accepts_nonstandard_http_status():
    request = Request({
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/custom-error",
        "raw_path": b"/custom-error",
        "query_string": b"",
        "headers": [],
        "server": ("testserver", 80),
        "client": ("testclient", 1)
    })

    response = asyncio.run(
        http_exception(
            request,
            StarletteHTTPException(status_code=599, detail="Custom status")
        )
    )

    assert response.status_code == 599
    assert json.loads(response.body)["type"] == (
        "urn:os-api:problem:http-599"
    )


def test_metrics_export_route_counts_and_histogram(client):
    response = client.get("/health")
    assert response.status_code == 200

    metrics_response = client.get("/metrics")
    metrics = metrics_response.text

    assert metrics_response.status_code == 200
    assert metrics_response.headers["content-type"].startswith(
        "text/plain; version="
    )
    assert re.search(
        r'os_api_http_requests_total\{method="GET",route="/health",'
        r'status="200"\} [1-9][0-9]*',
        metrics
    )
    assert re.search(
        r'os_api_http_request_duration_seconds_bucket\{'
        r'(?=[^}]*route="/health")(?=[^}]*le="\+Inf")[^}]*\}',
        metrics
    )
    assert 'route="/metrics"' not in metrics


def test_unhandled_database_error_is_generic_logged_and_counted(
    monkeypatch,
    caplog
):
    class UnavailableDatabaseHealthCheck:
        def check(self):
            raise RuntimeError("simulated database outage")

    monkeypatch.setitem(
        app.dependency_overrides,
        get_database_health_check,
        UnavailableDatabaseHealthCheck
    )
    caplog.set_level(logging.ERROR, logger="os-api")
    correlation = "integration-db-failure"
    trace = "1234567890abcdef1234567890abcdef"

    with TestClient(app) as client:
        response = client.get(
            "/db-check",
            headers={
                "X-Correlation-Id": correlation,
                "X-Trace-Id": trace
            }
        )
        metrics = client.get("/metrics").text

    assert response.status_code == 500
    assert response.headers["content-type"].startswith(
        "application/problem+json"
    )
    assert response.json()["type"] == "urn:os-api:problem:internal-error"
    assert response.json()["status"] == 500
    assert "simulated database outage" not in response.text
    assert response.headers["X-Correlation-Id"] == correlation
    assert response.headers["X-Trace-Id"] == trace
    assert (
        'os_api_http_requests_total{method="GET",route="/db-check",'
        'status="500"}'
    ) in metrics

    record = next(
        item for item in caplog.records
        if item.getMessage() == "http_request_failed"
        and getattr(item, "correlation_id", None) == correlation
    )
    structured = json.loads(JsonLogFormatter().format(record))
    assert structured["trace_id"] == trace
    assert structured["status_code"] == 500
    assert structured["exception_type"] == "RuntimeError"
