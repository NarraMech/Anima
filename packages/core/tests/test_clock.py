import pytest

from anima.core.clock import SimClock
from anima.core.events import Event, EventKind, SimTime


def make_event(at: SimTime | None = None, kind: EventKind = EventKind.WORLD_EVENT) -> Event:
    return Event(kind=kind, at=at or SimTime(0), source="test")


def test_advance_records_tick() -> None:
    clock = SimClock()
    clock.advance(60, "waiting")

    assert clock.now == SimTime(60)
    assert len(clock.ticks) == 1
    assert clock.ticks[0].elapsed_seconds == 60
    assert clock.ticks[0].reason == "waiting"

    with pytest.raises(AttributeError):
        clock.ticks.clear()  # type: ignore[attr-defined]


@pytest.mark.parametrize("seconds", [0, -1])
def test_advance_requires_positive_time(seconds: int) -> None:
    with pytest.raises(ValueError):
        SimClock().advance(seconds, "invalid")


def test_advance_requires_reason() -> None:
    with pytest.raises(ValueError):
        SimClock().advance(1, "  ")


def test_scheduled_events_become_due() -> None:
    clock = SimClock()
    anchored = clock.schedule(30, make_event())

    assert anchored.at == SimTime(30)
    clock.advance(20, "waiting")
    assert clock.due_events() == []

    clock.advance(10, "waiting")
    assert clock.due_events() == [anchored]
    assert clock.due_events() == []


def test_due_events_are_time_ordered_then_insertion_ordered() -> None:
    clock = SimClock()
    first = clock.schedule(20, make_event())
    second = clock.schedule(10, make_event())
    third = clock.schedule(20, make_event())

    clock.advance(30, "waiting")
    assert clock.due_events() == [second, first, third]


def test_cannot_schedule_in_past() -> None:
    clock = SimClock(SimTime(10))
    with pytest.raises(ValueError):
        clock.schedule_at(SimTime(9), make_event())


def test_pending_does_not_remove_events() -> None:
    clock = SimClock()
    event = clock.schedule(5, make_event())

    assert clock.pending() == (event,)
    clock.advance(5, "waiting")
    assert clock.pending() == (event,)
    assert clock.due_events() == [event]
    assert clock.pending() == ()
