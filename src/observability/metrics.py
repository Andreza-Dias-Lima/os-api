import time
from datetime import datetime

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
    start_http_server
)


_HTTP_BUCKETS = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1,
    2.5,
    5,
    10
)
_OUTBOX_STATUSES = (
    "PENDING",
    "PROCESSING",
    "RETRY_WAIT",
    "PUBLISHED",
    "DEAD_LETTER"
)

HTTP_REQUESTS = Counter(
    "os_api_http_requests",
    "Total HTTP requests handled.",
    ("method", "route", "status")
)
HTTP_REQUEST_DURATION = Histogram(
    "os_api_http_request_duration_seconds",
    "HTTP request duration.",
    ("method", "route", "status"),
    buckets=_HTTP_BUCKETS
)

OUTBOX_EVENTS = Gauge(
    "os_api_outbox_events",
    "Current Outbox events by status.",
    ("status",)
)
OUTBOX_OLDEST_PENDING_AGE = Gauge(
    "os_api_outbox_oldest_pending_age_seconds",
    "Age of the oldest unpublished Outbox event."
)
OUTBOX_PUBLISH_OUTCOMES = Counter(
    "os_api_outbox_publish_outcomes",
    "Outbox publish outcomes.",
    ("event_type", "outcome")
)
OUTBOX_PUBLISH_FAILURES = Counter(
    "os_api_outbox_publish_failures",
    "Outbox publish failures.",
    ("event_type", "error_type")
)
OUTBOX_EXPIRED_LEASES = Counter(
    "os_api_outbox_expired_leases",
    "Expired Outbox processing leases recovered by a worker."
)
OUTBOX_DEAD_LETTERED = Counter(
    "os_api_outbox_dead_lettered",
    "Outbox events moved to the dead-letter queue."
)
OUTBOX_EVENT_PROCESSING_DURATION = Histogram(
    "os_api_outbox_event_processing_seconds",
    "Time spent publishing and confirming an Outbox event.",
    ("event_type",)
)
OUTBOX_WORKER_LAST_HEARTBEAT = Gauge(
    "os_api_outbox_worker_last_heartbeat_timestamp_seconds",
    "Unix timestamp of the worker's last completed poll."
)
OUTBOX_WORKER_ITERATIONS = Counter(
    "os_api_outbox_worker_iterations",
    "Outbox worker poll results.",
    ("outcome",)
)
EVENT_CONSUMER_DUPLICATES = Counter(
    "os_api_event_consumer_duplicates",
    "Duplicate events skipped by the consumer."
)


def observe_http_request(
    method: str,
    route: str,
    status_code: int,
    duration_seconds: float
) -> None:
    labels = (method, route, str(status_code))
    HTTP_REQUESTS.labels(*labels).inc()
    HTTP_REQUEST_DURATION.labels(*labels).observe(duration_seconds)


def record_outbox_queue(
    counts_by_status: dict[str, int],
    oldest_pending_at: datetime | None,
    now: datetime
) -> None:
    for status in _OUTBOX_STATUSES:
        OUTBOX_EVENTS.labels(status=status).set(counts_by_status.get(status, 0))

    if oldest_pending_at is None:
        OUTBOX_OLDEST_PENDING_AGE.set(0)
        return

    if oldest_pending_at.tzinfo is None and now.tzinfo is not None:
        oldest_pending_at = oldest_pending_at.replace(tzinfo=now.tzinfo)
    elif oldest_pending_at.tzinfo is not None and now.tzinfo is None:
        now = now.replace(tzinfo=oldest_pending_at.tzinfo)
    age_seconds = max(0, (now - oldest_pending_at).total_seconds())
    OUTBOX_OLDEST_PENDING_AGE.set(age_seconds)


def record_outbox_publish_outcome(event_type: str, outcome: str) -> None:
    OUTBOX_PUBLISH_OUTCOMES.labels(event_type, outcome).inc()


def record_outbox_publish_failure(event_type: str, error_type: str) -> None:
    OUTBOX_PUBLISH_FAILURES.labels(event_type, error_type).inc()


def record_expired_leases(count: int) -> None:
    if count:
        OUTBOX_EXPIRED_LEASES.inc(count)


def record_dead_lettered(count: int = 1) -> None:
    if count:
        OUTBOX_DEAD_LETTERED.inc(count)


def observe_outbox_event_processing(
    event_type: str,
    duration_seconds: float
) -> None:
    OUTBOX_EVENT_PROCESSING_DURATION.labels(event_type).observe(
        duration_seconds
    )


def record_worker_heartbeat() -> None:
    OUTBOX_WORKER_LAST_HEARTBEAT.set(time.time())


def record_worker_iteration(outcome: str) -> None:
    OUTBOX_WORKER_ITERATIONS.labels(outcome).inc()


def record_duplicate_event() -> None:
    EVENT_CONSUMER_DUPLICATES.inc()


def render_metrics() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


def start_worker_metrics_server(port: int) -> None:
    start_http_server(port, addr="0.0.0.0")
