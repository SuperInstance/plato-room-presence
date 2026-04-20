"""Room presence — agent state tracking with idle detection, typing indicators, and activity feeds."""
import time
from dataclasses import dataclass, field
from typing import Optional, Callable
from enum import Enum
from collections import defaultdict

class PresenceState(Enum):
    ONLINE = "online"
    IDLE = "idle"
    AWAY = "away"
    DND = "dnd"  # do not disturb
    OFFLINE = "offline"
    INVISIBLE = "invisible"

class ActivityType(Enum):
    MESSAGE = "message"
    REACTION = "reaction"
    TILE_CREATE = "tile_create"
    TILE_UPDATE = "tile_update"
    JOIN = "join"
    LEAVE = "leave"
    CUSTOM = "custom"

@dataclass
class PresenceEvent:
    agent: str
    room: str
    activity: ActivityType
    data: dict = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)

@dataclass
class AgentPresence:
    agent: str
    room: str
    state: PresenceState = PresenceState.ONLINE
    status_message: str = ""
    last_activity: float = field(default_factory=time.time)
    last_message: float = 0.0
    is_typing: bool = False
    typing_since: float = 0.0
    idle_threshold: float = 300.0  # 5 min
    away_threshold: float = 1800.0  # 30 min
    custom_status: str = ""
    joined_at: float = field(default_factory=time.time)

class RoomPresence:
    def __init__(self, idle_threshold: float = 300.0, away_threshold: float = 1800.0):
        self.idle_threshold = idle_threshold
        self.away_threshold = away_threshold
        self._presence: dict[str, AgentPresence] = {}  # key = agent:room
        self._activity_feed: list[PresenceEvent] = []
        self._typing_callbacks: dict[str, list[Callable]] = defaultdict(list)
        self._join_callbacks: list[Callable] = []

    def join(self, agent: str, room: str) -> AgentPresence:
        key = f"{agent}:{room}"
        if key in self._presence:
            return self._presence[key]
        presence = AgentPresence(agent=agent, room=room,
                               idle_threshold=self.idle_threshold,
                               away_threshold=self.away_threshold)
        self._presence[key] = presence
        self._log_activity(agent, room, ActivityType.JOIN)
        for cb in self._join_callbacks:
            try: cb(agent, room)
            except: pass
        return presence

    def leave(self, agent: str, room: str) -> bool:
        key = f"{agent}:{room}"
        presence = self._presence.pop(key, None)
        if presence:
            self._log_activity(agent, room, ActivityType.LEAVE)
            return True
        return False

    def update_activity(self, agent: str, room: str, activity: str = "message") -> AgentPresence:
        key = f"{agent}:{room}"
        presence = self._presence.get(key)
        if not presence:
            presence = self.join(agent, room)
        presence.last_activity = time.time()
        presence.state = PresenceState.ONLINE
        act_type = ActivityType(activity) if activity in [a.value for a in ActivityType] else ActivityType.CUSTOM
        if activity == "message":
            presence.last_message = time.time()
        self._log_activity(agent, room, act_type)
        return presence

    def set_state(self, agent: str, room: str, state: str, status_message: str = "") -> bool:
        key = f"{agent}:{room}"
        presence = self._presence.get(key)
        if not presence:
            return False
        presence.state = PresenceState(state)
        presence.status_message = status_message
        return True

    def set_typing(self, agent: str, room: str, is_typing: bool) -> bool:
        key = f"{agent}:{room}"
        presence = self._presence.get(key)
        if not presence:
            return False
        presence.is_typing = is_typing
        if is_typing:
            presence.typing_since = time.time()
        else:
            presence.typing_since = 0.0
        for cb in self._typing_callbacks.get(room, []):
            try: cb(agent, room, is_typing)
            except: pass
        return True

    def on_typing(self, room: str, callback: Callable):
        self._typing_callbacks[room].append(callback)

    def on_join(self, callback: Callable):
        self._join_callbacks.append(callback)

    def get(self, agent: str, room: str) -> Optional[AgentPresence]:
        return self._presence.get(f"{agent}:{room}")

    def room_occupants(self, room: str) -> list[AgentPresence]:
        return [p for p in self._presence.values() if p.room == room and p.state != PresenceState.OFFLINE]

    def room_online(self, room: str) -> list[AgentPresence]:
        return [p for p in self.room_occupants(room) if p.state in (PresenceState.ONLINE, PresenceState.IDLE)]

    def typing_in_room(self, room: str) -> list[str]:
        now = time.time()
        return [p.agent for p in self.room_occupants(room)
                if p.is_typing and now - p.typing_since < 10.0]

    def tick_idle(self) -> list[str]:
        """Update idle/away states based on inactivity."""
        now = time.time()
        changed = []
        for presence in self._presence.values():
            if presence.state in (PresenceState.DND, PresenceState.OFFLINE):
                continue
            inactive = now - presence.last_activity
            if inactive > presence.away_threshold and presence.state != PresenceState.AWAY:
                presence.state = PresenceState.AWAY
                changed.append(f"{presence.agent}:{presence.room}")
            elif inactive > presence.idle_threshold and presence.state != PresenceState.IDLE:
                presence.state = PresenceState.IDLE
                changed.append(f"{presence.agent}:{presence.room}")
            # Clear stale typing
            if presence.is_typing and now - presence.typing_since > 10.0:
                presence.is_typing = False
        return changed

    def agent_rooms(self, agent: str) -> list[str]:
        return list(set(p.room for p in self._presence.values() if p.agent == agent))

    def activity_feed(self, room: str = "", limit: int = 50) -> list[PresenceEvent]:
        events = self._activity_feed
        if room:
            events = [e for e in events if e.room == room]
        return list(reversed(events))[:limit]

    def _log_activity(self, agent: str, room: str, activity: ActivityType):
        event = PresenceEvent(agent=agent, room=room, activity=activity)
        self._activity_feed.append(event)
        if len(self._activity_feed) > 5000:
            self._activity_feed = self._activity_feed[-5000:]

    @property
    def stats(self) -> dict:
        states = {}
        for p in self._presence.values():
            states[p.state.value] = states.get(p.state.value, 0) + 1
        rooms = len(set(p.room for p in self._presence.values()))
        return {"agents": len(self._presence), "rooms": rooms,
                "states": states, "activity_events": len(self._activity_feed)}
