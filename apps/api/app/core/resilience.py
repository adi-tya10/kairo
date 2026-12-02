"""
KAIRO Resilience Utilities (Circuit Breaker & Bounded Retry Helpers).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class CircuitBreaker:
    """Lightweight thread-safe-friendly fail-fast circuit breaker for external services."""

    name: str
    failure_threshold: int = 5
    recovery_timeout_seconds: float = 30.0
    _failures: int = field(default=0, init=False)
    _opened_at: float | None = field(default=None, init=False)

    def allow_request(self) -> bool:
        if self._opened_at is None:
            return True
        if (time.monotonic() - self._opened_at) >= self.recovery_timeout_seconds:
            # Half-open trial allowed
            self._opened_at = None
            self._failures = 0
            return True
        return False

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._opened_at = time.monotonic()
