import pytest

from anima.core.events import SimTime
from anima.core.world import WorldDelta, WorldFact, WorldState, apply_delta


def make_fact(fact_id: str = "fact-1", text: str = "the phone is on the desk") -> WorldFact:
    return WorldFact(id=fact_id, subject="phone", text=text, location="room")


def test_fact_requires_identity_and_text() -> None:
    with pytest.raises(ValueError):
        WorldFact(id=" ", subject="phone", text="text")
    with pytest.raises(ValueError):
        WorldFact(id="fact", subject=" ", text="text")
    with pytest.raises(ValueError):
        WorldFact(id="fact", subject="phone", text=" ")


def test_fact_freezes_value() -> None:
    fact = WorldFact(
        id="fact",
        subject="phone",
        text="phone",
        value={"battery": {"percent": 80}},
    )

    with pytest.raises(TypeError):
        fact.value["battery"]["percent"] = 0  # type: ignore[index]


def test_audience_validation() -> None:
    with pytest.raises(ValueError):
        WorldFact(id="fact", subject="s", text="t", audience="everyone")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        WorldFact(id="fact", subject="s", text="t", audience=frozenset({" "}))
    with pytest.raises(TypeError):
        WorldFact(id="fact", subject="s", text="t", audience={"character"})  # type: ignore[arg-type]


def test_world_state_key_must_match_fact_id() -> None:
    fact = make_fact("fact-1")
    with pytest.raises(ValueError):
        WorldState(facts={"other": fact})


def test_ordered_facts_is_deterministic() -> None:
    first = make_fact("b")
    second = make_fact("a")
    state = WorldState(facts={"b": first, "a": second})

    assert state.ordered_facts() == (second, first)


def test_apply_delta_upserts_removes_and_versions() -> None:
    empty = WorldState()
    fact = make_fact()

    added = apply_delta(empty, WorldDelta(changes={"fact-1": fact}))
    assert added.version == 1
    assert added.fact("fact-1") == fact
    assert empty.facts == {}

    unchanged = apply_delta(added, WorldDelta(changes={"fact-1": fact}))
    assert unchanged is added
    assert unchanged.version == 1

    removed = apply_delta(added, WorldDelta(changes={"fact-1": None}))
    assert removed.version == 2
    assert removed.fact("fact-1") is None


def test_apply_delta_removing_missing_fact_is_noop() -> None:
    state = WorldState()

    assert apply_delta(state, WorldDelta(changes={"missing": None})) is state


def test_delta_key_must_match_fact_id() -> None:
    fact = make_fact("fact-1")

    with pytest.raises(ValueError):
        WorldDelta(changes={"other": fact})


def test_empty_delta_is_empty() -> None:
    assert WorldDelta().is_empty()
    assert not WorldDelta(changes={"fact-1": make_fact()}).is_empty()


def test_fact_at_defaults_to_start() -> None:
    assert make_fact().at == SimTime(0)


def test_world_version_must_be_an_integer() -> None:
    with pytest.raises(TypeError):
        WorldState(version=1.5)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        WorldState(version=True)  # type: ignore[arg-type]
