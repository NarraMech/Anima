import pytest

from anima.core.events import SimTime
from anima.core.state import (
    BodyState,
    CharacterState,
    StateCoordinator,
    StateDelta,
    StateSuggestion,
    body_drift,
)


def suggestion(
    *,
    source: str = "body",
    confidence: float = 0.5,
    delta: StateDelta | None = None,
    at: int = 0,
    priority: int = 0,
) -> StateSuggestion:
    return StateSuggestion(
        source=source,
        reason=f"{source} suggests a change",
        confidence=confidence,
        at=SimTime(at),
        delta=delta or StateDelta(),
        priority=priority,
    )


def test_highest_confidence_wins() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(source="low", confidence=0.4, delta=StateDelta(body={"heart_rate": 90}))
    )
    coordinator.submit(
        suggestion(source="high", confidence=0.9, delta=StateDelta(body={"heart_rate": 100}))
    )

    state = coordinator.commit(SimTime(10))

    assert state.body.heart_rate == 100
    assert coordinator.audit[-1].source == "high"


def test_tie_breaks_by_priority_then_earlier_time() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(
            source="low-priority",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 90}),
            priority=1,
        )
    )
    coordinator.submit(
        suggestion(
            source="high-priority",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 110}),
            priority=2,
        )
    )
    assert coordinator.commit(SimTime(10)).body.heart_rate == 110

    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(
            source="late",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 90}),
            at=20,
        )
    )
    coordinator.submit(
        suggestion(
            source="early",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 100}),
            at=10,
        )
    )
    assert coordinator.commit(SimTime(30)).body.heart_rate == 100


def test_different_fields_merge_in_one_commit() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(suggestion(source="body", delta=StateDelta(body={"heart_rate": 95})))
    coordinator.submit(suggestion(source="needs", delta=StateDelta(needs={"social": 0.6})))
    coordinator.submit(
        suggestion(
            source="relationships",
            delta=StateDelta(relationships={"alice": {"trust": 0.75}}),
        )
    )

    state = coordinator.commit(SimTime(10))

    assert state.body.heart_rate == 95
    assert state.needs["social"] == 0.6
    assert state.relationships["alice"]["trust"] == 0.75
    assert state.version == 1
    assert len(coordinator.audit) == 3


def test_values_are_clamped() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(
            delta=StateDelta(
                body={"heart_rate": 999, "fatigue": -5},
                needs={"social": 2.0},
            )
        )
    )

    state = coordinator.commit(SimTime(10))

    assert state.body.heart_rate == 220
    assert state.body.fatigue == 0.0
    assert state.needs["social"] == 1.0


def test_unknown_body_field_is_rejected() -> None:
    with pytest.raises(ValueError):
        StateDelta(body={"unknown": 1.0})


def test_invalid_confidence_is_rejected() -> None:
    with pytest.raises(ValueError):
        StateSuggestion(
            source="test",
            reason="test",
            confidence=1.5,
            at=SimTime(0),
            delta=StateDelta(),
        )


def test_empty_source_or_reason_is_rejected() -> None:
    with pytest.raises(ValueError):
        StateSuggestion(
            source=" ",
            reason="test",
            confidence=0.5,
            at=SimTime(0),
            delta=StateDelta(),
        )
    with pytest.raises(ValueError):
        StateSuggestion(
            source="test",
            reason=" ",
            confidence=0.5,
            at=SimTime(0),
            delta=StateDelta(),
        )


def test_state_is_immutable_and_versioned() -> None:
    original = CharacterState()
    coordinator = StateCoordinator(original)
    coordinator.submit(suggestion(delta=StateDelta(body={"heart_rate": 80})))

    changed = coordinator.commit(SimTime(10))

    assert original.version == 0
    assert changed.version == 1
    assert changed.body.heart_rate == 80
    with pytest.raises(TypeError):
        changed.needs["social"] = 1.0  # type: ignore[index]


def test_no_op_commit_does_not_bump_version() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(suggestion(delta=StateDelta(body={"heart_rate": 72})))

    state = coordinator.commit(SimTime(10))

    assert state.version == 0
    assert coordinator.audit == ()
    assert coordinator.pending_count == 0


def test_future_suggestion_is_deferred() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(
            delta=StateDelta(body={"heart_rate": 90}),
            at=10,
        )
    )

    assert coordinator.commit(SimTime(5)).version == 0
    assert coordinator.pending_count == 1

    state = coordinator.commit(SimTime(10))
    assert state.body.heart_rate == 90
    assert state.version == 1
    assert coordinator.pending_count == 0


def test_body_drift_is_pure_and_moves_toward_rest() -> None:
    body = BodyState(heart_rate=100, arousal=0.4, fatigue=0.2, breathing_rate=20)

    drift = body_drift(body, 3600)

    assert drift.body["heart_rate"] == pytest.approx(97.2)
    assert drift.body["breathing_rate"] == pytest.approx(19.4)
    assert drift.body["arousal"] == pytest.approx(0.4 * 0.5**0.5)
    assert drift.body["fatigue"] == pytest.approx(0.2 + 1 / 12)
    assert body == BodyState(heart_rate=100, arousal=0.4, fatigue=0.2, breathing_rate=20)


@pytest.mark.parametrize("elapsed", [0, -10])
def test_body_drift_nonpositive_elapsed_is_noop(elapsed: int) -> None:
    assert body_drift(BodyState(), elapsed) == StateDelta()


def test_apply_baseline_writes_through_coordinator() -> None:
    coordinator = StateCoordinator()

    changes = coordinator.apply_baseline(
        StateDelta(body={"fatigue": 0.5}),
        SimTime(10),
        source="body",
        reason="time_drift",
    )

    assert coordinator.state.body.fatigue == 0.5
    assert coordinator.state.version == 1
    assert changes[0].path == "body.fatigue"
    assert changes[0].source == "body"
    assert changes[0].confidence == 1.0


def test_pending_suggestions_are_exposed_read_only() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(suggestion(at=10))

    pending = coordinator.pending_suggestions
    assert isinstance(pending, tuple)
    assert len(pending) == 1
    with pytest.raises(TypeError):
        pending[0] = suggestion()  # type: ignore[index]


def test_source_name_is_the_final_tie_break() -> None:
    coordinator = StateCoordinator()
    coordinator.submit(
        suggestion(
            source="alpha",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 90}),
        )
    )
    coordinator.submit(
        suggestion(
            source="beta",
            confidence=0.8,
            delta=StateDelta(body={"heart_rate": 110}),
        )
    )

    assert coordinator.commit(SimTime(10)).body.heart_rate == 110


def test_version_must_be_an_integer() -> None:
    with pytest.raises(TypeError):
        CharacterState(version=1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        CharacterState(version=True)  # type: ignore[arg-type]


@pytest.mark.parametrize("name", [" ", "\t"])
def test_names_cannot_be_whitespace(name: str) -> None:
    with pytest.raises(ValueError):
        CharacterState(needs={name: 0.5})
    with pytest.raises(ValueError):
        StateDelta(attention={name: 0.5})
