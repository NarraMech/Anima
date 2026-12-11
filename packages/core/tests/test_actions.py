import pytest

from anima.core.actions import (
    ActionIntent,
    ActionResolution,
    ActionStatus,
    ScheduledAction,
)
from anima.core.clock import SimClock
from anima.core.events import EventKind, SimTime
from anima.core.state import StateDelta
from anima.core.world import WorldDelta, WorldFact


def make_action() -> ScheduledAction:
    return ScheduledAction(
        actor="character",
        description="send_message",
        started_at=SimTime(100),
        expected_completion_at=SimTime(110),
        id="action-1",
    )


def test_completion_uses_expected_time_when_computation_is_early() -> None:
    action = make_action()

    assert action.completion_at(SimTime(105)) == SimTime(110)
    assert action.expected_duration_seconds == 10


def test_completion_uses_actual_time_when_computation_is_late() -> None:
    action = make_action()

    assert action.completion_at(SimTime(115)) == SimTime(115)


def test_result_event_uses_effective_completion_time() -> None:
    action = make_action()

    event = action.result_event(SimTime(105), payload={"text": "hi"})

    assert event.kind is EventKind.ACTION_RESULT
    assert event.at == SimTime(110)
    assert event.actor == "character"
    assert event.caused_by == "action-1"
    assert event.payload["action"] == "send_message"
    assert event.payload["expected_completion_at"] == 110
    assert event.payload["actual_completion_at"] == 105
    assert event.payload["text"] == "hi"


def test_result_event_can_be_scheduled_on_a_clock() -> None:
    clock = SimClock()
    action = ScheduledAction(
        actor="character",
        description="read_history",
        started_at=SimTime(0),
        expected_completion_at=SimTime(10),
    )
    result = action.result_event(SimTime(3))

    clock.schedule_at(result.at, result)
    clock.advance(9, "waiting")
    assert clock.due_events() == []

    clock.advance(1, "waiting")
    assert clock.due_events() == [result]


def test_late_completion_is_due_at_actual_time() -> None:
    clock = SimClock()
    action = ScheduledAction(
        actor="character",
        description="send_message",
        started_at=SimTime(0),
        expected_completion_at=SimTime(10),
    )
    clock.advance(15, "model_latency")
    result = action.result_event(clock.now)

    clock.schedule_at(result.at, result)

    assert result.at == SimTime(15)
    assert clock.due_events() == [result]


def test_expected_completion_cannot_precede_start() -> None:
    with pytest.raises(ValueError):
        ScheduledAction(
            actor="character",
            description="send_message",
            started_at=SimTime(10),
            expected_completion_at=SimTime(9),
        )


def test_actual_completion_cannot_precede_start() -> None:
    action = make_action()

    with pytest.raises(ValueError):
        action.completion_at(SimTime(99))


@pytest.mark.parametrize("actor,description", [(" ", "send_message"), ("character", " ")])
def test_actor_and_description_are_required(actor: str, description: str) -> None:
    with pytest.raises(ValueError):
        ScheduledAction(
            actor=actor,
            description=description,
            started_at=SimTime(0),
            expected_completion_at=SimTime(1),
        )


def test_action_intent_validation() -> None:
    intent = ActionIntent(
        actor="character",
        description="send_message",
        at=SimTime(0),
        target="alex",
        expected_duration_seconds=5,
        id="intent-1",
    )
    assert intent.target == "alex"
    assert intent.expected_duration_seconds == 5

    with pytest.raises(ValueError):
        ActionIntent(
            actor="character", description="send", at=SimTime(0), expected_duration_seconds=-1
        )
    with pytest.raises(TypeError):
        ActionIntent(
            actor="character",
            description="send",
            at=SimTime(0),
            expected_duration_seconds=1.5,  # type: ignore[arg-type]
        )
    with pytest.raises(TypeError):
        ActionIntent(
            actor="character",
            description="send",
            at=SimTime(0),
            expected_duration_seconds=True,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError):
        ActionIntent(actor="character", description="send", at=SimTime(0), target=" ")
    with pytest.raises(ValueError):
        ActionIntent(actor="character", description="send", at=SimTime(0), id=" ")


def test_accepted_resolution_may_carry_deltas() -> None:
    fact = WorldFact(id="reply", subject="message", text="hello", audience=frozenset({"alex"}))
    resolution = ActionResolution(
        status=ActionStatus.ACCEPTED,
        feedback="message sent",
        reason="engine accepted",
        duration_seconds=3,
        world_delta=WorldDelta(changes={"reply": fact}),
        state_delta=StateDelta(needs={"social": 0.6}),
        confidence=0.9,
    )

    assert resolution.status is ActionStatus.ACCEPTED
    assert resolution.world_delta.changes["reply"] == fact
    assert resolution.state_delta is not None


def test_rejected_resolution_requires_feedback_and_no_deltas() -> None:
    with pytest.raises(ValueError):
        ActionResolution(status=ActionStatus.REJECTED, feedback=" ")

    fact = WorldFact(id="reply", subject="message", text="hello")
    with pytest.raises(ValueError):
        ActionResolution(
            status=ActionStatus.REJECTED,
            feedback="not allowed",
            world_delta=WorldDelta(changes={"reply": fact}),
        )
    with pytest.raises(ValueError):
        ActionResolution(
            status=ActionStatus.CLARIFICATION,
            feedback="which chat?",
            state_delta=StateDelta(needs={"social": 0.1}),
        )


def test_resolution_validation() -> None:
    with pytest.raises(ValueError):
        ActionResolution(status=ActionStatus.ACCEPTED, feedback="", duration_seconds=-1)
    with pytest.raises(TypeError):
        ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="",
            duration_seconds=1.5,  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError):
        ActionResolution(status=ActionStatus.ACCEPTED, feedback="", confidence=1.5)


def test_result_event_accepts_explicit_id() -> None:
    action = make_action()

    event = action.result_event(SimTime(105), event_id="result-1")

    assert event.id == "result-1"
    assert event.caused_by == "action-1"


def test_whitespace_reason_is_normalized() -> None:
    resolution = ActionResolution(
        status=ActionStatus.ACCEPTED,
        feedback="ok",
        reason="   ",
        state_delta=StateDelta(needs={"social": 0.5}),
    )

    assert resolution.reason == ""
