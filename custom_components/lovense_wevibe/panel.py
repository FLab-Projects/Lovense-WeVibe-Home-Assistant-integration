"""Pattern Studio: a sidebar panel shipped with the integration.

The panel is a plain web component (frontend/pattern-studio.js, no build
step) that talks to the WebSocket commands in websocket.py. It is visible to
every user; each user can hide it from the sidebar in their profile. The
same files provide a dashboard card, custom:lovense-toy-card.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from homeassistant.components import panel_custom
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.loader import async_get_integration

from .const import DOMAIN

FRONTEND_DIR = Path(__file__).parent / "frontend"
STATIC_URL = f"/{DOMAIN}_static"
PANEL_URL_PATH = "pattern-studio"
WEBCOMPONENT = "lovense-pattern-studio"
MODULE = "pattern-studio.js"
CARD_MODULE = "lovense-toy-card.js"


def _frontend_hash() -> str:
    digest = hashlib.sha256()
    for path in sorted(FRONTEND_DIR.glob("*.js")):
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


async def async_setup_panel(hass: HomeAssistant) -> None:
    """Serve the frontend files and add the sidebar entry."""
    # No long-lived cache headers: the panel's modules import each other by
    # plain relative URLs, so browsers must revalidate them (ETag). The entry
    # module carries a content hash of every file.
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(FRONTEND_DIR), cache_headers=False)]
    )
    version = await hass.async_add_executor_job(_frontend_hash)
    integration = await async_get_integration(hass, DOMAIN)  # the version in the credits
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL_PATH,
        webcomponent_name=WEBCOMPONENT,
        sidebar_title="Pattern Studio",
        sidebar_icon="mdi:sine-wave",
        module_url=f"{STATIC_URL}/{MODULE}?v={version}",
        require_admin=False,
        config={"domain": DOMAIN, "version": integration.version and str(integration.version)},
    )
    # the dashboard card (custom:lovense-toy-card) on every dashboard
    add_extra_js_url(hass, f"{STATIC_URL}/{CARD_MODULE}?v={version}")
