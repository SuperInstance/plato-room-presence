"""Tests for plato-room-presence — joins, states, typing indicators and idle detection."""
import time

import pytest

from plato_room_presence import (
    ActivityType,
    AgentPresence,
    PresenceState,
    RoomPresence,
)


@pytest.fixture
def presence():
    return RoomPresence()


def test_join_creates_presence(presence):
    p = presence.join("agent1", "room1")
    assert isinstance(p, AgentPresence)
    assert p.agent == "agent1"
    assert p.room == "room1"
    assert p.state is PresenceState.ONLINE


def test_join_is_idempotent(presence):
    first = presence.join("agent1", "room1")
    assert presence.join("agent1", "room1") is first


def test_leave_removes_presence(presence):
    presence.join("agent1", "room1")
    assert presence.leave("agent1", "room1") is True
    assert presence.leave("agent1", "room1") is False
    assert presence.get("agent1", "room1") is None


def test_update_activity_sets_online(presence):
    p = presence.join("agent1", "room1")
    p.state = PresenceState.AWAY
    updated = presence.update_activity("agent1", "room1")
    assert updated.state is PresenceState.ONLINE


def test_update_activity_on_message_stamps_last_message(presence):
    presence.join("agent1", "room1")
    p = presence.update_activity("agent1", "room1", activity="message")
    assert p.last_message > 0


def test_update_activity_joins_implicitly(presence):
    p = presence.update_activity("agent2", "room1")
    assert p.agent == "agent2"


def test_unknown_activity_becomes_custom(presence):
    presence.join("agent1", "room1")
    presence.update_activity("agent1", "room1", activity="teleport")
    feed = presence.activity_feed()
    assert feed[0].activity is ActivityType.CUSTOM


def test_set_state(presence):
    presence.join("agent1", "room1")
    assert presence.set_state("agent1", "room1", "dnd", "busy") is True
    p = presence.get("agent1", "room1")
    assert p.state is PresenceState.DND
    assert p.status_message == "busy"


def test_set_state_requires_presence(presence):
    assert presence.set_state("nobody", "room1", "online") is False


def test_set_typing(presence):
    presence.join("agent1", "room1")
    assert presence.set_typing("agent1", "room1", True) is True
    p = presence.get("agent1", "room1")
    assert p.is_typing is True
    assert p.typing_since > 0
    presence.set_typing("agent1", "room1", False)
    assert p.is_typing is False
    assert p.typing_since == 0.0


def test_typing_callback_is_notified(presence):
    seen = []
    presence.on_typing("room1", lambda agent, room, typing: seen.append((agent, room, typing)))
    presence.join("agent1", "room1")
    presence.set_typing("agent1", "room1", True)
    assert seen == [("agent1", "room1", True)]


def test_join_callback_is_notified(presence):
    seen = []
    presence.on_join(lambda agent, room: seen.append((agent, room)))
    presence.join("agent1", "room1")
    assert seen == [("agent1", "room1")]


def test_failing_callback_does_not_propagate(presence):
    def boom(agent, room):
        raise RuntimeError("nope")

    presence.on_join(boom)
    presence.join("agent1", "room1")
    assert presence.get("agent1", "room1") is not None


def test_room_occupants_excludes_offline(presence):
    presence.join("agent1", "room1")
    presence.join("agent2", "room1")
    presence.set_state("agent2", "room1", "offline")
    assert [p.agent for p in presence.room_occupants("room1")] == ["agent1"]


def test_room_online_includes_idle(presence):
    presence.join("agent1", "room1")
    presence.set_state("agent1", "room1", "idle")
    assert [p.agent for p in presence.room_online("room1")] == ["agent1"]


def test_typing_in_room(presence):
    presence.join("agent1", "room1")
    presence.set_typing("agent1", "room1", True)
    assert presence.typing_in_room("room1") == ["agent1"]


def test_stale_typing_is_not_reported(presence):
    p = presence.join("agent1", "room1")
    p.is_typing = True
    p.typing_since = time.time() - 30
    assert presence.typing_in_room("room1") == []


def test_tick_idle_marks_idle(presence):
    p = presence.join("agent1", "room1")
    p.last_activity = time.time() - 400
    changed = presence.tick_idle()
    assert p.state is PresenceState.IDLE
    assert "agent1:room1" in changed


def test_tick_idle_marks_away(presence):
    p = presence.join("agent1", "room1")
    p.last_activity = time.time() - 2000
    presence.tick_idle()
    assert p.state is PresenceState.AWAY


def test_tick_idle_skips_dnd(presence):
    p = presence.join("agent1", "room1")
    presence.set_state("agent1", "room1", "dnd")
    p.last_activity = time.time() - 2000
    presence.tick_idle()
    assert p.state is PresenceState.DND


def test_agent_rooms(presence):
    presence.join("agent1", "room1")
    presence.join("agent1", "room2")
    assert sorted(presence.agent_rooms("agent1")) == ["room1", "room2"]


def test_activity_feed_is_newest_first(presence):
    presence.join("agent1", "room1")
    presence.update_activity("agent1", "room1")
    feed = presence.activity_feed()
    assert feed[0].activity is ActivityType.MESSAGE


def test_activity_feed_filters_by_room(presence):
    presence.join("agent1", "room1")
    presence.join("agent2", "room2")
    assert all(e.room == "room1" for e in presence.activity_feed(room="room1"))


def test_activity_feed_respects_limit(presence):
    for i in range(5):
        presence.join(f"agent{i}", "room1")
    assert len(presence.activity_feed(limit=2)) == 2


def test_stats(presence):
    presence.join("agent1", "room1")
    presence.join("agent2", "room1")
    stats = presence.stats
    assert stats["agents"] == 2
    assert stats["rooms"] == 1
    assert stats["states"] == {"online": 2}
