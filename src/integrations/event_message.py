from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OutboxMessage:
    id: str
    event_type: str
    payload: dict
    attempt_count: int
    processing_token: str
    created_at: datetime
