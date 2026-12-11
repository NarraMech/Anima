"""Layered memory with lazy, SimTime-anchored decay.

One immutable record envelope covers five separately addressable kinds. Decay is
computed on read; nothing mutates a record during retrieval. Records are not
keyed by user: participants and scenes are narrative context, not partitions.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from math import isfinite
from typing import Any

from .events import SimTime
from .values import freeze_value


class MemoryKind(StrEnum):
    EVENT = "event"
    FACT = "fact"
    METHOD = "method"
    EXPRESSION = "expression"
    WORKING_CONTEXT = "working_context"


DEFAULT_MEMORY_HALF_LIFE_SECONDS = 86400.0
DEFAULT_MEMORY_SIGNIFICANCE = 0.5
DEFAULT_WORKING_CONTEXT_ITEMS = 8


def _normalize_sequence(value: object, label: str) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)):
        raise TypeError(f"{label} must be a sequence, not a string")
    if isinstance(value, (set, frozenset)):
        return tuple(sorted(value))
    return tuple(value)  # type: ignore[arg-type]


@dataclass(frozen=True, slots=True)
class MemoryRecord:
    """One memory record, independent of the kind-specific interpretation."""

    id: str
    kind: MemoryKind
    content: str
    at: SimTime
    participants: tuple[str, ...] = ()
    scene: str | None = None
    goal: str | None = None
    result: str | None = None
    significance: float = DEFAULT_MEMORY_SIGNIFICANCE
    half_life_seconds: float | None = DEFAULT_MEMORY_HALF_LIFE_SECONDS
    last_reinforced_at: SimTime | None = None
    expires_at: SimTime | None = None
    source_ids: tuple[str, ...] = ()
    interpretation: str | None = None
    confidence: float = 1.0
    tags: tuple[str, ...] = ()
    data: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ValueError("memory id is required")
        if not isinstance(self.kind, MemoryKind):
            raise TypeError("memory kind must be a MemoryKind")
        if not self.content.strip():
            raise ValueError("memory content is required")

        object.__setattr__(
            self, "participants", _normalize_sequence(self.participants, "participants")
        )
        object.__setattr__(self, "source_ids", _normalize_sequence(self.source_ids, "source_ids"))
        object.__setattr__(self, "tags", _normalize_sequence(self.tags, "tags"))

        for label, values in (
            ("participants", self.participants),
            ("source_ids", self.source_ids),
            ("tags", self.tags),
        ):
            if any(not value.strip() for value in values):
                raise ValueError(f"{label} cannot contain blank strings")

        for label, value in (
            ("scene", self.scene),
            ("goal", self.goal),
            ("result", self.result),
            ("interpretation", self.interpretation),
        ):
            if value is not None and not value.strip():
                raise ValueError(f"{label} cannot be blank")

        if not isfinite(self.significance) or not 0.0 <= self.significance <= 1.0:
            raise ValueError("significance must be in [0, 1]")
        if not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be in [0, 1]")
        if self.half_life_seconds is not None and (
            not isfinite(self.half_life_seconds) or self.half_life_seconds <= 0.0
        ):
            raise ValueError("half-life must be positive or None")
        if self.last_reinforced_at is not None and self.last_reinforced_at < self.at:
            raise ValueError("reinforcement cannot precede record time")
        if self.expires_at is not None and self.expires_at < self.at:
            raise ValueError("expiry cannot precede record time")
        if (
            self.last_reinforced_at is not None
            and self.expires_at is not None
            and self.last_reinforced_at >= self.expires_at
        ):
            raise ValueError("reinforcement must precede expiry")
        if not isinstance(self.data, Mapping):
            raise TypeError("memory data must be a mapping")

        frozen_data = freeze_value(self.data)
        if not isinstance(frozen_data, Mapping):
            raise TypeError("memory data must remain a mapping")
        object.__setattr__(self, "data", frozen_data)


def strength_at(record: MemoryRecord, now: SimTime) -> float:
    """Compute current strength without mutating the record."""
    if record.expires_at is not None and now >= record.expires_at:
        return 0.0
    if now < record.at:
        return record.significance

    anchor = record.at
    if record.last_reinforced_at is not None and now >= record.last_reinforced_at:
        anchor = record.last_reinforced_at
    if record.half_life_seconds is None:
        return record.significance

    elapsed = now - anchor
    return record.significance * 0.5 ** (elapsed / record.half_life_seconds)


_ASCII_TOKEN = re.compile(r"[a-z0-9_]+")
_CJK_RUN = re.compile(
    r"[぀-ヿ㐀-䶿一-鿿豈-﫿ｦ-ﾝ"
    r"가-힯\U00020000-\U0002fa1f]+"
)


def _tokens(text: str) -> frozenset[str]:
    normalized = unicodedata.normalize("NFKC", text).casefold()
    tokens = set(_ASCII_TOKEN.findall(normalized))
    for run in _CJK_RUN.findall(normalized):
        tokens.update(run)
        if len(run) > 1:
            tokens.update(run[index : index + 2] for index in range(len(run) - 1))
    return frozenset(tokens)


def lexical_score(query: str, text: str) -> float:
    """Return the fraction of query tokens present in text, in [0, 1]."""
    query_tokens = _tokens(query)
    if not query_tokens:
        return 0.0
    return len(query_tokens & _tokens(text)) / len(query_tokens)


@dataclass(frozen=True, slots=True)
class MemoryQuery:
    text: str = ""
    kinds: tuple[MemoryKind, ...] = ()
    now: SimTime = field(default_factory=SimTime)
    limit: int = DEFAULT_WORKING_CONTEXT_ITEMS
    min_strength: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "kinds", tuple(self.kinds))
        if any(not isinstance(kind, MemoryKind) for kind in self.kinds):
            raise TypeError("query kinds must be MemoryKind values")
        if isinstance(self.limit, bool) or not isinstance(self.limit, int):
            raise TypeError("query limit must be an integer")
        if self.limit < 1:
            raise ValueError("query limit must be at least 1")
        if not isfinite(self.min_strength) or not 0.0 <= self.min_strength <= 1.0:
            raise ValueError("min_strength must be in [0, 1]")


@dataclass(frozen=True, slots=True)
class MemoryHit:
    record: MemoryRecord
    score: float
    strength: float


class InMemoryMemoryStore:
    """Small deterministic store; replaceable by SQLite/FTS later."""

    def __init__(self) -> None:
        self._records: dict[str, MemoryRecord] = {}
        self._order: dict[str, int] = {}
        self._next_order = 0

    def add(self, record: MemoryRecord) -> MemoryRecord:
        if record.id not in self._records:
            self._order[record.id] = self._next_order
            self._next_order += 1
        self._records[record.id] = record
        return record

    def get(self, memory_id: str) -> MemoryRecord | None:
        return self._records.get(memory_id)

    def records(self) -> tuple[MemoryRecord, ...]:
        return tuple(
            self._records[memory_id]
            for memory_id in sorted(self._records, key=self._order.__getitem__)
        )

    def query(self, query: MemoryQuery) -> tuple[MemoryHit, ...]:
        hits: list[tuple[MemoryHit, int]] = []
        has_cue = bool(query.text.strip())

        for record in self._records.values():
            if query.kinds and record.kind not in query.kinds:
                continue
            if record.at > query.now:
                continue
            if record.expires_at is not None and query.now >= record.expires_at:
                continue

            strength = strength_at(record, query.now)
            if strength <= 0.0 or strength < query.min_strength:
                continue

            if has_cue:
                lexical = lexical_score(query.text, record.content)
                if lexical <= 0.0:
                    continue
                score = lexical * strength
            else:
                score = strength

            hits.append(
                (MemoryHit(record=record, score=score, strength=strength), self._order[record.id])
            )

        hits.sort(
            key=lambda item: (
                -item[0].score,
                -item[0].strength,
                -item[0].record.at.seconds,
                item[1],
            )
        )
        return tuple(hit for hit, _ in hits[: query.limit])

    def reinforce(self, memory_id: str, at: SimTime) -> MemoryRecord:
        record = self._records.get(memory_id)
        if record is None:
            raise KeyError(memory_id)

        current_anchor = record.last_reinforced_at or record.at
        if at < current_anchor:
            raise ValueError("cannot reinforce a memory in the past")
        if record.expires_at is not None and at >= record.expires_at:
            raise ValueError("cannot reinforce an expired memory")

        updated = replace(record, last_reinforced_at=at)
        self._records[memory_id] = updated
        return updated


def assemble_working_context(
    store: InMemoryMemoryStore,
    *,
    now: SimTime,
    cue: str = "",
    max_items: int = DEFAULT_WORKING_CONTEXT_ITEMS,
    max_chars: int = 1000,
) -> tuple[MemoryHit, ...]:
    """Select relevant/recent EVENT, FACT, and WORKING_CONTEXT records."""
    if isinstance(max_items, bool) or not isinstance(max_items, int):
        raise TypeError("max_items must be an integer")
    if max_items < 1:
        raise ValueError("max_items must be at least 1")
    if isinstance(max_chars, bool) or not isinstance(max_chars, int):
        raise TypeError("max_chars must be an integer")
    if max_chars < 0:
        raise ValueError("max_chars cannot be negative")

    query = MemoryQuery(
        text=cue,
        kinds=(MemoryKind.EVENT, MemoryKind.FACT, MemoryKind.WORKING_CONTEXT),
        now=now,
        limit=max(max_items, len(store.records())),
    )
    selected: list[MemoryHit] = []
    used_chars = 0

    for hit in store.query(query):
        length = len(hit.record.content)
        if used_chars + length > max_chars:
            continue
        selected.append(hit)
        used_chars += length
        if len(selected) >= max_items:
            break

    return tuple(selected)
