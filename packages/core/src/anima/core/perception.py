"""Limited perception: the only view of the world a character receives.

Objective facts are filtered by audience, location, attention, focus, and
fatigue. Observations carry provenance but never carry hidden facts, audience
metadata, or an omitted-item count.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from math import isfinite
from typing import Any

from .events import SimTime
from .state import CharacterState
from .values import freeze_value
from .world import WorldFact, WorldState


@dataclass(frozen=True, slots=True)
class Observation:
    """A single perceivable item, already filtered for the viewer."""

    subject: str
    text: str
    source_ids: tuple[str, ...]
    certainty: float
    at: SimTime
    data: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.subject.strip():
            raise ValueError("observation subject is required")
        if not self.text.strip():
            raise ValueError("observation text is required")
        if isinstance(self.source_ids, (str, bytes)):
            raise TypeError("observation source_ids must be a sequence, not a string")
        if isinstance(self.source_ids, (set, frozenset)):
            source_ids = tuple(sorted(self.source_ids))
        else:
            source_ids = tuple(self.source_ids)
        object.__setattr__(self, "source_ids", source_ids)
        if not source_ids or any(not source_id.strip() for source_id in source_ids):
            raise ValueError("observation source_ids are required")
        if not isfinite(self.certainty) or not 0.0 <= self.certainty <= 1.0:
            raise ValueError("observation certainty must be in [0, 1]")
        if not isinstance(self.data, Mapping):
            raise TypeError("observation data must be a mapping")

        frozen_data = freeze_value(self.data)
        if not isinstance(frozen_data, Mapping):
            raise TypeError("observation data must remain a mapping")
        object.__setattr__(self, "data", frozen_data)


@dataclass(frozen=True, slots=True)
class Perception:
    """The deterministic, sanitized view given to a character."""

    viewer: str
    at: SimTime
    observations: tuple[Observation, ...] = ()

    def __post_init__(self) -> None:
        if not self.viewer.strip():
            raise ValueError("perception viewer is required")
        object.__setattr__(self, "observations", tuple(self.observations))

    def render(self) -> str:
        """Render visible observations only; no hidden metadata is included."""
        return "\n".join(
            f"[{_escape_line(observation.subject)}] {_escape_line(observation.text)} "
            f"(certainty={observation.certainty:.2f})"
            for observation in self.observations
        )

    def to_payload(self) -> Mapping[str, Any]:
        payload = {
            "viewer": self.viewer,
            "at": self.at.seconds,
            "observations": [
                {
                    "subject": observation.subject,
                    "text": observation.text,
                    "source_ids": list(observation.source_ids),
                    "certainty": observation.certainty,
                    "at": observation.at.seconds,
                    "data": observation.data,
                }
                for observation in self.observations
            ],
        }
        frozen = freeze_value(payload)
        if not isinstance(frozen, Mapping):
            raise TypeError("perception payload must remain a mapping")
        return frozen


def perceive(
    world: WorldState,
    viewer: str,
    *,
    now: SimTime,
    state: CharacterState | None = None,
    viewer_location: str | None = None,
    focus: Iterable[str] = (),
) -> Perception:
    """Build a deterministic, filtered view of ``world`` for ``viewer``."""
    if not viewer.strip():
        raise ValueError("viewer is required")
    if isinstance(focus, (str, bytes)):
        raise TypeError("focus must be an iterable of subjects, not a string")

    focused = frozenset(focus)
    observations: list[Observation] = []

    for fact in world.ordered_facts():
        if fact.at > now:
            continue
        if fact.audience == "engine":
            continue

        direct = isinstance(fact.audience, frozenset)
        if direct:
            if viewer not in fact.audience:
                continue
        elif fact.location is not None and fact.location != viewer_location:
            continue

        attention = state.attention if state is not None else {}
        if not direct and attention.get(fact.subject) == 0.0 and fact.subject not in focused:
            continue

        certainty = 1.0
        if not direct and state is not None:
            if fact.subject not in focused:
                certainty -= 0.30 * state.body.fatigue
            weight = attention.get(fact.subject)
            if weight is not None:
                certainty = min(certainty, 0.5 + 0.5 * weight)

        observations.append(
            Observation(
                subject=fact.subject,
                text=fact.text,
                source_ids=(fact.id,),
                certainty=min(1.0, max(0.0, certainty)),
                at=now,
                data=_fact_data(fact),
            )
        )

    observations.sort(
        key=lambda observation: (observation.subject, observation.text, observation.source_ids)
    )
    return Perception(viewer=viewer, at=now, observations=tuple(observations))


def _escape_line(value: str) -> str:
    """Keep one observation on one line and prevent bracket spoofing."""
    escaped = value.replace("\\", "\\\\")
    for character, replacement in (
        ("\r", "\\r"),
        ("\n", "\\n"),
        ("\t", "\\t"),
        ("\v", "\\v"),
        ("\f", "\\f"),
        ("\x1c", "\\x1c"),
        ("\x1d", "\\x1d"),
        ("\x1e", "\\x1e"),
        ("\x85", "\\x85"),
        ("\u2028", "\\u2028"),
        ("\u2029", "\\u2029"),
        ("[", "\\["),
        ("]", "\\]"),
    ):
        escaped = escaped.replace(character, replacement)
    return escaped


def _fact_data(fact: WorldFact) -> Mapping[str, Any]:
    value = fact.value
    if value is None:
        return {}
    if isinstance(value, Mapping):
        return value
    return {"value": value}
