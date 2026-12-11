"""Shared character state and the only writer: :class:`StateCoordinator`.

Background sessions read the shared state and submit :class:`StateSuggestion`
values. They cannot mutate state directly. The coordinator resolves conflicts
and writes an auditable, versioned snapshot.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from math import isfinite
from types import MappingProxyType

from .events import SimTime

BODY_LIMITS: Mapping[str, tuple[float, float]] = MappingProxyType(
    {
        "heart_rate": (30.0, 220.0),
        "arousal": (0.0, 1.0),
        "fatigue": (0.0, 1.0),
        "breathing_rate": (4.0, 60.0),
    }
)

FATIGUE_FULL_SECONDS = 12 * 3600
AROUSAL_HALF_LIFE_SECONDS = 2 * 3600
RESTING_HEART_RATE = 72.0
RESTING_BREATHING_RATE = 14.0
BODY_REGRESSION_PER_HOUR = 0.1


def _validate_unit_value(value: float, label: str) -> None:
    if not isfinite(value) or not 0.0 <= value <= 1.0:
        raise ValueError(f"{label} must be a finite value in [0, 1]")


def _validate_finite_value(value: float, label: str) -> None:
    if not isfinite(value):
        raise ValueError(f"{label} must be finite")


def _validate_name(name: str, label: str) -> None:
    if not name.strip() or "." in name:
        raise ValueError(f"{label} names must be non-empty and contain no dots")


def _validate_unit_mapping(mapping: Mapping[str, float], label: str) -> None:
    for name, value in mapping.items():
        _validate_name(name, label)
        _validate_unit_value(value, f"{label}.{name}")


def _validate_finite_mapping(mapping: Mapping[str, float], label: str) -> None:
    for name, value in mapping.items():
        _validate_name(name, label)
        _validate_finite_value(value, f"{label}.{name}")


@dataclass(frozen=True, slots=True)
class BodyState:
    """Initial simulated body variables.

    These are game-state variables, not physiological measurements.
    """

    heart_rate: float = RESTING_HEART_RATE
    arousal: float = 0.3
    fatigue: float = 0.2
    breathing_rate: float = RESTING_BREATHING_RATE

    def __post_init__(self) -> None:
        for name, (low, high) in BODY_LIMITS.items():
            value = getattr(self, name)
            if not isfinite(value) or not low <= value <= high:
                raise ValueError(f"body.{name} must be in [{low}, {high}]")

    def to_payload(self) -> dict[str, float]:
        return {name: getattr(self, name) for name in BODY_LIMITS}


@dataclass(frozen=True, slots=True)
class CharacterState:
    """An immutable shared state snapshot."""

    body: BodyState = field(default_factory=BodyState)
    needs: Mapping[str, float] = field(default_factory=dict)
    attention: Mapping[str, float] = field(default_factory=dict)
    relationships: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    version: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "needs", MappingProxyType(dict(self.needs)))
        object.__setattr__(self, "attention", MappingProxyType(dict(self.attention)))
        relationships = {
            target: MappingProxyType(dict(dimensions))
            for target, dimensions in self.relationships.items()
        }
        object.__setattr__(self, "relationships", MappingProxyType(relationships))

        _validate_unit_mapping(self.needs, "needs")
        _validate_unit_mapping(self.attention, "attention")
        for target, dimensions in self.relationships.items():
            _validate_name(target, "relationships")
            _validate_unit_mapping(dimensions, f"relationships.{target}")

        if isinstance(self.version, bool) or not isinstance(self.version, int):
            raise TypeError("state version must be an integer")
        if self.version < 0:
            raise ValueError("state version cannot be negative")

    def to_payload(self) -> dict[str, object]:
        return {
            "body": self.body.to_payload(),
            "needs": dict(self.needs),
            "attention": dict(self.attention),
            "relationships": {
                target: dict(dimensions) for target, dimensions in self.relationships.items()
            },
            "version": self.version,
        }


@dataclass(frozen=True, slots=True)
class StateDelta:
    """A partial state update proposed by one background session."""

    body: Mapping[str, float] = field(default_factory=dict)
    needs: Mapping[str, float] = field(default_factory=dict)
    attention: Mapping[str, float] = field(default_factory=dict)
    relationships: Mapping[str, Mapping[str, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        unknown = set(self.body) - set(BODY_LIMITS)
        if unknown:
            raise ValueError(f"unknown body fields: {sorted(unknown)}")

        object.__setattr__(self, "body", MappingProxyType(dict(self.body)))
        object.__setattr__(self, "needs", MappingProxyType(dict(self.needs)))
        object.__setattr__(self, "attention", MappingProxyType(dict(self.attention)))
        relationships = {
            target: MappingProxyType(dict(dimensions))
            for target, dimensions in self.relationships.items()
        }
        object.__setattr__(self, "relationships", MappingProxyType(relationships))

        _validate_finite_mapping(self.body, "body")
        _validate_finite_mapping(self.needs, "needs")
        _validate_finite_mapping(self.attention, "attention")
        for target, dimensions in self.relationships.items():
            _validate_name(target, "relationships")
            _validate_finite_mapping(dimensions, f"relationships.{target}")

    def flatten(self) -> Iterator[tuple[str, float]]:
        """Yield ``(path, value)`` pairs in the shared state namespace."""
        for name, value in self.body.items():
            yield f"body.{name}", value
        for name, value in self.needs.items():
            yield f"needs.{name}", value
        for name, value in self.attention.items():
            yield f"attention.{name}", value
        for target, dimensions in self.relationships.items():
            for name, value in dimensions.items():
                yield f"relationships.{target}.{name}", value


@dataclass(frozen=True, slots=True)
class StateSuggestion:
    """A background session's request to update shared state."""

    source: str
    reason: str
    confidence: float
    at: SimTime
    delta: StateDelta
    priority: int = 0
    caused_by: str | None = None

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("state suggestion source is required")
        if not self.reason.strip():
            raise ValueError("state suggestion reason is required")
        if not isfinite(self.confidence) or not 0.0 <= self.confidence <= 1.0:
            raise ValueError("state suggestion confidence must be in [0, 1]")


@dataclass(frozen=True, slots=True)
class StateChange:
    """An audited application of one winning suggestion to one field."""

    at: SimTime
    path: str
    old: float
    new: float
    source: str
    reason: str
    confidence: float
    caused_by: str | None = None


def _candidate_sort_key(candidate: tuple[StateSuggestion, float]) -> tuple[float, int, int, str]:
    """Order candidates: confidence, priority, earlier time, source name."""
    suggestion, _ = candidate
    return (
        suggestion.confidence,
        suggestion.priority,
        -suggestion.at.seconds,
        suggestion.source,
    )


class StateCoordinator:
    """Merge suggestions and write the only authoritative state snapshot."""

    def __init__(self, initial: CharacterState | None = None) -> None:
        self._state = initial or CharacterState()
        self._pending: list[StateSuggestion] = []
        self._audit: list[StateChange] = []

    @property
    def state(self) -> CharacterState:
        return self._state

    @property
    def audit(self) -> tuple[StateChange, ...]:
        return tuple(self._audit)

    @property
    def pending_count(self) -> int:
        return len(self._pending)

    @property
    def pending_suggestions(self) -> tuple[StateSuggestion, ...]:
        return tuple(self._pending)

    def submit(self, suggestion: StateSuggestion) -> None:
        self._pending.append(suggestion)

    def apply_baseline(
        self,
        delta: StateDelta,
        at: SimTime,
        *,
        source: str,
        reason: str,
    ) -> tuple[StateChange, ...]:
        """Apply an unconditional time-driven baseline before suggestions.

        Baselines are not competing suggestions: the coordinator still owns the
        write, but a drift value is applied as-is (clamped) so a confidence-1.0
        time update cannot silently override a background session's suggestion
        at the same timestamp.
        """
        if not source.strip() or not reason.strip():
            raise ValueError("baseline source and reason are required")

        new_state = self._state
        changes: list[StateChange] = []

        for path, raw_value in delta.flatten():
            old_value = _read_path(new_state, path)
            new_value = _clamp_path(path, raw_value)
            if new_value == old_value:
                continue
            new_state = _write_path(new_state, path, new_value)
            changes.append(
                StateChange(
                    at=at,
                    path=path,
                    old=old_value,
                    new=new_value,
                    source=source,
                    reason=reason,
                    confidence=1.0,
                )
            )

        if changes:
            new_state = replace(new_state, version=new_state.version + 1)

        self._state = new_state
        self._audit.extend(changes)
        return tuple(changes)

    def commit(self, at: SimTime) -> CharacterState:
        """Apply due suggestions; leave future-dated suggestions pending."""
        if not self._pending:
            return self._state

        due = [suggestion for suggestion in self._pending if suggestion.at <= at]
        future = [suggestion for suggestion in self._pending if suggestion.at > at]
        if not due:
            self._pending = future
            return self._state

        candidates: dict[str, list[tuple[StateSuggestion, float]]] = {}
        for suggestion in due:
            for path, value in suggestion.delta.flatten():
                candidates.setdefault(path, []).append((suggestion, value))

        new_state = self._state
        changes: list[StateChange] = []

        for path, options in candidates.items():
            winner, raw_value = max(options, key=_candidate_sort_key)
            old_value = _read_path(new_state, path)
            new_value = _clamp_path(path, raw_value)
            if new_value == old_value:
                continue

            new_state = _write_path(new_state, path, new_value)
            changes.append(
                StateChange(
                    at=at,
                    path=path,
                    old=old_value,
                    new=new_value,
                    source=winner.source,
                    reason=winner.reason,
                    confidence=winner.confidence,
                    caused_by=winner.caused_by,
                )
            )

        if changes:
            new_state = replace(new_state, version=new_state.version + 1)

        self._state = new_state
        self._audit.extend(changes)
        self._pending = future
        return new_state


def _read_path(state: CharacterState, path: str) -> float:
    section, *rest = path.split(".")

    if section == "body" and len(rest) == 1 and rest[0] in BODY_LIMITS:
        return float(getattr(state.body, rest[0]))
    if section in {"needs", "attention"} and len(rest) == 1:
        return float(getattr(state, section).get(rest[0], 0.0))
    if section == "relationships" and len(rest) == 2:
        target, dimension = rest
        return float(state.relationships.get(target, {}).get(dimension, 0.0))

    raise ValueError(f"invalid state path: {path}")


def _write_path(state: CharacterState, path: str, value: float) -> CharacterState:
    section, *rest = path.split(".")

    if section == "body" and len(rest) == 1:
        body = replace(state.body, **{rest[0]: value})
        return replace(state, body=body)
    if section in {"needs", "attention"} and len(rest) == 1:
        mapping = dict(getattr(state, section))
        mapping[rest[0]] = value
        return replace(state, **{section: MappingProxyType(mapping)})
    if section == "relationships" and len(rest) == 2:
        target, dimension = rest
        relationships = {name: dict(dimensions) for name, dimensions in state.relationships.items()}
        relationships.setdefault(target, {})[dimension] = value
        return replace(
            state,
            relationships={
                name: MappingProxyType(dimensions) for name, dimensions in relationships.items()
            },
        )

    raise ValueError(f"invalid state path: {path}")


def _clamp_path(path: str, value: float) -> float:
    section, *rest = path.split(".")

    if section == "body" and len(rest) == 1 and rest[0] in BODY_LIMITS:
        low, high = BODY_LIMITS[rest[0]]
        return min(high, max(low, value))
    if section in {"needs", "attention"} and len(rest) == 1:
        return min(1.0, max(0.0, value))
    if section == "relationships" and len(rest) == 2:
        return min(1.0, max(0.0, value))

    raise ValueError(f"invalid state path: {path}")


def body_drift(body: BodyState, elapsed_seconds: int) -> StateDelta:
    """Return provisional time-driven body changes for an elapsed interval.

    These are simulation variables, not physiological measurements:
    - fatigue rises by +1.0 per 12 simulated hours, clamped at 1.0;
    - arousal decays with a 2-hour half-life;
    - heart rate and breathing move 10% of the remaining distance toward rest
      per simulated hour.
    """
    if elapsed_seconds <= 0:
        return StateDelta()

    hours = elapsed_seconds / 3600
    fatigue = min(1.0, body.fatigue + elapsed_seconds / FATIGUE_FULL_SECONDS)
    arousal = body.arousal * 0.5 ** (elapsed_seconds / AROUSAL_HALF_LIFE_SECONDS)
    regression = 1.0 - (1.0 - BODY_REGRESSION_PER_HOUR) ** hours
    heart_rate = body.heart_rate + (RESTING_HEART_RATE - body.heart_rate) * regression
    breathing_rate = (
        body.breathing_rate + (RESTING_BREATHING_RATE - body.breathing_rate) * regression
    )

    changes: dict[str, float] = {}
    for name, new_value in (
        ("heart_rate", heart_rate),
        ("arousal", arousal),
        ("fatigue", fatigue),
        ("breathing_rate", breathing_rate),
    ):
        if new_value != getattr(body, name):
            changes[name] = new_value

    return StateDelta(body=changes)
