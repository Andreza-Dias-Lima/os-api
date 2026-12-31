from typing import Protocol


class DatabaseHealthCheck(Protocol):
    def check(self) -> int | None:
        ...
