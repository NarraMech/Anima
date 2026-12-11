import pytest

from anima.core.events import Event, EventKind, SimTime


def test_sim_time_helpers() -> None:
    assert SimTime.from_minutes(1.5) == SimTime(90)
    assert SimTime.from_hours(2) == SimTime(7200)
    assert SimTime(10) + 5 == SimTime(15)
    assert SimTime(10) - SimTime(4) == 6


def test_sim_time_rejects_negative() -> None:
    with pytest.raises(ValueError):
        SimTime(-1)


@pytest.mark.parametrize("value", [1.5, True])
def test_sim_time_requires_integer_seconds(value: object) -> None:
    with pytest.raises(TypeError):
        SimTime(value)  # type: ignore[arg-type]


def test_event_payload_is_read_only() -> None:
    event = Event(
        kind=EventKind.SYSTEM,
        at=SimTime(0),
        source="test",
        payload={"value": 1},
    )

    with pytest.raises(TypeError):
        event.payload["value"] = 2  # type: ignore[index]


def test_event_payload_is_deeply_read_only() -> None:
    event = Event(
        kind=EventKind.SYSTEM,
        at=SimTime(0),
        source="test",
        payload={"nested": {"values": [1, 2]}},
    )

    with pytest.raises(TypeError):
        event.payload["nested"]["values"] = ()  # type: ignore[index]
    with pytest.raises(TypeError):
        event.payload["nested"]["values"][0] = 9  # type: ignore[index]


def test_event_requires_source() -> None:
    with pytest.raises(ValueError):
        Event(kind=EventKind.SYSTEM, at=SimTime(0), source="  ")


def test_event_kind_is_string_compatible() -> None:
    assert EventKind.USER_MESSAGE == "user_message"


def test_event_validates_kind_time_and_id() -> None:
    with pytest.raises(TypeError):
        Event(kind="system", at=SimTime(0), source="test")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        Event(kind=EventKind.SYSTEM, at=0, source="test")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Event(kind=EventKind.SYSTEM, at=SimTime(0), source="test", id=" ")
