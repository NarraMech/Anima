"""Objective world facts and pure world-state transitions.

The world owns factual state. Perception is a separate, filtered view; nothing
in this module knows about a character's subjective perception or memory.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Literal

from .events import SimTime
from .values import freeze_value

Audience = Literal["public", "engine"] | frozenset[str]


@dataclass(frozen=True, slots=True)
class WorldFact:
    """One objective fact in the world.

    ``audience`` controls who may perceive it:
    - ``"public"``: visible in the same location, or globally when location is None;
    - ``"engine"``: never perceivable, for adjudication/audit only;
    - ``frozenset[str]``: directly addressed to exactly those viewers.
    """

    id: str
    subject: str
    text: str
    value: object = None
    audience: Audience = "public"
    location: str | None = None
    at: SimTime = field(default_factory=SimTime)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("world fact id is required")
        if not self.subject.strip():
            raise ValueError("world fact subject is required")
        if not self.text.strip():
            raise ValueError("world fact text is required")

        if isinstance(self.audience, str):
            if self.audience not in {"public", "engine"}:
                raise ValueError("audience must be 'public', 'engine', or a frozenset")
        elif isinstance(self.audience, frozenset):
            if any(not isinstance(viewer, str) or not viewer.strip() for viewer in self.audience):
                raise ValueError("audience viewers must be non-empty strings")
        else:
            raise TypeError("audience must be 'public', 'engine', or a frozenset")

        if self.location is not None and not self.location.strip():
            raise ValueError("location cannot be blank")

        object.__setattr__(self, "value", freeze_value(self.value))


@dataclass(frozen=True, slots=True)
class WorldState:
    """An immutable snapshot of objective facts."""

    facts: Mapping[str, WorldFact] = field(default_factory=dict)
    version: int = 0

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.facts))
        for fact_id, fact in frozen.items():
            if fact_id != fact.id:
                raise ValueError("world fact key must match fact.id")
        object.__setattr__(self, "facts", frozen)
        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise TypeError("world version must be an integer")
        if self.version < 0:
            raise ValueError("world version cannot be negative")

    def fact(self, fact_id: str) -> WorldFact | None:
        return self.facts.get(fact_id)

    def ordered_facts(self) -> tuple[WorldFact, ...]:
        return tuple(self.facts[fact_id] for fact_id in sorted(self.facts))


@dataclass(frozen=True, slots=True)
class WorldDelta:
    """A set of world-fact upserts and removals."""

    changes: Mapping[str, WorldFact | None] = field(default_factory=dict)

    def __post_init__(self) -> None:
        frozen = MappingProxyType(dict(self.changes))
        for fact_id, fact in frozen.items():
            if not fact_id.strip():
                raise ValueError("world delta keys must be non-empty")
            if fact is not None and fact.id != fact_id:
                raise ValueError("world delta key must match fact.id")
        object.__setattr__(self, "changes", frozen)

    def is_empty(self) -> bool:
        return not self.changes


def apply_delta(state: WorldState, delta: WorldDelta) -> WorldState:
    """Apply a delta purely; bump version once iff facts actually changed."""
    if delta.is_empty():
        return state

    facts = dict(state.facts)
    changed = False

    for fact_id in sorted(delta.changes):
        new_fact = delta.changes[fact_id]
        old_fact = facts.get(fact_id)
        if new_fact is None:
            if old_fact is not None:
                del facts[fact_id]
                changed = True
        elif new_fact != old_fact:
            facts[fact_id] = new_fact
            changed = True

    if not changed:
        return state
    return WorldState(facts=facts, version=state.version + 1)
