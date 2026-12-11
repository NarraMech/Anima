"""Neutral events and simulated time.

Adapters translate external protocols into :class:`Event` instances and back.
Nothing here reads the wall clock or depends on a specific IM/LLM protocol.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import uuid4

from .values import freeze_value


@dataclass(frozen=True, slots=True, order=True)
class SimTime:
    """A point on the simulated clock, in whole seconds."""

    seconds: int = 0

    def __post_init__(self) -> None:
        if isinstance(self.seconds, bool) or not isinstance(self.seconds, int):
            raise TypeError("simulated time must be an integer number of seconds")
        if self.seconds < 0:
            raise ValueError("simulated time cannot be negative")

    @classmethod
    def from_minutes(cls, minutes: float) -> SimTime:
        return cls(round(minutes * 60))

    @classmethod
    def from_hours(cls, hours: float) -> SimTime:
        return cls(round(hours * 3600))

    def __add__(self, seconds: int) -> SimTime:
        return SimTime(self.seconds + seconds)

    def __sub__(self, other: SimTime) -> int:
        return self.seconds - other.seconds

    @property
    def minutes(self) -> float:
        return self.seconds / 60

    @property
    def hours(self) -> float:
        return self.seconds / 3600


class EventKind(StrEnum):
    """Neutral event categories understood by the core engine."""

    USER_MESSAGE = "user_message"
    WORLD_EVENT = "world_event"
    ACTION_INTENT = "action_intent"
    ACTION_RESULT = "action_result"
    PERCEPTION = "perception"
    STATE_SUGGESTION = "state_suggestion"
    STATE_CHANGE = "state_change"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class Event:
    """A neutral event; adapters own protocol-specific translation."""

    kind: EventKind
    at: SimTime
    source: str
    payload: Mapping[str, Any] = field(default_factory=dict)
    actor: str | None = None
    caused_by: str | None = None
    id: str = field(default_factory=lambda: uuid4().hex)

    def __post_init__(self) -> None:
        if not isinstance(self.kind, EventKind):
            raise TypeError("event kind must be an EventKind")
        if not isinstance(self.at, SimTime):
            raise TypeError("event time must be a SimTime")
        if not self.source.strip():
            raise ValueError("event source is required")
        if not self.id.strip():
            raise ValueError("event id is required")
        frozen_payload = freeze_value(self.payload)
        if not isinstance(frozen_payload, Mapping):
            raise TypeError("event payload must be a mapping")
        object.__setattr__(self, "payload", frozen_payload)
