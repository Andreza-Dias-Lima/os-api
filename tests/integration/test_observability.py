import json
import logging
import re

from fastapi.testclient import TestClient

from src.api.dependencies import get_database_health_check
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


def test_metrics_export_route_counts_and_histogram(client):
    response = client.get("/health")
    assert response.status_code == 200

    metrics_response = client.get("/metrics")
    metrics = metrics_response.text

    assert metrics_response.status_code == 200
    assert metrics_response.headers["content-type"].startswith(
        "text/plain; version=0.0.4"
    )
    assert re.search(
        r'os_api_http_requests_total\{method="GET",route="/health",'
        r'status="200"\} [1-9][0-9]*',
        metrics
    )
    assert (
        'os_api_http_request_duration_seconds_bucket'
        '{method="GET",route="/health",status="200",le="+Inf"}'
    ) in metrics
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
    assert response.text == "Internal Server Error"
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
