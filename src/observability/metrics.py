from collections import Counter, defaultdict
from threading import Lock


class HttpMetrics:
    _BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10)

    def __init__(self):
        self._lock = Lock()
        self._request_counts: Counter[tuple[str, str, int]] = Counter()
        self._duration_buckets: dict[
            tuple[str, str, int], list[int]
        ] = defaultdict(lambda: [0] * len(self._BUCKETS))
        self._duration_sums: Counter[tuple[str, str, int]] = Counter()

    def observe(
        self,
        method: str,
        route: str,
        status_code: int,
        duration_seconds: float
    ) -> None:
        labels = (method, route, status_code)
        with self._lock:
            self._request_counts[labels] += 1
            self._duration_sums[labels] += duration_seconds
            for index, bound in enumerate(self._BUCKETS):
                if duration_seconds <= bound:
                    self._duration_buckets[labels][index] += 1

    def render(self) -> str:
        with self._lock:
            requests = sorted(self._request_counts.items())
            durations = {
                labels: (
                    list(self._duration_buckets[labels]),
                    self._duration_sums[labels],
                    count
                )
                for labels, count in requests
            }

        lines = [
            "# HELP os_api_http_requests_total Total HTTP requests handled.",
            "# TYPE os_api_http_requests_total counter"
        ]
        for (method, route, status), count in requests:
            labels = self._format_labels(method, route, status)
            lines.append(f"os_api_http_requests_total{labels} {count}")

        lines.extend((
            "# HELP os_api_http_request_duration_seconds HTTP request duration.",
            "# TYPE os_api_http_request_duration_seconds histogram"
        ))
        for (method, route, status), (buckets, total, count) in durations.items():
            for index, bound in enumerate(self._BUCKETS):
                labels = self._format_labels(
                    method,
                    route,
                    status,
                    str(bound)
                )
                lines.append(
                    f"os_api_http_request_duration_seconds_bucket"
                    f"{labels} {buckets[index]}"
                )
            labels = self._format_labels(method, route, status, "+Inf")
            lines.append(
                f"os_api_http_request_duration_seconds_bucket{labels} {count}"
            )
            labels = self._format_labels(method, route, status)
            lines.append(
                f"os_api_http_request_duration_seconds_sum"
                f"{labels} {total:.9g}"
            )
            lines.append(
                f"os_api_http_request_duration_seconds_count"
                f"{labels} {count}"
            )
        return "\n".join(lines) + "\n"

    @staticmethod
    def _format_labels(
        method: str,
        route: str,
        status_code: int,
        upper_bound: str | None = None
    ) -> str:
        escaped_route = (
            route.replace("\\", "\\\\")
            .replace("\n", "\\n")
            .replace('"', '\\"')
        )
        labels = (
            f'method="{method}",route="{escaped_route}",'
            f'status="{status_code}"'
        )
        if upper_bound is not None:
            labels += f',le="{upper_bound}"'
        return "{" + labels + "}"


http_metrics = HttpMetrics()
