"""Agent presence tracking with heartbeat and idle detection."""
import time
from dataclasses import dataclass, field
from enum import Enum

class PresenceState(Enum):
    ONLINE = "online"
    AWAY = "away"
    IDLE = "idle"
    OFFLINE = "offline"

@dataclass
class PresenceEntry:
    agent: str
    state: PresenceState = PresenceState.OFFLINE
    last_seen: float = field(default_factory=time.time)
    last_active: float = field(default_factory=time.time)
    room: str = ""
    metadata: dict = field(default_factory=dict)

class PresenceTracker:
    def __init__(self, idle_timeout: float = 300.0, away_timeout: float = 600.0,
                 offline_timeout: float = 1800.0):
        self.idle_timeout = idle_timeout
        self.away_timeout = away_timeout
        self.offline_timeout = offline_timeout
        self._entries: dict[str, PresenceEntry] = {}

    def heartbeat(self, agent: str, room: str = "") -> PresenceEntry:
        now = time.time()
        if agent not in self._entries:
            entry = PresenceEntry(agent=agent, state=PresenceState.ONLINE, room=room)
        else:
            entry = self._entries[agent]
            if entry.state == PresenceState.OFFLINE:
                entry.state = PresenceState.ONLINE
            if room:
                entry.room = room
        entry.last_seen = now
        entry.last_active = now
        self._entries[agent] = entry
        return entry

    def get_state(self, agent: str) -> PresenceState:
        entry = self._entries.get(agent)
        if not entry:
            return PresenceState.OFFLINE
        return self._evaluate_state(entry)

    def _evaluate_state(self, entry: PresenceEntry) -> PresenceState:
        now = time.time()
        since_seen = now - entry.last_seen
        since_active = now - entry.last_active
        if since_seen > self.offline_timeout:
            return PresenceState.OFFLINE
        if since_active > self.away_timeout:
            return PresenceState.AWAY
        if since_active > self.idle_timeout:
            return PresenceState.IDLE
        return PresenceState.ONLINE

    def set_idle(self, agent: str):
        if agent in self._entries:
            self._entries[agent].state = PresenceState.IDLE

    def set_away(self, agent: str):
        if agent in self._entries:
            self._entries[agent].state = PresenceState.AWAY

    def disconnect(self, agent: str):
        if agent in self._entries:
            self._entries[agent].state = PresenceState.OFFLINE

    def online_in_room(self, room: str) -> list[str]:
        now = time.time()
        return [a for a, e in self._entries.items()
                if e.room == room and self._evaluate_state(e) in
                (PresenceState.ONLINE, PresenceState.IDLE, PresenceState.AWAY)]

    def all_by_state(self) -> dict[str, list[str]]:
        result = {s.value: [] for s in PresenceState}
        for agent, entry in self._entries.items():
            state = self._evaluate_state(entry)
            result[state.value].append(agent)
        return result

    def tick(self) -> list[tuple[str, str, str]]:
        """Returns list of (agent, old_state, new_state) transitions."""
        transitions = []
        for agent, entry in self._entries.items():
            old = entry.state
            new = self._evaluate_state(entry)
            if old != new:
                entry.state = new
                transitions.append((agent, old.value, new.value))
        return transitions

    @property
    def stats(self) -> dict:
        by_state = self.all_by_state()
        return {**{f"{k}_count": len(v) for k, v in by_state.items()},
                "total_tracked": len(self._entries),
                "timeouts": {"idle": self.idle_timeout, "away": self.away_timeout,
                           "offline": self.offline_timeout}}
