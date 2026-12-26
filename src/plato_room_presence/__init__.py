"""Room presence — online/offline/away/idle presence tracking with heartbeat.
Part of the PLATO framework."""
from .presence import (
    ActivityType,
    AgentPresence,
    PresenceEvent,
    PresenceState,
    RoomPresence,
)

__version__ = "0.1.0"
__all__ = [
    "ActivityType",
    "AgentPresence",
    "PresenceEvent",
    "PresenceState",
    "RoomPresence",
]
