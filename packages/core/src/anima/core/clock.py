"""Monotonic simulated-time coordinate.

In normal operation a driver maps it 1:1 to wall time; actions schedule
completion events instead of advancing it. Manual advance, pause, rate changes
and jumps are debugging tools. This class never reads the wall clock itself.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, replace

from .events import Event, SimTime


@dataclass(frozen=True, slots=True)
class ClockTick:
    """A recorded advance of simulated time."""

    start: SimTime
    end: SimTime
    reason: str

    @property
    def elapsed_seconds(self) -> int:
        return self.end.seconds - self.start.seconds


class SimClock:
    """A monotonic simulated-time coordinate.

    Normal mode is driven 1:1 by wall time. Manual advance is for drivers,
    tests, and debugging.
    """

    def __init__(self, start: SimTime | None = None) -> None:
        self._now = start or SimTime()
        self._scheduled: list[tuple[int, int, Event]] = []
        self._sequence = 0
        self._ticks: list[ClockTick] = []

    @property
    def now(self) -> SimTime:
        return self._now

    @property
    def ticks(self) -> tuple[ClockTick, ...]:
        return tuple(self._ticks)

    def advance(self, seconds: int, reason: str) -> SimTime:
        """Advance simulated time and record why it moved."""
        if seconds <= 0:
            raise ValueError("advance requires a positive number of seconds")
        if not reason.strip():
            raise ValueError("advance requires a reason")

        start = self._now
        self._now = SimTime(self._now.seconds + seconds)
        self._ticks.append(ClockTick(start=start, end=self._now, reason=reason))
        return self._now

    def schedule(self, delay_seconds: int, event: Event) -> Event:
        """Schedule an event relative to now; returns the anchored event."""
        if delay_seconds < 0:
            raise ValueError("cannot schedule an event in the past")
        return self.schedule_at(SimTime(self._now.seconds + delay_seconds), event)

    def schedule_at(self, at: SimTime, event: Event) -> Event:
        """Schedule an event at an absolute simulated time."""
        if at.seconds < self._now.seconds:
            raise ValueError("cannot schedule an event in the past")

        anchored = replace(event, at=at)
        heapq.heappush(self._scheduled, (at.seconds, self._sequence, anchored))
        self._sequence += 1
        return anchored

    def due_events(self) -> list[Event]:
        """Remove and return events due at or before now, in time order."""
        due: list[Event] = []
        while self._scheduled and self._scheduled[0][0] <= self._now.seconds:
            _, _, event = heapq.heappop(self._scheduled)
            due.append(event)
        return due

    def pending(self) -> tuple[Event, ...]:
        """Return scheduled events without removing them."""
        return tuple(event for _, _, event in sorted(self._scheduled))
