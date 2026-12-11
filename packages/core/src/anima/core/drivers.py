"""Clock drivers.

A driver is the only component that moves :class:`SimClock`.

- :class:`WallClockDriver` maps simulated time 1:1 to wall time. It never sleeps
  or blocks; the application event loop decides how often to call ``tick``.
- :class:`ManualClockDriver` advances time explicitly for tests and debugging.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from .clock import SimClock
from .events import Event, SimTime


class WallClockDriver:
    """Drive a simulated clock at 1:1 with a wall clock."""

    def __init__(
        self,
        clock: SimClock,
        *,
        now: Callable[[], float] = time.monotonic,
        reason: str = "wall",
    ) -> None:
        if not reason.strip():
            raise ValueError("driver reason is required")

        self._clock = clock
        self._now = now
        self._reason = reason
        self._wall_start = now()
        self._last_wall = self._wall_start
        self._sim_start = clock.now.seconds

    @property
    def clock(self) -> SimClock:
        return self._clock

    def current_time(self) -> SimTime:
        """Project current wall time without advancing or draining events."""
        wall_now = self._now()
        if wall_now < self._last_wall:
            raise ValueError("wall clock moved backwards")
        self._last_wall = wall_now
        return SimTime(self._sim_start + int(max(0.0, wall_now - self._wall_start)))

    def tick(self) -> list[Event]:
        """Advance to current wall time and return newly due events."""
        wall_now = self._now()
        if wall_now < self._last_wall:
            raise ValueError("wall clock moved backwards")
        self._last_wall = wall_now

        target_seconds = self._sim_start + int(wall_now - self._wall_start)
        delta = target_seconds - self._clock.now.seconds
        if delta > 0:
            self._clock.advance(delta, self._reason)

        return self._clock.due_events()


class ManualClockDriver:
    """Advance a simulated clock explicitly; intended for tests and debugging."""

    def __init__(self, clock: SimClock, *, reason: str = "manual") -> None:
        if not reason.strip():
            raise ValueError("driver reason is required")

        self._clock = clock
        self._reason = reason

    @property
    def clock(self) -> SimClock:
        return self._clock

    def current_time(self) -> SimTime:
        """Return the current simulated time without advancing."""
        return self._clock.now

    def advance(self, seconds: int, *, reason: str | None = None) -> list[Event]:
        """Advance by ``seconds`` and return newly due events."""
        self._clock.advance(seconds, reason or self._reason)
        return self._clock.due_events()
