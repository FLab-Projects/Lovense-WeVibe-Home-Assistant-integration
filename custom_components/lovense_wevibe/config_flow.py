"""Config flow: add a toy (discovered over Bluetooth) or the Buttplug server."""

from __future__ import annotations

import asyncio
import logging
import secrets
from typing import Any

from bleak.exc import BleakError
from homeassistant.components import bluetooth
from homeassistant.components.file_upload import process_uploaded_file
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_ADDRESS, CONF_NAME, CONF_PORT, CONF_URL
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector
import voluptuous as vol

from . import catalog, pattern_codec
from .const import (
    CONF_ADV_NAME,
    CONF_BRAND,
    CONF_ENTRY_TYPE,
    CONF_LOCAL_ONLY,
    CONF_MAX_LEVEL,
    CONF_MODEL_KEY,
    CONF_REQUIRE_TOKEN,
    CONF_TOKEN,
    DEFAULT_MAX_LEVEL,
    DEFAULT_SERVER_PORT,
    DOMAIN,
    ENTRY_TYPE_SERVER,
    ENTRY_TYPE_TOY,
    SERVER_UNIQUE_ID,
)
from .pattern_model import Pattern, PatternError
from .services import async_fetch, save_imported
from .toy import async_probe

CONF_FILE = "file"
CONF_FUNSCRIPT_MODE = "funscript_mode"

_LOGGER = logging.getLogger(__name__)


def _brand_of(info: bluetooth.BluetoothServiceInfoBleak) -> str | None:
    return catalog.detect_brand(info.name, info.manufacturer_data, info.service_uuids)


def server_url(port: int, token: str, require_token: bool) -> str:
    path = f"/{token}" if require_token else ""
    return f"ws://<home-assistant-ip>:{port}{path}"


class LovenseWeVibeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add toys and the optional Buttplug server."""

    VERSION = 1

    def __init__(self) -> None:
        self._address: str | None = None
        self._name: str | None = None
        self._brand: str | None = None
        self._probe_task: asyncio.Task[tuple[str | None, int | None]] | None = None
        self._probe_result: tuple[str | None, int | None] | None = None
        self._probe_error = ""
        #: the next probe_failed call comes from the progress step, not a retry
        self._probe_just_failed = False

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlowWithReload:
        if config_entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_SERVER:
            return ServerOptionsFlow()
        return ToyOptionsFlow()

    # -- entry points -------------------------------------------------------------

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["toy", "server"])

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        brand = _brand_of(discovery_info)
        if brand is None:
            return self.async_abort(reason="not_supported")
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._address = discovery_info.address
        self._name = discovery_info.name
        self._brand = brand
        self.context["title_placeholders"] = {"name": self._title}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_probe()
        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self._title, "address": self._address or ""},
        )

    async def async_step_toy(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Pick one of the supported toys Home Assistant currently sees."""
        configured = self._async_current_ids(include_ignore=False)
        found = {
            info.address: info
            for info in bluetooth.async_discovered_service_info(self.hass, connectable=True)
            if info.address not in configured and _brand_of(info) is not None
        }
        if user_input is not None:
            info = found.get(user_input[CONF_ADDRESS])
            if info is None:
                return self.async_abort(reason="no_devices_found")
            await self.async_set_unique_id(info.address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            self._address = info.address
            self._name = info.name
            self._brand = _brand_of(info)
            return await self.async_step_probe()
        if not found:
            return self.async_abort(reason="no_devices_found")
        options = [
            selector.SelectOptionDict(value=address, label=f"{info.name or address} ({address})")
            for address, info in found.items()
        ]
        return self.async_show_form(
            step_id="toy",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options, mode=selector.SelectSelectorMode.LIST
                        )
                    )
                }
            ),
        )

    # -- identification ----------------------------------------------------------------

    @property
    def _title(self) -> str:
        return self._name or self._address or "Toy"

    async def async_step_probe(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Connect once and identify the model (shown as a progress step)."""
        assert self._address is not None
        assert self._brand is not None
        if self._probe_task is None:
            self._probe_task = self.hass.async_create_task(
                async_probe(self.hass, self._address, self._brand, self._name)
            )
        if not self._probe_task.done():
            return self.async_show_progress(
                step_id="probe",
                progress_action="connecting",
                progress_task=self._probe_task,
                description_placeholders={"name": self._title},
            )
        task, self._probe_task = self._probe_task, None
        try:
            self._probe_result = task.result()
        except (BleakError, TimeoutError) as err:
            _LOGGER.debug("probe of %s failed: %s", self._address, err)
            self._probe_error = str(err) or type(err).__name__
            self._probe_just_failed = True
            return self.async_show_progress_done(next_step_id="probe_failed")
        return self.async_show_progress_done(next_step_id="finish")

    async def async_step_probe_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None and not self._probe_just_failed:
            return await self.async_step_probe()
        self._probe_just_failed = False
        return self.async_show_form(
            step_id="probe_failed",
            description_placeholders={"name": self._title, "error": self._probe_error},
        )

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._address is not None
        assert self._brand is not None
        model_key, _firmware = self._probe_result or (None, None)
        return self.async_create_entry(
            title=catalog.model_name(self._brand, model_key, self._name),
            data={
                CONF_ENTRY_TYPE: ENTRY_TYPE_TOY,
                CONF_ADDRESS: self._address,
                CONF_BRAND: self._brand,
                CONF_MODEL_KEY: model_key,
                CONF_ADV_NAME: self._name,
            },
        )

    # -- Buttplug server ------------------------------------------------------------------

    async def async_step_server(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        await self.async_set_unique_id(SERVER_UNIQUE_ID)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(
                title="Buttplug",
                data={CONF_ENTRY_TYPE: ENTRY_TYPE_SERVER, CONF_TOKEN: secrets.token_urlsafe(16)},
                options=user_input,
            )
        return self.async_show_form(step_id="server", data_schema=server_schema({}))


def server_schema(current: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_PORT, default=current.get(CONF_PORT, DEFAULT_SERVER_PORT)): vol.All(
                vol.Coerce(int), vol.Range(min=1024, max=65535)
            ),
            vol.Required(CONF_LOCAL_ONLY, default=current.get(CONF_LOCAL_ONLY, True)): bool,
            vol.Required(CONF_REQUIRE_TOKEN, default=current.get(CONF_REQUIRE_TOKEN, False)): bool,
        }
    )


class ToyOptionsFlow(OptionsFlowWithReload):
    """Per-toy power limit, and importing patterns into the shared library."""

    def __init__(self) -> None:
        self._pattern: Pattern | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["settings", "import_pattern"])

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data={CONF_MAX_LEVEL: int(user_input[CONF_MAX_LEVEL])})
        current = self.config_entry.options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL)
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MAX_LEVEL, default=current): selector.NumberSelector(
                        selector.NumberSelectorConfig(
                            min=1, max=20, step=1, mode=selector.NumberSelectorMode.SLIDER
                        )
                    )
                }
            ),
        )

    async def async_step_import_pattern(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Upload a file or give a link; the pattern goes into the library."""
        errors: dict[str, str] = {}
        placeholders = {"error": ""}
        if user_input is not None:
            try:
                content, filename = await self._async_read_source(user_input)
                self._pattern = pattern_codec.parse(
                    content,
                    filename=filename,
                    name=user_input.get(CONF_NAME) or None,
                    funscript_mode=user_input.get(CONF_FUNSCRIPT_MODE),
                )
            except _NoSourceError:
                errors["base"] = "no_source"
            except PatternError as err:
                errors["base"] = "invalid_pattern_file"
                placeholders["error"] = str(err)
            except HomeAssistantError as err:
                errors["base"] = "download_failed"
                placeholders["error"] = str(err)
            else:
                return await self.async_step_import_confirm()
        return self.async_show_form(
            step_id="import_pattern",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Optional(CONF_FILE): selector.FileSelector(
                            selector.FileSelectorConfig(accept=".funscript,.json,.csv,.txt")
                        ),
                        vol.Optional(CONF_URL): selector.TextSelector(
                            selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                        ),
                        vol.Optional(CONF_NAME): str,
                        vol.Required(CONF_FUNSCRIPT_MODE, default="speed"): selector.SelectSelector(
                            selector.SelectSelectorConfig(
                                options=["speed", "position"],
                                translation_key="funscript_mode",
                            )
                        ),
                    }
                ),
                user_input or {},
            ),
            errors=errors,
            description_placeholders=placeholders,
        )

    async def _async_read_source(self, user_input: dict[str, Any]) -> tuple[str, str | None]:
        if file_id := user_input.get(CONF_FILE):

            def _read() -> tuple[str, str]:
                with process_uploaded_file(self.hass, file_id) as path:
                    if path.stat().st_size > pattern_codec.MAX_INPUT_BYTES:
                        raise PatternError("pattern file is larger than 2 MB")
                    return path.read_text(encoding="utf-8", errors="replace"), path.name

            return await self.hass.async_add_executor_job(_read)
        if url := user_input.get(CONF_URL):
            return await async_fetch(self.hass, url)
        raise _NoSourceError

    async def async_step_import_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._pattern is not None
        if user_input is not None:
            item = save_imported(self.hass, self._pattern)
            return self.async_abort(
                reason="pattern_imported", description_placeholders={"name": item.name}
            )
        pattern = self._pattern
        return self.async_show_form(
            step_id="import_confirm",
            description_placeholders={
                "name": pattern.name,
                "duration": f"{pattern.duration_ms / 1000:.1f}",
                "tracks": ", ".join(sorted(pattern.tracks)),
                "keyframes": str(pattern.keyframe_count),
                "peak": f"{pattern.peak() * 100:.0f}",
            },
        )


class _NoSourceError(Exception):
    """Neither a file nor a link was given."""


class ServerOptionsFlow(OptionsFlowWithReload):
    """Port and access rules of the Buttplug server."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self.async_step_server()

    async def async_step_server(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        options = dict(self.config_entry.options)
        return self.async_show_form(
            step_id="server",
            data_schema=server_schema(options),
            description_placeholders={
                "url": server_url(
                    options.get(CONF_PORT, DEFAULT_SERVER_PORT),
                    self.config_entry.data[CONF_TOKEN],
                    True,
                )
            },
        )
