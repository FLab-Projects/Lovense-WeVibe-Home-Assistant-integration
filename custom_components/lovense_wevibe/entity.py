"""Base entity: a live view of one toy."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from . import catalog
from .const import DOMAIN
from .runtime import ToyRuntime
from .toy import ToyNotConnectedError


def device_info(runtime: ToyRuntime) -> DeviceInfo:
    toy = runtime.toy
    return DeviceInfo(
        identifiers={(DOMAIN, toy.address)},
        connections={(CONNECTION_BLUETOOTH, toy.address)},
        name=toy.model_name,
        manufacturer=catalog.manufacturer(toy.brand),
        model=toy.model_name,
        model_id=toy.model_key,
    )


class ToyEntity(Entity):
    """Available while the BLE link is up; refreshed on every toy change."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: ToyRuntime, key: str) -> None:
        self.runtime = runtime
        self.toy = runtime.toy
        self.player = runtime.player
        self._attr_unique_id = f"{self.toy.address}_{key}"
        self._attr_device_info = device_info(runtime)

    @property
    def available(self) -> bool:
        return self.toy.connected

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.toy.async_add_listener(self._async_toy_updated))

    @callback
    def _async_toy_updated(self) -> None:
        self.async_write_ha_state()


def not_connected_error(err: ToyNotConnectedError | None = None) -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key="not_connected")
