"""Core domain primitives shared by the engine and its adapters."""

from .actions import (
    ActionIntent,
    ActionResolution,
    ActionStatus,
    Resolver,
    ScheduledAction,
)
from .clock import ClockTick, SimClock
from .drivers import ManualClockDriver, WallClockDriver
from .engine import Mind, MindContext, Runtime, TurnResult
from .events import Event, EventKind, SimTime
from .memory import (
    InMemoryMemoryStore,
    MemoryHit,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    assemble_working_context,
    lexical_score,
    strength_at,
)
from .perception import Observation, Perception, perceive
from .state import (
    BodyState,
    CharacterState,
    StateChange,
    StateCoordinator,
    StateDelta,
    StateSuggestion,
    body_drift,
)
from .values import freeze_value
from .world import Audience, WorldDelta, WorldFact, WorldState, apply_delta

__all__ = [
    "ActionIntent",
    "ActionResolution",
    "ActionStatus",
    "Audience",
    "BodyState",
    "CharacterState",
    "ClockTick",
    "Event",
    "EventKind",
    "InMemoryMemoryStore",
    "ManualClockDriver",
    "MemoryHit",
    "MemoryKind",
    "MemoryQuery",
    "MemoryRecord",
    "Mind",
    "MindContext",
    "Observation",
    "Perception",
    "Resolver",
    "Runtime",
    "ScheduledAction",
    "SimClock",
    "SimTime",
    "StateChange",
    "StateCoordinator",
    "StateDelta",
    "StateSuggestion",
    "TurnResult",
    "WallClockDriver",
    "WorldDelta",
    "WorldFact",
    "WorldState",
    "apply_delta",
    "assemble_working_context",
    "body_drift",
    "freeze_value",
    "lexical_score",
    "perceive",
    "strength_at",
]
