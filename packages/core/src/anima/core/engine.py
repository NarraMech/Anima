"""Minimal M1 runtime: limited perception, memory, actions, and state writes.

The mind sees only a ``MindContext`` (perception, own state, retrieved memory,
working context). It never receives objective world state, the event log, the
coordinator audit, or the memory store. The resolver is the only world reader.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from .actions import (
    ActionIntent,
    ActionResolution,
    ActionStatus,
    Resolver,
    ScheduledAction,
)
from .clock import SimClock
from .drivers import ManualClockDriver, WallClockDriver
from .events import Event, EventKind, SimTime
from .memory import (
    DEFAULT_MEMORY_HALF_LIFE_SECONDS,
    DEFAULT_WORKING_CONTEXT_ITEMS,
    InMemoryMemoryStore,
    MemoryHit,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    assemble_working_context,
)
from .perception import Perception, perceive
from .state import (
    CharacterState,
    StateChange,
    StateCoordinator,
    StateSuggestion,
    body_drift,
)
from .values import freeze_value
from .world import WorldDelta, WorldFact, WorldState, apply_delta

PERCEPTION_MEMORY_SIGNIFICANCE = 0.3
ACTION_FEEDBACK_SIGNIFICANCE = 0.6


@dataclass(frozen=True, slots=True)
class MindContext:
    """The only context a mind receives; no objective world or engine audit."""

    viewer: str
    now: SimTime
    perception: Perception
    state: CharacterState
    memories: tuple[MemoryHit, ...]
    working: tuple[MemoryHit, ...]

    def __post_init__(self) -> None:
        if not self.viewer.strip():
            raise ValueError("mind viewer is required")
        if self.viewer != self.perception.viewer:
            raise ValueError("mind viewer must match perception viewer")
        object.__setattr__(self, "memories", tuple(self.memories))
        object.__setattr__(self, "working", tuple(self.working))

    def to_payload(self) -> Mapping[str, Any]:
        payload = {
            "viewer": self.viewer,
            "now": self.now.seconds,
            "perception": self.perception.to_payload(),
            "state": self.state.to_payload(),
            "memories": [_hit_payload(hit) for hit in self.memories],
            "working": [_hit_payload(hit) for hit in self.working],
        }
        frozen = freeze_value(payload)
        if not isinstance(frozen, Mapping):
            raise TypeError("mind context payload must remain a mapping")
        return frozen


Mind = Callable[[MindContext], ActionIntent | None]


@dataclass(frozen=True, slots=True)
class TurnResult:
    """Actor-safe summary of one turn; never contains engine-only reasons."""

    perception: Perception
    memories: tuple[MemoryHit, ...]
    working: tuple[MemoryHit, ...]
    intent: ActionIntent | None
    status: ActionStatus | None
    feedback: str | None
    event_id: str | None


class Runtime:
    """Compose clock, world, state coordinator, memory, mind, and resolver."""

    def __init__(
        self,
        *,
        mind: Mind,
        resolve: Resolver,
        character_id: str = "character",
        world: WorldState | None = None,
        state: CharacterState | None = None,
        clock: SimClock | None = None,
        driver: ManualClockDriver | WallClockDriver | None = None,
        memory: InMemoryMemoryStore | None = None,
        location: str | None = None,
    ) -> None:
        if not character_id.strip():
            raise ValueError("character_id is required")
        if driver is not None and clock is not None and driver.clock is not clock:
            raise ValueError("driver and clock must use the same SimClock")

        self._mind = mind
        self._resolve = resolve
        self._character_id = character_id
        self._clock = driver.clock if driver is not None else (clock or SimClock())
        self._driver = driver or ManualClockDriver(self._clock)
        self._world = world if world is not None else WorldState()
        self._coordinator = StateCoordinator(state)
        self._memory = memory or InMemoryMemoryStore()
        self._location = location
        self._events: list[Event] = []
        self._pending_actions: dict[str, tuple[ScheduledAction, ActionResolution]] = {}
        self._action_ids: set[str] = set()
        self._explicit_event_ids: set[str] = set()
        self._used_ids: set[str] = set()
        self._id_counter = 0

    @property
    def clock(self) -> SimClock:
        return self._clock

    @property
    def world(self) -> WorldState:
        return self._world

    @property
    def state(self) -> CharacterState:
        return self._coordinator.state

    @property
    def events(self) -> tuple[Event, ...]:
        return tuple(self._events)

    @property
    def audit(self) -> tuple[StateChange, ...]:
        return self._coordinator.audit

    @property
    def memory(self) -> InMemoryMemoryStore:
        return self._memory

    @property
    def coordinator(self) -> StateCoordinator:
        return self._coordinator

    def _next_id(self, prefix: str) -> str:
        while True:
            self._id_counter += 1
            candidate = f"{prefix}-{self._id_counter}"
            if candidate not in self._used_ids and candidate not in self._action_ids:
                self._used_ids.add(candidate)
                return candidate

    def receive_user_message(
        self,
        *,
        sender: str,
        recipient: str,
        text: str,
        location: str | None = None,
        at: SimTime | None = None,
        event_id: str | None = None,
    ) -> Event:
        """Record user text as testimony addressed to the recipient."""
        if not sender.strip():
            raise ValueError("sender is required")
        if not recipient.strip():
            raise ValueError("recipient is required")
        if not text.strip():
            raise ValueError("message text is required")

        message_at = at if at is not None else self._clock.now
        if message_at > self._clock.now:
            raise ValueError("future messages are not accepted")
        message_location = location if location is not None else self._location
        if event_id is not None:
            if not event_id.strip():
                raise ValueError("message event id cannot be blank")
            if event_id in self._used_ids:
                raise ValueError(f"duplicate event id: {event_id}")
            message_id = event_id
            self._explicit_event_ids.add(event_id)
            self._used_ids.add(event_id)
        else:
            message_id = self._next_id("user")
        fact_id = f"message:{message_id}"

        fact = WorldFact(
            id=fact_id,
            subject=f"message:{sender}",
            text=text,
            value={"sender": sender, "recipient": recipient},
            audience=frozenset({recipient}),
            location=message_location,
            at=message_at,
        )
        self._world = apply_delta(
            self._world,
            WorldDelta(changes={fact_id: fact}),
        )

        event = Event(
            kind=EventKind.USER_MESSAGE,
            at=message_at,
            source=f"user:{sender}",
            payload={
                "sender": sender,
                "recipient": recipient,
                "text": text,
                "location": message_location,
            },
            actor=sender,
            id=message_id,
        )
        self._events.append(event)
        return event

    def run_turn(
        self,
        *,
        focus: Iterable[str] = (),
        viewer_location: str | None = None,
    ) -> TurnResult:
        self.dispatch_due()
        now = self._clock.now
        location = self._location if viewer_location is None else viewer_location
        perception = perceive(
            self._world,
            self._character_id,
            now=now,
            state=self._coordinator.state,
            viewer_location=location,
            focus=focus,
        )
        cue = perception.render()
        memories = self._memory.query(
            MemoryQuery(text=cue, now=now, limit=DEFAULT_WORKING_CONTEXT_ITEMS)
        )
        working = assemble_working_context(self._memory, now=now, cue=cue)

        context = MindContext(
            viewer=self._character_id,
            now=now,
            perception=perception,
            state=self._coordinator.state,
            memories=memories,
            working=working,
        )
        intent = self._mind(context)

        if intent is not None:
            if intent.at != now:
                raise ValueError("action intent time must equal current simulated time")
            if intent.actor != self._character_id:
                raise ValueError("action actor must match the runtime character")
            if (
                intent.id in self._pending_actions
                or intent.id in self._action_ids
                or intent.id in self._explicit_event_ids
            ):
                raise ValueError(f"duplicate action id: {intent.id}")

            resolution = self._resolve(intent, self._world, perception)
            actual_completion = self._driver.current_time()

            self._action_ids.add(intent.id)
            self._used_ids.add(intent.id)
            self._remember_perception(perception)
            self._events.append(
                Event(
                    kind=EventKind.ACTION_INTENT,
                    at=now,
                    source="mind",
                    payload={
                        "action_id": intent.id,
                        "description": intent.description,
                        "target": intent.target,
                        "expected_duration_seconds": intent.expected_duration_seconds,
                    },
                    actor=intent.actor,
                    caused_by=intent.id,
                    id=self._next_id("intent"),
                )
            )

            if resolution.status is ActionStatus.ACCEPTED:
                duration = max(intent.expected_duration_seconds, resolution.duration_seconds)
                action = ScheduledAction(
                    actor=intent.actor,
                    description=intent.description,
                    started_at=now,
                    expected_completion_at=now + duration,
                    id=intent.id,
                )
                result = action.result_event(
                    actual_completion=actual_completion,
                    payload={
                        "status": resolution.status.value,
                        "feedback": resolution.feedback,
                    },
                    event_id=self._next_id("result"),
                )
                self._pending_actions[action.id] = (action, resolution)
                self._clock.schedule_at(result.at, result)
                return TurnResult(
                    perception=perception,
                    memories=memories,
                    working=working,
                    intent=intent,
                    status=resolution.status,
                    feedback=resolution.feedback,
                    event_id=result.id,
                )

            result = Event(
                kind=EventKind.ACTION_RESULT,
                at=actual_completion,
                source="action",
                payload={
                    "status": resolution.status.value,
                    "feedback": resolution.feedback,
                },
                actor=intent.actor,
                caused_by=intent.id,
                id=self._next_id("result"),
            )
            self._events.append(result)
            self._remember_action_feedback(
                intent.id,
                intent.actor,
                resolution.feedback,
                actual_completion,
                result.id,
            )
            return TurnResult(
                perception=perception,
                memories=memories,
                working=working,
                intent=intent,
                status=resolution.status,
                feedback=resolution.feedback,
                event_id=result.id,
            )

        self._remember_perception(perception)
        return TurnResult(
            perception=perception,
            memories=memories,
            working=working,
            intent=None,
            status=None,
            feedback=None,
            event_id=None,
        )

    def advance(self, seconds: int, *, reason: str = "advance") -> tuple[Event, ...]:
        if not isinstance(self._driver, ManualClockDriver):
            raise TypeError("advance() requires a manual clock driver; use tick()")

        before = len(self._events)
        previous = self._clock.now
        due = self._driver.advance(seconds, reason=reason)
        self._advance_with_due(due, previous, self._clock.now)
        return tuple(self._events[before:])

    def tick(self) -> tuple[Event, ...]:
        if not isinstance(self._driver, WallClockDriver):
            raise TypeError("tick() requires a wall-clock driver; use advance()")

        before = len(self._events)
        previous = self._clock.now
        due = self._driver.tick()
        self._advance_with_due(due, previous, self._clock.now)
        return tuple(self._events[before:])

    def dispatch_due(self) -> tuple[Event, ...]:
        before = len(self._events)
        grouped = _group_by_at(self._clock.due_events())
        for seconds, events in grouped.items():
            self._process_event_group(events, SimTime(seconds))
        self._commit_pending(self._clock.now)
        return tuple(self._events[before:])

    def apply_world_delta(
        self,
        delta: WorldDelta,
        *,
        at: SimTime | None = None,
        source: str = "world",
    ) -> WorldState:
        if not source.strip():
            raise ValueError("world delta source is required")

        when = at if at is not None else self._clock.now
        future_facts = [
            fact_id
            for fact_id, fact in delta.changes.items()
            if fact is not None and fact.at > when
        ]
        if future_facts:
            raise ValueError(f"future world facts are not accepted: {sorted(future_facts)}")

        changed_ids: list[str] = []
        for fact_id in sorted(delta.changes):
            before = self._world.fact(fact_id)
            after = delta.changes[fact_id]
            if after is None:
                if before is not None:
                    changed_ids.append(fact_id)
            elif after != before:
                changed_ids.append(fact_id)

        if not changed_ids:
            return self._world

        new_world = apply_delta(self._world, delta)
        event = Event(
            kind=EventKind.WORLD_EVENT,
            at=when,
            source=source,
            payload={"changed": changed_ids},
            id=self._next_id("world"),
        )
        self._world = new_world
        self._events.append(event)
        return new_world

    def _advance_with_due(
        self,
        due: list[Event],
        previous: SimTime,
        target: SimTime,
    ) -> None:
        grouped = _group_by_at(due)
        pending_points = {
            suggestion.at.seconds
            for suggestion in self._coordinator.pending_suggestions
            if previous.seconds <= suggestion.at.seconds <= target.seconds
        }
        points = sorted(set(grouped) | pending_points | {previous.seconds, target.seconds})
        current = previous.seconds

        for point in points:
            if point < current:
                continue
            at = SimTime(point)
            self._apply_drift(SimTime(current), at)
            events = grouped.get(point, [])
            if events:
                self._process_event_group(events, at)
            else:
                self._commit_pending(at)
            current = point

    def _apply_drift(self, start: SimTime, end: SimTime) -> None:
        if end.seconds <= start.seconds:
            return
        drift = body_drift(self._coordinator.state.body, end.seconds - start.seconds)
        if not drift.body:
            return

        paths = sorted({path for path, _value in drift.flatten()})
        self._events.append(
            Event(
                kind=EventKind.STATE_SUGGESTION,
                at=end,
                source="state",
                payload={"source": "body", "confidence": 1.0, "paths": paths},
                id=self._next_id("suggestion"),
            )
        )
        changes = self._coordinator.apply_baseline(
            drift,
            end,
            source="body",
            reason="time_drift",
        )
        self._append_state_changes(changes)

    def _process_event_group(self, events: list[Event], at: SimTime) -> None:
        suggestions: list[StateSuggestion] = []

        for event in events:
            self._events.append(event)
            if event.kind is not EventKind.ACTION_RESULT:
                continue

            pending = self._pending_actions.pop(event.caused_by or "", None)
            if pending is None:
                continue

            action, resolution = pending
            if not resolution.world_delta.is_empty():
                self.apply_world_delta(
                    resolution.world_delta,
                    at=event.at,
                    source="action",
                )
            if resolution.state_delta is not None:
                suggestions.append(
                    StateSuggestion(
                        source=f"action:{action.id}",
                        reason=resolution.reason or f"action {action.id}",
                        confidence=resolution.confidence,
                        at=event.at,
                        delta=resolution.state_delta,
                        caused_by=action.id,
                    )
                )
            self._remember_action_feedback(
                action.id,
                action.actor,
                resolution.feedback,
                event.at,
                event.id,
            )

        if suggestions:
            for suggestion in suggestions:
                self._coordinator.submit(suggestion)
                paths = sorted({path for path, _value in suggestion.delta.flatten()})
                self._events.append(
                    Event(
                        kind=EventKind.STATE_SUGGESTION,
                        at=at,
                        source="state",
                        payload={
                            "source": suggestion.source,
                            "confidence": suggestion.confidence,
                            "paths": paths,
                        },
                        caused_by=suggestion.caused_by,
                        id=self._next_id("suggestion"),
                    )
                )

        self._commit_pending(at)

    def _commit_pending(self, at: SimTime) -> None:
        before = len(self._coordinator.audit)
        self._coordinator.commit(at)
        self._append_state_changes(self._coordinator.audit[before:])

    def _append_state_changes(self, changes: tuple[StateChange, ...]) -> None:
        for change in changes:
            self._events.append(
                Event(
                    kind=EventKind.STATE_CHANGE,
                    at=change.at,
                    source="state",
                    payload={
                        "path": change.path,
                        "old": change.old,
                        "new": change.new,
                        "source": change.source,
                        "confidence": change.confidence,
                    },
                    caused_by=change.caused_by,
                    id=self._next_id("change"),
                )
            )

    def _remember_perception(self, perception: Perception) -> None:
        if not perception.observations:
            return
        source_ids = tuple(
            sorted(
                source_id
                for observation in perception.observations
                for source_id in observation.source_ids
            )
        )
        memory_id = f"perception:{perception.viewer}:{perception.at.seconds}:{','.join(source_ids)}"
        self._memory.add(
            MemoryRecord(
                id=memory_id,
                kind=MemoryKind.EVENT,
                content=perception.render(),
                at=perception.at,
                source_ids=source_ids,
                significance=PERCEPTION_MEMORY_SIGNIFICANCE,
                half_life_seconds=DEFAULT_MEMORY_HALF_LIFE_SECONDS,
                tags=("perception",),
            )
        )

    def _remember_action_feedback(
        self,
        action_id: str,
        actor: str,
        feedback: str,
        at: SimTime,
        event_id: str,
    ) -> None:
        if not feedback.strip():
            return
        self._memory.add(
            MemoryRecord(
                id=f"action:{action_id}",
                kind=MemoryKind.EVENT,
                content=feedback,
                at=at,
                participants=(actor,),
                source_ids=(event_id,),
                significance=ACTION_FEEDBACK_SIGNIFICANCE,
                half_life_seconds=DEFAULT_MEMORY_HALF_LIFE_SECONDS,
                tags=("action",),
            )
        )


def _group_by_at(events: list[Event]) -> dict[int, list[Event]]:
    grouped: dict[int, list[Event]] = {}
    for event in events:
        grouped.setdefault(event.at.seconds, []).append(event)
    return grouped


def _hit_payload(hit: MemoryHit) -> Mapping[str, Any]:
    return {
        "id": hit.record.id,
        "kind": hit.record.kind.value,
        "content": hit.record.content,
        "at": hit.record.at.seconds,
        "source_ids": list(hit.record.source_ids),
        "interpretation": hit.record.interpretation,
        "confidence": hit.record.confidence,
        "score": hit.score,
        "strength": hit.strength,
    }
