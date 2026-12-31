import json
import logging
from datetime import UTC, datetime

from src.observability.correlation import correlation_id, trace_id


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id.get()
        record.trace_id = trace_id.get()
        return True


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                UTC
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", ""),
            "trace_id": getattr(record, "trace_id", "")
        }
        field_names = {
            "http_method": "method",
            "http_route": "route",
            "http_status_code": "status_code",
            "duration_ms": "duration_ms",
            "exception_type": "exception_type",
            "event_id": "event_id",
            "attempt_count": "attempt_count",
            "outbox_status": "outbox_status",
            "error_type": "error_type",
            "operation": "operation"
        }
        for record_name, output_name in field_names.items():
            if hasattr(record, record_name):
                payload[output_name] = getattr(record, record_name)
        if record.exc_info:
            payload["exception_type"] = record.exc_info[0].__name__
        return json.dumps(payload, ensure_ascii=False)


logger = logging.getLogger("os-api")

if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    handler.addFilter(RequestContextFilter())
    logger.addHandler(handler)

logger.setLevel(logging.INFO)