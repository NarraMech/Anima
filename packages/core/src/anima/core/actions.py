"""Actions, adjudication results, and expected completion times.

In normal mode wall time is authoritative. An action does not advance the
simulated clock; it declares how long it is expected to take. The result event
is emitted at ``max(expected completion, actual completion)``: an action can
finish neither before its narrative duration nor before the computation that
produces the result.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from typing import Any
from uuid import uuid4

from .events import Event, EventKind, SimTime
from .perception import Perception
from .state import StateDelta
from .world import WorldDelta, WorldState


class ActionStatus(StrEnum):
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CLARIFICATION = "clarification"


def _validate_duration_seconds(value: int, label: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{label} must be an integer number of seconds")
    if value < 0:
        raise ValueError(f"{label} cannot be negative")


@dataclass(frozen=True, slots=True)
class ActionIntent:
    """A character's proposed action; M1 does not parse natural language."""

    actor: str
    description: str
    at: SimTime
    target: str | None = None
    expected_duration_seconds: int = 0
    id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        if not self.actor.strip():
            raise ValueError("action actor is required")
        if not self.description.strip():
            raise ValueError("action description is required")
        if not self.id.strip():
            raise ValueError("action id is required")
        if self.target is not None and not self.target.strip():
            raise ValueError("action target cannot be blank")
        _validate_duration_seconds(
            self.expected_duration_seconds,
            "expected_duration_seconds",
        )


@dataclass(frozen=True, slots=True)
class ActionResolution:
    """The world's adjudication of one intent.

    ``feedback`` is actor-safe and may become an event or memory. ``reason`` is
    engine-side audit text and must never be given to the character.
    """

    status: ActionStatus
    feedback: str
    reason: str = ""
    duration_seconds: int = 0
    world_delta: WorldDelta = field(default_factory=WorldDelta)
    state_delta: StateDelta | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not isinstance(self.status, ActionStatus):
            raise TypeError("status must be an ActionStatus")
        object.__setattr__(self, "reason", self.reason.strip())
        _validate_duration_seconds(self.duration_seconds, "duration_seconds")
        if not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("resolution confidence must be in [0, 1]")

        if self.status is not ActionStatus.ACCEPTED:
            if not self.feedback.strip():
                raise ValueError("rejected or clarified actions require feedback")
            if not self.world_delta.is_empty() or self.state_delta is not None:
                raise ValueError("only accepted actions may carry deltas")


Resolver = Callable[[ActionIntent, WorldState, Perception], ActionResolution]


@dataclass(frozen=True, slots=True)
class ScheduledAction:
    """An accepted action with a start time and expected completion time."""

    actor: str
    description: str
    started_at: SimTime
    expected_completion_at: SimTime
    id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        if not self.actor.strip():
            raise ValueError("action actor is required")
        if not self.description.strip():
            raise ValueError("action description is required")
        if not self.id.strip():
            raise ValueError("action id is required")
        if self.expected_completion_at < self.started_at:
            raise ValueError("expected completion cannot precede start")

    @property
    def expected_duration_seconds(self) -> int:
        return self.expected_completion_at.seconds - self.started_at.seconds

    def completion_at(self, actual_completion: SimTime) -> SimTime:
        """Return ``max(expected, actual)`` for a completed computation."""
        if actual_completion < self.started_at:
            raise ValueError("actual completion cannot precede start")
        return max(self.expected_completion_at, actual_completion)

    def result_event(
        self,
        actual_completion: SimTime,
        *,
        payload: Mapping[str, Any] | None = None,
        source: str = "action",
        event_id: str | None = None,
    ) -> Event:
        """Build the result event at the effective completion time."""
        effective_completion = self.completion_at(actual_completion)
        result_payload: dict[str, Any] = {
            "action": self.description,
            "expected_completion_at": self.expected_completion_at.seconds,
            "actual_completion_at": actual_completion.seconds,
        }
        if payload:
            result_payload.update(payload)
        if event_id is not None and not event_id.strip():
            raise ValueError("event id cannot be blank")

        return Event(
            kind=EventKind.ACTION_RESULT,
            at=effective_completion,
            source=source,
            payload=result_payload,
            actor=self.actor,
            caused_by=self.id,
            id=event_id or uuid4().hex,
        )
