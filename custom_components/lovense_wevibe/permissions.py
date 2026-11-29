"""Who may drive a toy or change the shared pattern library.

Home Assistant checks entity permissions for entity actions on its own; the
integration's own actions and Pattern Studio's WebSocket commands target
devices, so they check here. A user may drive a toy when they may control
one of its entities (every regular user may; a read-only user may not), and
change the shared library when they may control entities at all. Stopping is
never refused: it only makes things safer.
"""

from __future__ import annotations

from homeassistant.auth.models import User
from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN


def can_control(hass: HomeAssistant, user: User | None, device_id: str) -> bool:
    """Whether ``user`` may drive the toy (None: an automation or the system)."""
    if user is None or user.is_admin:
        return True
    return any(
        entry.platform == DOMAIN and user.permissions.check_entity(entry.entity_id, POLICY_CONTROL)
        for entry in er.async_entries_for_device(er.async_get(hass), device_id)
    )


def can_edit_library(user: User | None) -> bool:
    """Whether ``user`` may add, rename or delete shared patterns."""
    if user is None or user.is_admin:
        return True
    return user.permissions.access_all_entities(POLICY_CONTROL)


def require_control(hass: HomeAssistant, user: User | None, device_ids: list[str]) -> None:
    for device_id in device_ids:
        if not can_control(hass, user, device_id):
            raise Unauthorized(permission=POLICY_CONTROL)


def require_library(user: User | None) -> None:
    if not can_edit_library(user):
        raise Unauthorized(permission=POLICY_CONTROL)
