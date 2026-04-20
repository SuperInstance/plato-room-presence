"""Room presence — online/offline/away/idle presence tracking with heartbeat.
Part of the PLATO framework."""
from .presence import PresenceTracker, PresenceState
__version__ = "0.1.0"
__all__ = ["PresenceTracker", "PresenceState"]
