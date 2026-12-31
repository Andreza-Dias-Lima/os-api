import re
from datetime import UTC, datetime, timedelta

from src.observability.metrics import record_outbox_queue, render_metrics


def test_outbox_queue_snapshot_is_exposed_as_prometheus_metrics():
    now = datetime(2026, 12, 30, 12, 0, 0, tzinfo=UTC)
    record_outbox_queue(
        {"PENDING": 2, "RETRY_WAIT": 1},
        now - timedelta(seconds=120),
        now
    )

    content, _ = render_metrics()
    metrics = content.decode()

    assert 'os_api_outbox_events{status="PENDING"} 2.0' in metrics
    assert 'os_api_outbox_events{status="RETRY_WAIT"} 1.0' in metrics
    assert re.search(
        r"os_api_outbox_oldest_pending_age_seconds 120(?:\.0)?",
        metrics
    )
