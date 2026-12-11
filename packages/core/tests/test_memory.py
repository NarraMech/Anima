import pytest

from anima.core.events import SimTime
from anima.core.memory import (
    InMemoryMemoryStore,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
    assemble_working_context,
    lexical_score,
    strength_at,
)


def make_record(
    memory_id: str = "m1",
    *,
    kind: MemoryKind = MemoryKind.EVENT,
    content: str = "the phone is on the desk",
    at: int = 0,
    **kwargs: object,
) -> MemoryRecord:
    return MemoryRecord(
        id=memory_id,
        kind=kind,
        content=content,
        at=SimTime(at),
        **kwargs,  # type: ignore[arg-type]
    )


def test_half_life_decay_is_exact() -> None:
    record = make_record(significance=1.0, half_life_seconds=100.0)

    assert strength_at(record, SimTime(0)) == 1.0
    assert strength_at(record, SimTime(100)) == pytest.approx(0.5)
    assert strength_at(record, SimTime(200)) == pytest.approx(0.25)


def test_future_read_returns_significance() -> None:
    record = make_record(at=100, significance=0.8, half_life_seconds=100.0)

    assert strength_at(record, SimTime(0)) == 0.8


def test_expiry_returns_zero() -> None:
    record = make_record(expires_at=SimTime(50), significance=1.0)

    assert strength_at(record, SimTime(49)) > 0.0
    assert strength_at(record, SimTime(50)) == 0.0


def test_none_half_life_never_decays() -> None:
    record = make_record(significance=0.7, half_life_seconds=None)

    assert strength_at(record, SimTime(10**9)) == 0.7


def test_reinforce_moves_anchor_and_rejects_past() -> None:
    store = InMemoryMemoryStore()
    record = make_record(significance=1.0, half_life_seconds=100.0)
    store.add(record)

    reinforced = store.reinforce("m1", SimTime(50))

    assert reinforced.last_reinforced_at == SimTime(50)
    assert strength_at(reinforced, SimTime(100)) == pytest.approx(0.5**0.5)
    with pytest.raises(ValueError):
        store.reinforce("m1", SimTime(40))
    with pytest.raises(KeyError):
        store.reinforce("missing", SimTime(60))


def test_five_kinds_are_separately_queryable() -> None:
    store = InMemoryMemoryStore()
    for kind in MemoryKind:
        store.add(make_record(kind.value, kind=kind, content="shared cue"))

    for kind in MemoryKind:
        hits = store.query(MemoryQuery(text="shared cue", kinds=(kind,), now=SimTime(0)))
        assert [hit.record.kind for hit in hits] == [kind]


def test_query_filters_min_strength_and_limit() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("strong", significance=1.0, content="phone"))
    store.add(make_record("weak", significance=0.1, content="phone"))

    hits = store.query(MemoryQuery(text="phone", now=SimTime(0), min_strength=0.5))
    assert [hit.record.id for hit in hits] == ["strong"]

    limited = store.query(MemoryQuery(text="phone", now=SimTime(0), limit=1))
    assert len(limited) == 1


def test_lexical_score_supports_ascii_and_cjk() -> None:
    assert lexical_score("phone", "the phone is on the desk") > 0.0
    assert lexical_score("phone", "table") == 0.0
    assert lexical_score("手机", "手机在桌上") > 0.0
    assert lexical_score("", "anything") == 0.0


def test_query_without_cue_sorts_by_strength_then_time() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("old", at=0, significance=1.0, content="old"))
    store.add(make_record("new", at=100, significance=1.0, content="new"))

    hits = store.query(MemoryQuery(now=SimTime(100)))
    assert [hit.record.id for hit in hits] == ["new", "old"]


def test_stable_ties_use_insertion_order() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("first", content="same"))
    store.add(make_record("second", content="same"))

    hits = store.query(MemoryQuery(now=SimTime(0)))
    assert [hit.record.id for hit in hits] == ["first", "second"]


def test_upsert_preserves_insertion_order() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("first", content="one"))
    store.add(make_record("second", content="two"))
    store.add(make_record("first", content="updated"))

    assert [record.id for record in store.records()] == ["first", "second"]
    assert store.get("first").content == "updated"  # type: ignore[union-attr]


def test_expired_records_are_excluded_even_with_zero_min_strength() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("expired", expires_at=SimTime(10), significance=1.0))

    assert store.query(MemoryQuery(now=SimTime(10), min_strength=0.0)) == ()


def test_working_context_respects_item_and_character_budgets() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("event", content="12345", source_ids=("fact-1",)))
    store.add(make_record("fact", kind=MemoryKind.FACT, content="67890"))
    store.add(make_record("method", kind=MemoryKind.METHOD, content="ignored"))

    selected = assemble_working_context(store, now=SimTime(0), max_items=1)
    assert len(selected) == 1
    assert selected[0].record.kind in {MemoryKind.EVENT, MemoryKind.FACT}

    all_selected = assemble_working_context(store, now=SimTime(0), max_chars=5)
    assert len(all_selected) == 1
    assert all(hit.record.kind != MemoryKind.METHOD for hit in all_selected)


def test_source_ids_and_interpretation_are_distinct() -> None:
    record = make_record(
        source_ids=("event-1",),
        interpretation="maybe it was a joke",
        confidence=0.4,
    )

    assert record.source_ids == ("event-1",)
    assert record.interpretation == "maybe it was a joke"
    assert record.confidence == 0.4


def test_memory_data_is_deeply_frozen() -> None:
    record = make_record(data={"nested": {"value": 1}})

    with pytest.raises(TypeError):
        record.data["nested"]["value"] = 2  # type: ignore[index]


def test_memory_validation() -> None:
    with pytest.raises(ValueError):
        make_record(content=" ")
    with pytest.raises(ValueError):
        make_record(significance=1.5)
    with pytest.raises(ValueError):
        make_record(half_life_seconds=0)
    with pytest.raises(ValueError):
        make_record(at=10, last_reinforced_at=SimTime(5))
    with pytest.raises(ValueError):
        make_record(
            expires_at=SimTime(100),
            last_reinforced_at=SimTime(100),
        )
    with pytest.raises(ValueError):
        MemoryQuery(limit=0)
    with pytest.raises(TypeError):
        MemoryQuery(limit=1.5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        MemoryQuery(min_strength=1.5)
    with pytest.raises(TypeError):
        assemble_working_context(InMemoryMemoryStore(), now=SimTime(0), max_items=1.5)  # type: ignore[arg-type]


@pytest.mark.parametrize("field", ["participants", "source_ids", "tags"])
def test_sequence_fields_reject_bare_strings(field: str) -> None:
    with pytest.raises(TypeError):
        make_record(**{field: "alice"})


def test_sequence_fields_sort_sets() -> None:
    record = make_record(source_ids={"b", "a"})

    assert record.source_ids == ("a", "b")


def test_future_reinforcement_does_not_rewrite_past_strength() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record(significance=1.0, half_life_seconds=100.0))
    before = strength_at(store.get("m1"), SimTime(50))  # type: ignore[arg-type]

    store.reinforce("m1", SimTime(100))

    record = store.get("m1")
    assert record is not None
    assert strength_at(record, SimTime(50)) == pytest.approx(before)
    assert strength_at(record, SimTime(100)) == 1.0
    assert strength_at(record, SimTime(150)) == pytest.approx(0.5**0.5)


def test_reinforce_rejects_expired_memory() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record(expires_at=SimTime(100)))

    with pytest.raises(ValueError):
        store.reinforce("m1", SimTime(150))


def test_single_character_cjk_and_kana_match() -> None:
    assert lexical_score("猫", "猫在桌上") > 0.0
    assert lexical_score("かな", "かなしい") > 0.0

    store = InMemoryMemoryStore()
    store.add(make_record("cat", content="猫在桌上"))
    assert [hit.record.id for hit in store.query(MemoryQuery(text="猫"))] == ["cat"]


def test_zero_strength_memories_are_not_returned() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record(half_life_seconds=1.0))

    assert store.query(MemoryQuery(now=SimTime(10000))) == ()


def test_working_context_considers_lower_ranked_short_records() -> None:
    store = InMemoryMemoryStore()
    for index in range(8):
        store.add(
            make_record(
                f"long-{index}",
                content="x" * 1200,
                significance=1.0 - index * 0.01,
            )
        )
    store.add(make_record("short", content="short", significance=0.1))

    selected = assemble_working_context(store, now=SimTime(0), max_items=8, max_chars=1000)

    assert [hit.record.id for hit in selected] == ["short"]


def test_empty_cue_ties_use_time_before_insertion_order() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("a-old", at=0, significance=0.5, half_life_seconds=None, content="old"))
    store.add(make_record("z-new", at=100, significance=0.5, half_life_seconds=None, content="new"))

    hits = store.query(MemoryQuery(now=SimTime(100)))
    assert [hit.record.id for hit in hits] == ["z-new", "a-old"]


def test_query_excludes_wrong_kind_and_irrelevant_text() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("event-phone", content="phone", significance=0.5))
    store.add(
        make_record("method-phone", kind=MemoryKind.METHOD, content="phone", significance=1.0)
    )
    store.add(make_record("event-table", content="table", significance=1.0))

    hits = store.query(MemoryQuery(text="phone", kinds=(MemoryKind.EVENT,), now=SimTime(0)))

    assert [hit.record.id for hit in hits] == ["event-phone"]


def test_query_ranks_old_high_significance_before_new_low() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("old", at=0, significance=1.0, content="old"))
    store.add(make_record("new", at=100, significance=0.1, content="new"))

    hits = store.query(MemoryQuery(now=SimTime(100)))

    assert [hit.record.id for hit in hits] == ["old", "new"]


def test_working_context_excludes_method_even_if_stronger() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("event", content="phone", significance=0.5))
    store.add(make_record("method", kind=MemoryKind.METHOD, content="phone", significance=1.0))

    selected = assemble_working_context(store, now=SimTime(0), cue="phone", max_items=1)

    assert [hit.record.id for hit in selected] == ["event"]


def test_nfkc_and_halfwidth_tokenization() -> None:
    assert lexical_score("ｶﾅ", "ｶﾅ") > 0.0
    assert lexical_score("が", "が") > 0.0

    store = InMemoryMemoryStore()
    store.add(make_record("kana", content="ｶﾅ"))
    store.add(make_record("english", content="completely unrelated english text"))

    hits = store.query(MemoryQuery(text="ｶﾅ", now=SimTime(0)))
    assert [hit.record.id for hit in hits] == ["kana"]


def test_nonblank_cue_without_tokens_matches_nothing() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record(content="hello"))

    assert store.query(MemoryQuery(text="!!!", now=SimTime(0))) == ()


def test_future_records_are_not_queryable() -> None:
    store = InMemoryMemoryStore()
    store.add(make_record("future", at=100, content="future"))

    assert store.query(MemoryQuery(text="future", now=SimTime(0))) == ()
    assert store.query(MemoryQuery(now=SimTime(0))) == ()
    assert assemble_working_context(store, now=SimTime(0)) == ()
