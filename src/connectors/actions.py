"""Connector action handlers"""

from __future__ import annotations

from src.connectors.cisco_duo.actions.enable_user import enable_user
from src.connectors.cisco_duo.actions.disable_user import disable_user


__all__ = ["enable_user", "disable_user"]
