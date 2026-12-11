import pytest

from anima.core.actions import ActionIntent, ActionResolution, ActionStatus
from anima.core.clock import SimClock
from anima.core.drivers import WallClockDriver
from anima.core.engine import MindContext, Runtime
from anima.core.events import EventKind, SimTime
from anima.core.memory import (
    InMemoryMemoryStore,
    MemoryKind,
    MemoryQuery,
    MemoryRecord,
)
from anima.core.state import BodyState, CharacterState, StateDelta, StateSuggestion
from anima.core.world import WorldDelta, WorldFact


def make_runtime(
    *,
    mind=None,
    resolve=None,
    state=None,
    memory=None,
) -> Runtime:
    captured: list[MindContext] = []

    def default_mind(context: MindContext) -> None:
        captured.append(context)
        return None

    def default_resolve(intent, world, perception):
        raise AssertionError("resolver should not be called")

    runtime = Runtime(
        mind=mind or default_mind,
        resolve=resolve or default_resolve,
        character_id="character",
        location="room",
        state=state,
        memory=memory,
    )
    runtime.captured_contexts = captured  # type: ignore[attr-defined]
    return runtime


def test_receive_user_message_stores_testimony_fact() -> None:
    runtime = make_runtime()

    event = runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        location="room",
        at=SimTime(0),
        event_id="user-1",
    )

    assert event.kind is EventKind.USER_MESSAGE
    fact = runtime.world.fact("message:user-1")
    assert fact is not None
    assert fact.text == "hello"
    assert fact.audience == frozenset({"character"})
    assert runtime.events[-1] is event


def test_run_turn_builds_context_without_world_access() -> None:
    runtime = make_runtime()
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        at=SimTime(0),
        event_id="user-1",
    )

    result = runtime.run_turn()

    assert result.intent is None
    context = runtime.captured_contexts[0]
    payload = context.to_payload()
    assert set(payload) == {"viewer", "now", "perception", "state", "memories", "working"}
    assert "hello" in context.perception.render()
    assert not hasattr(context, "world")
    assert not hasattr(context, "events")
    assert not hasattr(context, "audit")


def test_accepted_action_is_scheduled_and_completed_at_expected_time() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="reply",
            at=context.now,
            target="alex",
            expected_duration_seconds=5,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        reply = WorldFact(
            id="reply-1",
            subject="message:character",
            text="hello back",
            value={"sender": "character", "recipient": "alex"},
            audience=frozenset({"alex"}),
            location="room",
            at=SimTime(5),
        )
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="hello back",
            reason="private reason",
            world_delta=WorldDelta(changes={"reply-1": reply}),
            state_delta=StateDelta(needs={"social": 0.6}),
            confidence=0.9,
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        at=SimTime(0),
        event_id="user-1",
    )

    turn = runtime.run_turn()
    assert turn.status is ActionStatus.ACCEPTED
    assert turn.intent is not None
    assert turn.event_id is not None
    assert runtime.world.fact("reply-1") is None
    assert "social" not in runtime.state.needs
    early_memories = runtime.memory.query(MemoryQuery(text="hello back", now=SimTime(0)))
    assert not any(hit.record.id.startswith("action:") for hit in early_memories)

    after_four = runtime.advance(4)
    assert not any(event.kind is EventKind.ACTION_RESULT for event in after_four)

    after_one = runtime.advance(1)
    results = [event for event in after_one if event.kind is EventKind.ACTION_RESULT]
    assert len(results) == 1
    assert results[0].at == SimTime(5)
    assert runtime.world.fact("reply-1") is not None
    assert runtime.state.needs["social"] == pytest.approx(0.6)

    social_changes = [change for change in runtime.audit if change.path == "needs.social"]
    assert social_changes
    assert social_changes[-1].source == "action:intent-1"
    assert social_changes[-1].reason == "private reason"
    assert social_changes[-1].caused_by == "intent-1"

    memories = runtime.memory.query(MemoryQuery(text="hello back", now=SimTime(5)))
    action_memories = [hit for hit in memories if hit.record.id == "action:intent-1"]
    assert action_memories
    assert action_memories[0].record.content == "hello back"
    assert results[0].id in action_memories[0].record.source_ids

    assert "private reason" not in turn.feedback
    assert not hasattr(turn, "reason")


def test_rejected_action_emits_immediate_feedback() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="leave",
            at=context.now,
            expected_duration_seconds=10,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.REJECTED,
            feedback="the door is locked",
            reason="engine only",
        )

    runtime = make_runtime(mind=mind, resolve=resolve)

    turn = runtime.run_turn()

    assert turn.status is ActionStatus.REJECTED
    result = [event for event in runtime.events if event.kind is EventKind.ACTION_RESULT]
    assert len(result) == 1
    assert result[0].at == SimTime(0)
    assert result[0].payload["feedback"] == "the door is locked"
    advanced = runtime.advance(10)
    assert not any(event.kind is EventKind.ACTION_RESULT for event in advanced)


def test_zero_duration_action_completes_via_dispatch_due() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="you see the desk",
            state_delta=StateDelta(attention={"desk": 0.7}),
        )

    runtime = make_runtime(mind=mind, resolve=resolve)

    turn = runtime.run_turn()
    assert turn.status is ActionStatus.ACCEPTED

    dispatched = runtime.dispatch_due()
    assert any(event.kind is EventKind.ACTION_RESULT for event in dispatched)
    assert runtime.state.attention["desk"] == pytest.approx(0.7)


def test_body_drift_goes_through_coordinator() -> None:
    def unused_resolve(intent, world, perception):
        raise AssertionError("resolver should not be called")

    runtime = Runtime(
        mind=lambda context: None,
        resolve=unused_resolve,
        character_id="character",
        state=CharacterState(
            body=BodyState(heart_rate=100, arousal=0.4, fatigue=0.2, breathing_rate=20)
        ),
    )

    runtime.advance(3600)

    assert runtime.state.body.fatigue > 0.2
    assert runtime.state.body.heart_rate < 100.0
    assert any(change.source == "body" for change in runtime.audit)
    assert any(event.kind is EventKind.STATE_CHANGE for event in runtime.events)


def test_apply_world_delta_logs_only_real_changes() -> None:
    runtime = make_runtime()
    fact = WorldFact(id="fact-1", subject="desk", text="the desk is tidy")

    runtime.apply_world_delta(WorldDelta(changes={"fact-1": fact}))
    assert runtime.world.fact("fact-1") == fact
    world_events = [event for event in runtime.events if event.kind is EventKind.WORLD_EVENT]
    assert len(world_events) == 1

    runtime.apply_world_delta(WorldDelta(changes={"fact-1": fact}))
    assert len([event for event in runtime.events if event.kind is EventKind.WORLD_EVENT]) == 1


def test_vertical_slice_rejects_hidden_information() -> None:
    captured: dict[str, MindContext] = {}

    def mind(context: MindContext) -> ActionIntent:
        captured["context"] = context
        return ActionIntent(
            actor="character",
            description="reply",
            at=context.now,
            target="alex",
            expected_duration_seconds=5,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        assert world.fact("secret") is not None
        assert "bob secret" not in perception.render()
        reply = WorldFact(
            id="reply-1",
            subject="message:character",
            text="hello back",
            value={"sender": "character", "recipient": "alex"},
            audience=frozenset({"alex"}),
            location="room",
            at=SimTime(5),
        )
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="hello back",
            reason="private reason",
            world_delta=WorldDelta(changes={"reply-1": reply}),
            state_delta=StateDelta(needs={"social": 0.6}),
            confidence=0.9,
        )

    memory = InMemoryMemoryStore()
    memory.add(
        MemoryRecord(
            id="prior",
            kind=MemoryKind.EVENT,
            content="hello earlier memory",
            at=SimTime(0),
        )
    )
    runtime = Runtime(
        mind=mind,
        resolve=resolve,
        character_id="character",
        location="room",
        memory=memory,
    )
    runtime.apply_world_delta(
        WorldDelta(
            changes={
                "secret": WorldFact(
                    id="secret",
                    subject="secret",
                    text="engine secret 4821",
                    audience="engine",
                ),
                "bob": WorldFact(
                    id="bob",
                    subject="bob",
                    text="bob secret",
                    audience=frozenset({"bob"}),
                ),
            }
        ),
        at=SimTime(0),
    )
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        location="room",
        at=SimTime(0),
        event_id="user-1",
    )

    turn = runtime.run_turn()
    context = captured["context"]
    payload = str(context.to_payload())

    assert "hello" in turn.perception.render()
    assert "hello earlier memory" in [hit.record.content for hit in turn.memories]
    assert "hello earlier memory" in [hit.record.content for hit in turn.working]
    assert "4821" not in turn.perception.render()
    assert "4821" not in payload
    assert "bob secret" not in turn.perception.render()
    assert "private reason" not in payload
    assert "private reason" not in repr(context)

    runtime.advance(4)
    runtime.advance(1)
    assert runtime.world.fact("reply-1") is not None
    assert runtime.state.needs["social"] == pytest.approx(0.6)

    for record in runtime.memory.records():
        assert "4821" not in record.content
        assert "bob secret" not in record.content
        assert "private reason" not in record.content


def test_replay_projection_is_deterministic() -> None:
    def run_script() -> tuple[object, object, object]:
        memory = InMemoryMemoryStore()
        memory.add(
            MemoryRecord(
                id="prior",
                kind=MemoryKind.EVENT,
                content="hello earlier memory",
                at=SimTime(0),
            )
        )

        def mind(context: MindContext) -> ActionIntent:
            return ActionIntent(
                actor="character",
                description="reply",
                at=context.now,
                target="alex",
                expected_duration_seconds=5,
                id="intent-1",
            )

        def resolve(intent, world, perception):
            reply = WorldFact(
                id="reply-1",
                subject="message:character",
                text="hello back",
                value={"sender": "character", "recipient": "alex"},
                audience=frozenset({"alex"}),
                location="room",
                at=SimTime(5),
            )
            return ActionResolution(
                status=ActionStatus.ACCEPTED,
                feedback="hello back",
                reason="private reason",
                world_delta=WorldDelta(changes={"reply-1": reply}),
                state_delta=StateDelta(needs={"social": 0.6}),
                confidence=0.9,
            )

        runtime = Runtime(
            mind=mind,
            resolve=resolve,
            character_id="character",
            location="room",
            memory=memory,
        )
        runtime.receive_user_message(
            sender="alex",
            recipient="character",
            text="hello",
            location="room",
            at=SimTime(0),
            event_id="user-1",
        )
        runtime.run_turn()
        runtime.advance(4)
        runtime.advance(1)

        event_projection = tuple(
            (
                event.id,
                event.kind.value,
                event.at.seconds,
                event.source,
                event.actor,
                event.caused_by,
            )
            for event in runtime.events
        )
        state_projection = (
            runtime.state.body,
            dict(runtime.state.needs),
            dict(runtime.state.attention),
            {key: dict(value) for key, value in runtime.state.relationships.items()},
            runtime.state.version,
        )
        memory_projection = tuple(
            (record.id, record.kind.value, record.content, record.at.seconds, record.source_ids)
            for record in runtime.memory.records()
        )
        return event_projection, state_projection, memory_projection

    assert run_script() == run_script()


def test_wall_clock_driver_can_drive_runtime() -> None:
    wall = [0.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])

    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="reply",
            at=context.now,
            expected_duration_seconds=60,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="done",
            state_delta=StateDelta(needs={"social": 0.6}),
        )

    runtime = Runtime(
        mind=mind,
        resolve=resolve,
        character_id="character",
        driver=driver,
    )
    runtime.run_turn()

    wall[0] = 120.0
    events = runtime.tick()

    results = [event for event in events if event.kind is EventKind.ACTION_RESULT]
    assert len(results) == 1
    assert results[0].at == SimTime(60)
    assert runtime.state.needs["social"] == pytest.approx(0.6)
    assert runtime.tick() == ()
    with pytest.raises(TypeError):
        runtime.advance(1)


def test_drift_is_baseline_before_pending_suggestion() -> None:
    runtime = make_runtime()
    runtime.coordinator.submit(
        StateSuggestion(
            source="bg",
            reason="need",
            confidence=0.9,
            at=SimTime(50),
            delta=StateDelta(body={"fatigue": 0.9}),
        )
    )

    runtime.advance(100)

    assert runtime.state.body.fatigue == pytest.approx(0.9 + 50 / 43200)
    assert runtime.coordinator.pending_count == 0
    assert any(change.source == "bg" and change.at == SimTime(50) for change in runtime.audit)


def test_empty_drift_still_commits_pending_suggestion() -> None:
    runtime = make_runtime(
        state=CharacterState(
            body=BodyState(heart_rate=72, arousal=0.0, fatigue=1.0, breathing_rate=14)
        )
    )
    runtime.coordinator.submit(
        StateSuggestion(
            source="bg",
            reason="need",
            confidence=0.9,
            at=SimTime(10),
            delta=StateDelta(needs={"social": 0.8}),
        )
    )

    runtime.advance(3600)

    assert runtime.state.needs["social"] == pytest.approx(0.8)
    assert runtime.coordinator.pending_count == 0
    assert any(change.source == "bg" for change in runtime.audit)


def test_concurrent_completions_are_batched() -> None:
    calls = {"count": 0}

    def mind(context: MindContext) -> ActionIntent:
        calls["count"] += 1
        return ActionIntent(
            actor="character",
            description="reply",
            at=context.now,
            expected_duration_seconds=10,
            id=f"intent-{calls['count']}",
        )

    def resolve(intent, world, perception):
        if intent.id == "intent-1":
            confidence, value = 0.9, 0.6
        else:
            confidence, value = 0.1, 0.2
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="ok",
            reason="r",
            state_delta=StateDelta(needs={"social": value}),
            confidence=confidence,
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.run_turn()
    runtime.run_turn()

    runtime.advance(10)

    assert runtime.state.needs["social"] == pytest.approx(0.6)
    social_changes = [change for change in runtime.audit if change.path == "needs.social"]
    assert [change.source for change in social_changes] == ["action:intent-1"]


def test_drift_does_not_adjust_event_state_at_same_time() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="exert",
            at=context.now,
            expected_duration_seconds=100,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="done",
            state_delta=StateDelta(body={"heart_rate": 180}),
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.run_turn()
    runtime.advance(100)

    assert runtime.state.body.heart_rate == 180.0


def test_whitespace_resolution_reason_is_safe() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="ok",
            reason="   ",
            state_delta=StateDelta(needs={"social": 0.5}),
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.run_turn()
    runtime.dispatch_due()

    assert runtime.state.needs["social"] == pytest.approx(0.5)


def test_run_turn_commits_due_suggestions_before_context() -> None:
    runtime = make_runtime()
    runtime.coordinator.submit(
        StateSuggestion(
            source="bg",
            reason="need",
            confidence=0.9,
            at=SimTime(0),
            delta=StateDelta(needs={"social": 0.8}),
        )
    )

    runtime.run_turn()

    context = runtime.captured_contexts[0]
    assert context.state.needs["social"] == pytest.approx(0.8)


def test_escaped_perception_memory_matches_cue_across_turns() -> None:
    runtime = make_runtime()
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="\nhello",
        event_id="user-1",
    )

    runtime.run_turn()
    turn = runtime.run_turn()

    assert any("message:alex" in hit.record.content for hit in turn.memories)


def test_same_timestamp_completion_batches_with_background() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="ok",
            reason="r",
            state_delta=StateDelta(needs={"social": 0.2}),
            confidence=0.1,
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.advance(10)
    runtime.run_turn()
    runtime.coordinator.submit(
        StateSuggestion(
            source="bg",
            reason="r",
            confidence=0.9,
            at=SimTime(10),
            delta=StateDelta(needs={"social": 0.8}),
        )
    )

    runtime.advance(1)

    assert runtime.state.needs["social"] == pytest.approx(0.8)
    social_changes = [change for change in runtime.audit if change.path == "needs.social"]
    assert [change.source for change in social_changes] == ["bg"]


def test_run_turn_dispatches_due_before_building_context() -> None:
    calls = {"count": 0}
    captured: dict[str, MindContext] = {}

    def mind(context: MindContext) -> ActionIntent | None:
        calls["count"] += 1
        captured["context"] = context
        if calls["count"] == 1:
            return ActionIntent(
                actor="character",
                description="look",
                at=context.now,
                expected_duration_seconds=0,
                id="intent-1",
            )
        return None

    def resolve(intent, world, perception):
        return ActionResolution(
            status=ActionStatus.ACCEPTED,
            feedback="ok",
            reason="r",
            state_delta=StateDelta(needs={"social": 0.2}),
            confidence=0.1,
        )

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.advance(10)
    runtime.run_turn()
    runtime.coordinator.submit(
        StateSuggestion(
            source="bg",
            reason="r",
            confidence=0.9,
            at=SimTime(10),
            delta=StateDelta(needs={"social": 0.8}),
        )
    )

    runtime.run_turn()

    assert runtime.state.needs["social"] == pytest.approx(0.8)
    assert captured["context"].state.needs["social"] == pytest.approx(0.8)


def test_world_delta_invalid_source_is_atomic() -> None:
    runtime = make_runtime()
    fact = WorldFact(id="fact-1", subject="desk", text="desk")
    before_events = len(runtime.events)

    with pytest.raises(ValueError):
        runtime.apply_world_delta(WorldDelta(changes={"fact-1": fact}), source="   ")

    assert runtime.world.fact("fact-1") is None
    assert len(runtime.events) == before_events


def test_world_delta_reports_only_actual_changes() -> None:
    runtime = make_runtime()
    old = WorldFact(id="old", subject="desk", text="old")
    new = WorldFact(id="new", subject="desk", text="new")
    runtime.apply_world_delta(WorldDelta(changes={"old": old}))

    runtime.apply_world_delta(WorldDelta(changes={"old": None, "missing": None, "new": new}))

    world_event = [event for event in runtime.events if event.kind is EventKind.WORLD_EVENT][-1]
    assert world_event.payload["changed"] == ("new", "old")


def test_duplicate_pending_action_id_is_rejected() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=10,
            id="same-id",
        )

    def resolve(intent, world, perception):
        return ActionResolution(status=ActionStatus.ACCEPTED, feedback="ok")

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.run_turn()
    events_before = runtime.events
    records_before = runtime.memory.records()

    with pytest.raises(ValueError):
        runtime.run_turn()

    assert runtime.events == events_before
    assert runtime.memory.records() == records_before


def test_intent_time_must_match_clock() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now + 1,
            expected_duration_seconds=0,
            id="intent-late",
        )

    def resolve(intent, world, perception):
        raise AssertionError("resolver should not be called")

    runtime = make_runtime(mind=mind, resolve=resolve)

    with pytest.raises(ValueError):
        runtime.run_turn()

    assert runtime.events == ()
    assert runtime.memory.records() == ()


def test_completed_action_id_cannot_be_reused() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="same-id",
        )

    def resolve(intent, world, perception):
        return ActionResolution(status=ActionStatus.ACCEPTED, feedback="ok")

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.run_turn()
    runtime.dispatch_due()
    records_before = runtime.memory.records()

    with pytest.raises(ValueError):
        runtime.run_turn()

    assert runtime.memory.records() == records_before


def test_actual_completion_time_comes_from_driver() -> None:
    wall = [0.0]
    clock = SimClock()
    driver = WallClockDriver(clock, now=lambda: wall[0])

    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="reply",
            at=context.now,
            expected_duration_seconds=5,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        wall[0] = 10.0
        return ActionResolution(status=ActionStatus.ACCEPTED, feedback="done")

    runtime = Runtime(
        mind=mind,
        resolve=resolve,
        character_id="character",
        driver=driver,
    )

    turn = runtime.run_turn()
    pending_results = [
        event for event in runtime.clock.pending() if event.kind is EventKind.ACTION_RESULT
    ]

    assert turn.status is ActionStatus.ACCEPTED
    assert len(pending_results) == 1
    assert pending_results[0].at == SimTime(10)
    assert pending_results[0].payload["expected_completion_at"] == 5
    assert pending_results[0].payload["actual_completion_at"] == 10
    assert runtime.clock.now == SimTime(0)

    wall[0] = 10.0
    dispatched = runtime.tick()
    results = [event for event in dispatched if event.kind is EventKind.ACTION_RESULT]
    assert results[0].at == SimTime(10)


def test_future_user_message_is_rejected() -> None:
    runtime = make_runtime()

    with pytest.raises(ValueError):
        runtime.receive_user_message(
            sender="alex",
            recipient="character",
            text="future",
            at=SimTime(10),
        )

    assert runtime.events == ()
    assert len(runtime.world.facts) == 0


def test_future_world_fact_is_rejected() -> None:
    runtime = make_runtime()
    fact = WorldFact(id="future", subject="desk", text="future", at=SimTime(10))

    with pytest.raises(ValueError):
        runtime.apply_world_delta(
            WorldDelta(changes={"future": fact}),
            at=SimTime(0),
        )

    assert runtime.world.fact("future") is None
    assert runtime.events == ()


def test_resolver_exception_leaves_no_partial_turn() -> None:
    calls = {"count": 0}

    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError("resolver failed")
        return ActionResolution(status=ActionStatus.ACCEPTED, feedback="ok")

    runtime = make_runtime(mind=mind, resolve=resolve)

    with pytest.raises(RuntimeError):
        runtime.run_turn()
    assert runtime.events == ()
    assert runtime.memory.records() == ()

    turn = runtime.run_turn()
    assert turn.status is ActionStatus.ACCEPTED
    assert any(event.kind is EventKind.ACTION_INTENT for event in runtime.events)


def test_action_actor_must_match_character() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="other",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-1",
        )

    def resolve(intent, world, perception):
        raise AssertionError("resolver should not be called")

    runtime = make_runtime(mind=mind, resolve=resolve)

    with pytest.raises(ValueError):
        runtime.run_turn()
    assert runtime.events == ()
    assert runtime.memory.records() == ()


def test_action_id_cannot_reuse_user_event_id() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="shared",
        )

    def resolve(intent, world, perception):
        raise AssertionError("resolver should not be called")

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        event_id="shared",
    )

    with pytest.raises(ValueError):
        runtime.run_turn()
    assert [event.kind for event in runtime.events] == [EventKind.USER_MESSAGE]
    assert runtime.memory.records() == ()


def test_event_ids_are_unique_with_explicit_ids() -> None:
    def mind(context: MindContext) -> ActionIntent:
        return ActionIntent(
            actor="character",
            description="look",
            at=context.now,
            expected_duration_seconds=0,
            id="intent-9",
        )

    def resolve(intent, world, perception):
        return ActionResolution(status=ActionStatus.ACCEPTED, feedback="ok")

    runtime = make_runtime(mind=mind, resolve=resolve)
    runtime.receive_user_message(
        sender="alex",
        recipient="character",
        text="hello",
        event_id="intent-1",
    )
    runtime.run_turn()
    runtime.dispatch_due()

    ids = [event.id for event in runtime.events]
    assert len(ids) == len(set(ids))
    with pytest.raises(ValueError):
        runtime.receive_user_message(
            sender="alex",
            recipient="character",
            text="again",
            event_id="intent-1",
        )
