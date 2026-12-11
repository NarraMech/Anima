import pytest

from anima.core.clock import SimClock
from anima.core.drivers import ManualClockDriver, WallClockDriver
from anima.core.events import Event, EventKind, SimTime


def make_event(at: SimTime) -> Event:
    return Event(kind=EventKind.WORLD_EVENT, at=at, source="test")


def test_wall_driver_maps_one_second_to_one_second() -> None:
    wall = [100.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])

    assert driver.tick() == []
    assert clock.now == SimTime(0)

    wall[0] = 104.9
    assert driver.tick() == []
    assert clock.now == SimTime(4)

    event = clock.schedule_at(SimTime(5), make_event(SimTime(5)))
    wall[0] = 105.0
    assert driver.tick() == [event]
    assert clock.now == SimTime(5)


def test_wall_driver_returns_events_due_at_current_time() -> None:
    clock = SimClock()
    event = clock.schedule_at(SimTime(0), make_event(SimTime(0)))
    driver = WallClockDriver(clock, now=lambda: 100.0)

    assert driver.tick() == [event]
    assert clock.now == SimTime(0)


def test_wall_driver_rejects_backwards_wall_time() -> None:
    wall = [100.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])

    wall[0] = 99.0
    with pytest.raises(ValueError):
        driver.tick()


def test_wall_driver_rejects_backwards_after_ticking() -> None:
    wall = [100.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])

    wall[0] = 150.0
    driver.tick()
    wall[0] = 140.0

    with pytest.raises(ValueError):
        driver.tick()


def test_current_time_projects_without_advancing_or_draining() -> None:
    wall = [100.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])
    event = clock.schedule_at(SimTime(5), make_event(SimTime(5)))

    wall[0] = 110.0
    assert driver.current_time() == SimTime(10)
    assert clock.now == SimTime(0)
    assert clock.pending() == (event,)

    wall[0] = 105.0
    with pytest.raises(ValueError):
        driver.current_time()


def test_manual_current_time_is_clock_now() -> None:
    clock = SimClock()
    driver = ManualClockDriver(clock)
    clock.advance(7, "test")

    assert driver.current_time() == SimTime(7)


def test_manual_driver_advances_and_returns_due_events() -> None:
    clock = SimClock()
    event = clock.schedule_at(SimTime(3), make_event(SimTime(3)))
    driver = ManualClockDriver(clock)

    assert driver.advance(2) == []
    assert clock.now == SimTime(2)
    assert driver.advance(1) == [event]
    assert clock.now == SimTime(3)


def test_manual_driver_requires_positive_advance() -> None:
    driver = ManualClockDriver(SimClock())

    with pytest.raises(ValueError):
        driver.advance(0)


def test_driver_reasons_are_recorded() -> None:
    clock = SimClock()
    driver = ManualClockDriver(clock, reason="test")
    driver.advance(5)

    assert clock.ticks[-1].reason == "test"
