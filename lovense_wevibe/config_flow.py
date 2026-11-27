"""Config flow: pick a device discovered by the Bluetooth integration."""

from __future__ import annotations

import fnmatch
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigFlow, OptionsFlowWithReload
from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers import selector

from .const import (
    CONF_BRAND,
    CONF_MAX_LEVEL,
    DEFAULT_MAX_LEVEL,
    DOMAIN,
    MANUFACTURER_DATA,
    MANUFACTURER_ID,
)
from .device_configs import BRAND_CONFIGS

if TYPE_CHECKING:
    from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
    from homeassistant.config_entries import ConfigFlowResult

LOCAL_NAME_PATTERNS = ("LVS-*", "LOVE-*")


def matches_lovense(info: Any) -> bool:
    """True when an advertisement belongs to a Lovense device."""
    data = (getattr(info, "manufacturer_data", None) or {}).get(MANUFACTURER_ID)
    if (
        info.name is not None
        and any(fnmatch.fnmatch(info.name, pat) for pat in LOCAL_NAME_PATTERNS)
    ) or (data is not None and data.startswith(bytes(MANUFACTURER_DATA))):
        return True
    # Some Lovense devices advertise only their GATT service UUIDs
    # (e.g. older Max units) — match them like Intiface does: every service
    # from the advertised list plus every service from the tx/rx map.
    lovense_config = BRAND_CONFIGS["lovense"]
    known_services = set(lovense_config["advertised_services"]) | set(
        lovense_config["services"]
    )
    service_uuids = getattr(info, "service_uuids", None) or []
    return bool(known_services.intersection(service_uuids))


def brand_for_advertisement(info: Any) -> str | None:
    """Detect the brand from an advertisement; None when unsupported."""
    if matches_lovense(info):
        return "lovense"
    for brand in ("wevibe", "wevibe-8bit", "wevibe-chorus"):
        if info.name and info.name in BRAND_CONFIGS[brand]["devices"]:
            return brand
    return None


class ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a Buttplug BLE device."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovery_info: Any = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a discovered device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            info = next(
                (
                    item
                    for item in self._discovered_devices()
                    if item.address == address
                ),
                None,
            )
            brand = brand_for_advertisement(info) if info else "lovense"
            return self._create_entry(address, info.name if info else None, brand)

        discovered = self._discovered_devices()
        if not discovered:
            # Show what HA can see at all: distinguishes "toy not advertising"
            # from "toy advertises with an unsupported identifier".
            all_connectable = bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            names = [
                info.name or info.address
                for info in all_connectable
            ][:5]
            return self.async_show_form(
                step_id="user",
                errors={"base": "no_devices_found"},
                description_placeholders={
                    "domain": DOMAIN,
                    "count": str(len(all_connectable)),
                    "names": ", ".join(names) if names else "—",
                },
            )

        options = [
            {
                "value": info.address,
                "label": (
                    f"{info.name or 'Device'} ({info.address}, "
                    f"{brand_for_advertisement(info) or 'unknown'})"
                ),
            }
            for info in discovered
        ]
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=options,
                            mode=selector.SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        """Handle a Bluetooth discovery event from the manifest matchers."""
        address = discovery_info.address
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding the discovered device."""
        if user_input is not None:
            assert self._discovery_info is not None
            brand = brand_for_advertisement(self._discovery_info) or "lovense"
            return self._create_entry(
                self._discovery_info.address, self._discovery_info.name, brand
            )
        assert self._discovery_info is not None
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={
                "name": self._discovery_info.name
                or self._discovery_info.address,
                "address": self._discovery_info.address,
            },
        )

    def _create_entry(
        self, address: str, name: str | None, brand: str
    ) -> ConfigFlowResult:
        title = (name or address).strip()
        return self.async_create_entry(
            title=title,
            data={
                CONF_ADDRESS: address,
                "device_name": name,
                CONF_BRAND: brand,
            },
        )

    def _discovered_devices(self) -> list[BluetoothServiceInfoBleak]:
        """Recently discovered, connectable, supported devices not yet configured."""
        configured = {
            entry.data[CONF_ADDRESS]
            for entry in self._async_current_entries()
            if CONF_ADDRESS in entry.data
        }
        return [
            info
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            if info.address not in configured
            and brand_for_advertisement(info) is not None
        ]

    @staticmethod
    def async_get_options_flow(config_entry):
        """Options: per-device output level cap."""
        return ButtplugOptionsFlow(config_entry)


class ButtplugOptionsFlow(OptionsFlowWithReload):
    """Options for one device: maximum output level."""

    def __init__(self, config_entry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick the level cap."""
        if user_input is not None:
            await self.hass.config_entries.async_reload_entry(
                self._config_entry.entry_id
            )
            return self.async_create_entry(
                title="",
                data={CONF_MAX_LEVEL: user_input[CONF_MAX_LEVEL]},
            )
        current = self._config_entry.options.get(CONF_MAX_LEVEL, DEFAULT_MAX_LEVEL)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MAX_LEVEL, default=current): vol.All(
                        int, vol.Range(min=1, max=20)
                    )
                }
            ),
        )
