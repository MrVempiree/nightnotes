"""Login rate limiting for nightnotes.

Guards the password-guessing surface: after ``MAX_ATTEMPTS`` failed logins
for one key (a username) inside ``WINDOW_SECONDS``, further attempts get a
429 until ``LOCKOUT_SECONDS`` have passed since the last failure. A
successful login clears the key. The limiter is in-memory and per-process
— it stops online guessing against a running server, it is not a
distributed abuse control, and the README says so.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 600
LOCKOUT_SECONDS = 600


@dataclass
class _KeyState:
    failures: list[float] = field(default_factory=list)
    locked_until: float = 0.0


class LoginRateLimiter:
    """Small in-memory failed-login limiter with an injectable clock."""

    def __init__(
        self,
        max_attempts: int = MAX_ATTEMPTS,
        window_seconds: int = WINDOW_SECONDS,
        lockout_seconds: int = LOCKOUT_SECONDS,
        clock=None,
    ) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.lockout_seconds = lockout_seconds
        self._clock = clock or time.monotonic
        self._keys: dict[str, _KeyState] = {}

    def _now(self) -> float:
        return float(self._clock())

    def _state(self, key: str) -> _KeyState:
        return self._keys.setdefault(key, _KeyState())

    def is_locked(self, key: str) -> bool:
        return self._now() < self._state(key).locked_until

    def retry_after_seconds(self, key: str) -> int:
        remaining = self._state(key).locked_until - self._now()
        return max(0, int(remaining) + 1) if remaining > 0 else 0

    def record_failure(self, key: str) -> None:
        now = self._now()
        state = self._state(key)
        state.failures = [t for t in state.failures if now - t < self.window_seconds]
        state.failures.append(now)
        if len(state.failures) >= self.max_attempts:
            state.locked_until = now + self.lockout_seconds

    def record_success(self, key: str) -> None:
        self._keys.pop(key, None)
