"""Pattern Studio: a sidebar panel shipped with the integration.

The panel is a plain web component (frontend/pattern-studio.js, no build
step) that talks to the WebSocket commands in websocket.py. It is visible to
every user; each user can hide it from the sidebar in their profile.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import DOMAIN

FRONTEND_DIR = Path(__file__).parent / "frontend"
STATIC_URL = f"/{DOMAIN}_static"
PANEL_URL_PATH = "pattern-studio"
WEBCOMPONENT = "lovense-pattern-studio"
MODULE = "pattern-studio.js"


def _module_hash() -> str:
    return hashlib.sha256((FRONTEND_DIR / MODULE).read_bytes()).hexdigest()[:12]


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Serve the frontend files and add the sidebar entry."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=True)]
    )
    # the content hash busts browser caches whenever the module changes
    version = await hass.async_add_executor_job(_module_hash)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=WEBCOMPONENT,
        sidebar_title="Pattern Studio",
        sidebar_icon="mdi:sine-wave",
        module_url=f"{STATIC_URL}/{MODULE}?v={version}",
        require_admin=False,
        config={"domain": DOMAIN},
    )
