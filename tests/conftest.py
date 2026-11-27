"""Test fixtures: stub Home Assistant modules and a fake Bleak client.

Installs fake `homeassistant` modules into sys.modules so the component can be
imported outside a real HA installation, and provides FakeBleakClient used by
the connection-layer smoke test.
"""

from __future__ import annotations

import sys
import types

import pytest
import voluptuous as vol

try:
    import homeassistant.core  # noqa: F401

    HAVE_HA = True
except ImportError:
    HAVE_HA = False


def _install_module(name: str) -> types.ModuleType:
    module = types.ModuleType(name)
    sys.modules[name] = module
    return module


def _install_package(name: str) -> types.ModuleType:
    """Register a package (with __path__) and its parent chain in sys.modules."""
    parts = name.split(".")
    for index in range(1, len(parts) + 1):
        full = ".".join(parts[:index])
        if full in sys.modules:
            continue
        module = types.ModuleType(full)
        module.__path__ = []
        sys.modules[full] = module
        if index > 1:
            setattr(sys.modules[".".join(parts[: index - 1])], parts[index - 1], module)
    return sys.modules[name]


class FakeCharacteristic:
    """Minimal GATT characteristic."""

    def __init__(self, uuid: str) -> None:
        self.uuid = uuid


class FakeService:
    """Minimal GATT service with a couple of characteristics."""

    def __init__(self, uuid: str, chars: dict[str, str]) -> None:
        self.uuid = uuid
        self._chars = {uuid: FakeCharacteristic(uuid) for uuid in chars.values()}

    def get_characteristic(self, uuid: str):
        return self._chars.get(uuid)


class FakeServices:
    """Minimal GATT service collection (bleak-like .services dict)."""

    def __init__(self, services: dict[str, FakeService]) -> None:
        self.services = services


class FakeBleakClient:
    """Duck-typed BleakClient: records writes and emits canned notifications."""

    from typing import ClassVar

    instances: ClassVar[list[FakeBleakClient]] = []
    reply_map: ClassVar[dict[bytes, bytes]] = {}
    #: custom GATT services for tests (None = default lovense+wevibe set)
    services_override: ClassVar[dict[str, dict[str, str]] | None] = None
    #: key the fake service map by int handles (bleak 3.x layout)
    services_by_handle: ClassVar[bool] = False
    #: return an empty service list on the first discovery (retry tests)
    empty_first_discovery: ClassVar[bool] = False
    #: simulate bleak 3.x (no get_services() method)
    no_get_services: ClassVar[bool] = False
    #: simulate "service discovery not performed" (services property raises)
    services_raise: ClassVar[bool] = False
    #: number of initial connect() calls that fail (retry-connector tests)
    fail_connect_times: ClassVar[int] = 0

    def __init__(self, ble_device, disconnected_callback=None, timeout=None, **kwargs):
        self.ble_device = ble_device
        self.disconnected_callback = disconnected_callback
        self.connected = False
        self.writes: list[bytes] = []
        self.write_flags: list[bool] = []
        self.notify_cb = None
        self._discovery_calls = 0
        self._connect_attempts = 0
        if FakeBleakClient.services_override is not None:
            if FakeBleakClient.services_by_handle:
                services = {
                    index: FakeService(uuid, chars)
                    for index, (uuid, chars) in enumerate(
                        FakeBleakClient.services_override.items()
                    )
                }
            else:
                services = {
                    uuid: FakeService(uuid, chars)
                    for uuid, chars in FakeBleakClient.services_override.items()
                }
        else:
            services = {
                "6e400001-b5a3-f393-e0a9-e50e24dcca9e": FakeService(
                    "6e400001-b5a3-f393-e0a9-e50e24dcca9e",
                    {
                        "tx": "6e400002-b5a3-f393-e0a9-e50e24dcca9e",
                        "rx": "6e400003-b5a3-f393-e0a9-e50e24dcca9e",
                    },
                ),
                "f000bb03-0451-4000-b000-000000000000": FakeService(
                    "f000bb03-0451-4000-b000-000000000000",
                    {
                        "tx": "f000c000-0451-4000-b000-000000000000",
                        "rx": "f000b000-0451-4000-b000-000000000000",
                    },
                ),
            }
        self._services = FakeServices(services)
        FakeBleakClient.instances.append(self)

    @property
    def services(self):
        """bleak-3.x-style services property (post-connect discovery)."""
        if FakeBleakClient.services_raise:
            from bleak import BleakError

            raise BleakError("Service Discovery has not been performed yet")
        return self._services

    @classmethod
    def reset(cls) -> None:
        cls.instances.clear()

    async def connect(self, **kwargs) -> bool:
        self._connect_attempts += 1
        if self._connect_attempts <= FakeBleakClient.fail_connect_times:
            from bleak import BleakError

            raise BleakError("simulated transient connect failure")
        self.connected = True
        return True

    async def disconnect(self) -> bool:
        self.connected = False
        return True

    async def get_services(self):
        """Fresh service discovery (bleak <= 2.x semantics)."""
        if FakeBleakClient.no_get_services:
            raise AttributeError("bleak 3.x has no get_services()")
        self._discovery_calls += 1
        if FakeBleakClient.empty_first_discovery and self._discovery_calls == 1:
            return FakeServices({})
        return self._services

    async def start_notify(self, _uuid: str, callback) -> None:
        self.notify_cb = callback

    async def write_gatt_char(self, _uuid: str, data, response=False) -> None:
        self.writes.append(bytes(data))
        self.write_flags.append(bool(response))
        reply = self.reply_map.get(bytes(data))
        if reply is not None and self.notify_cb is not None:
            self.notify_cb(None, bytearray(reply))

    def deliver(self, data: bytes) -> None:
        """Simulate an unsolicited notification (e.g. chunked reply)."""
        if self.notify_cb is not None:
            self.notify_cb(None, bytearray(data))


if not HAVE_HA:
    # --- homeassistant.core -------------------------------------------------
    core = _install_package("homeassistant.core")

    class HomeAssistant:
        """Minimal stand-in; tests set .loop to the running loop."""

        def __init__(self) -> None:
            self.loop = None
            self.data: dict = {}
            self.http = _FakeHttp()
            self.config_entries = _FakeConfigEntries()

    class _FakeHttp:
        def __init__(self) -> None:
            self.registered: list = []

        def register_view(self, view) -> None:
            self.registered.append(view)

    class _FakeConfigEntries:
        async def async_forward_entry_setups(self, entry, platforms) -> None:
            return None

        async def async_unload_platforms(self, entry, platforms) -> bool:
            return True

        async def async_reload_entry(self, entry_id) -> None:
            return None

    core.HomeAssistant = HomeAssistant
    core.callback = lambda func: func

    # --- homeassistant.exceptions -------------------------------------------
    exceptions = _install_package("homeassistant.exceptions")

    class ConfigEntryNotReady(Exception):
        pass

    class HomeAssistantError(Exception):
        pass

    exceptions.ConfigEntryNotReady = ConfigEntryNotReady
    exceptions.HomeAssistantError = HomeAssistantError

    # --- homeassistant.const ------------------------------------------------
    const = _install_package("homeassistant.const")

    class _Platform:
        NUMBER = "number"
        SENSOR = "sensor"
        BUTTON = "button"
        SELECT = "select"
        BINARY_SENSOR = "binary_sensor"
        SWITCH = "switch"
        TEXT = "text"
        MEDIA_PLAYER = "media_player"

    const.Platform = _Platform()
    const.CONF_ADDRESS = "address"
    const.PERCENTAGE = "%"
    const.ATTR_ENTITY_ID = "entity_id"

    class _EntityCategory:
        DIAGNOSTIC = "diagnostic"

    const.EntityCategory = _EntityCategory()

    # --- homeassistant.config_entries ---------------------------------------
    config_entries = _install_package("homeassistant.config_entries")

    class ConfigEntry:
        entry_id = "test"

        def as_dict(self):
            return {"entry_id": "test", "data": {}}

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs):
            """Accept keyword class args like domain=..., mirroring HA."""

        async def async_set_unique_id(self, unique_id):
            self.unique_id = unique_id

        def _abort_if_unique_id_configured(self):
            return None

        def _async_current_entries(self):
            return []

        def async_create_entry(self, title, data):
            self._created = (title, data)
            return {"result": "created"}

        def async_show_form(self, **kwargs):
            self._last_form = kwargs
            return {"result": "form"}

    class OptionsFlow:
        pass

    class OptionsFlowWithReload(OptionsFlow):
        def __init_subclass__(cls, **kwargs):
            """Accept keyword class args, mirroring HA."""

        def __init__(self, config_entry):
            self.config_entry = config_entry
            self.hass = None

        def async_create_entry(self, title, data):
            self._created = (title, data)
            return {"result": "created"}

        def async_show_form(self, **kwargs):
            self._last_form = kwargs
            return {"result": "form"}

    config_entries.ConfigEntry = ConfigEntry
    config_entries.ConfigFlow = ConfigFlow
    config_entries.OptionsFlow = OptionsFlow
    config_entries.OptionsFlowWithReload = OptionsFlowWithReload
    config_entries.ConfigFlowResult = dict

    # --- homeassistant.components + bluetooth --------------------------------
    _install_package("homeassistant.components")
    bluetooth = _install_package("homeassistant.components.bluetooth")

    http = _install_package("homeassistant.components.http")

    class HomeAssistantView:
        """Minimal stand-in for the HTTP view base class."""

        url = ""
        name = ""
        requires_auth = True

        async def get(self, request):
            raise NotImplementedError

    http.HomeAssistantView = HomeAssistantView

    class _BluetoothScanningMode:
        ACTIVE = "active"

    class _BluetoothChange:
        ADVERTISEMENT = "advertisement"

    class BluetoothServiceInfoBleak:
        pass

    bluetooth.BluetoothScanningMode = _BluetoothScanningMode()
    bluetooth.BluetoothChange = _BluetoothChange()
    bluetooth.BluetoothServiceInfoBleak = BluetoothServiceInfoBleak

    # Default no-op implementations; tests replace them via the ble_env fixture.
    bluetooth.async_ble_device_from_address = (
        lambda hass, address, connectable=True: None
    )
    bluetooth.async_last_service_info = (
        lambda hass, address, connectable=True: None
    )
    bluetooth.async_discovered_service_info = lambda hass, connectable=True: []
    bluetooth.async_register_callback = lambda *a, **k: (lambda: None)

    wrappers = _install_package("homeassistant.components.bluetooth.wrappers")
    wrappers.HaBleakClientWrapper = FakeBleakClient
    wrappers.BleakClientWithConnection = FakeBleakClient

    # --- homeassistant.helpers ----------------------------------------------
    helpers = _install_package("homeassistant.helpers")

    update_coordinator = _install_package("homeassistant.helpers.update_coordinator")

    class UpdateFailed(Exception):
        pass

    from typing import Generic, TypeVar

    _T = TypeVar("_T")

    class DataUpdateCoordinator(Generic[_T]):
        def __init__(
            self, hass, logger, name=None, update_interval=None, config_entry=None
        ):
            self.data = None
            self.last_update_success = True

        async def async_config_entry_first_refresh(self):
            self.last_update_success = True

        def async_set_updated_data(self, data):
            self.data = data

    class CoordinatorEntity(Generic[_T]):
        def __init__(self, coordinator, context=None):
            self.coordinator = coordinator
            self.hass = getattr(coordinator, "hass", None)

        @property
        def available(self):
            return True

        async def async_added_to_hass(self):
            pass

        async def async_will_remove_from_hass(self):
            pass

    update_coordinator.UpdateFailed = UpdateFailed
    update_coordinator.DataUpdateCoordinator = DataUpdateCoordinator
    update_coordinator.CoordinatorEntity = CoordinatorEntity

    cv = _install_package("homeassistant.helpers.config_validation")
    cv.comp_entity_ids = lambda x: x
    cv.string = str

    device_registry = _install_package("homeassistant.helpers.device_registry")
    device_registry.CONNECTION_BLUETOOTH = "bluetooth"

    class DeviceInfo:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    device_registry.DeviceInfo = DeviceInfo

    restore_state = _install_package("homeassistant.helpers.restore_state")

    class RestoreEntity:
        """Minimal stand-in: async_get_last_state returns None."""

        async def async_get_last_state(self):
            return None

    restore_state.RestoreEntity = RestoreEntity

    storage = _install_package("homeassistant.helpers.storage")

    class Store:
        def __init__(self, hass, version, key):
            self.hass = hass
            self.data = None

        async def async_load(self):
            return self.data

        async def async_save(self, data):
            self.data = data

    storage.Store = Store

    selector = _install_package("homeassistant.helpers.selector")

    class _SelectSelectorMode:
        LIST = "list"

    class _SelectSelectorConfig:
        def __init__(self, options=None, mode=None, **kwargs):
            self.options = options
            self.mode = mode

    class _SelectSelector(vol.Schema):  # real HA selectors subclass vol.Schema
        def __init__(self, config=None):
            super().__init__({}, extra=vol.ALLOW_EXTRA)

    selector.SelectSelectorMode = _SelectSelectorMode()
    selector.SelectSelectorConfig = _SelectSelectorConfig
    selector.SelectSelector = _SelectSelector

    entity_platform = _install_package("homeassistant.helpers.entity_platform")
    entity_platform.async_register_entity_service = lambda *a, **k: None
    entity_platform.AddEntitiesCallback = object

    class _FakeEntityPlatform:
        """Stand-in for the current EntityPlatform (new HA registration)."""

        def __init__(self) -> None:
            self.registrations: list[tuple[str, object]] = []

        def async_register_entity_service(self, name, schema, func, **kwargs):
            self.registrations.append((name, func))

    entity_platform.async_get_current_platform = lambda: _FakeEntityPlatform()

    number = _install_package("homeassistant.components.number")

    class _NumberMode:
        SLIDER = "slider"
        BOX = "box"

    class NumberEntity:
        def async_write_ha_state(self):
            pass

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

        @property
        def native_min_value(self):
            return getattr(self, "_attr_native_min_value", None)

        @property
        def native_max_value(self):
            return getattr(self, "_attr_native_max_value", None)

    class NumberEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    number.NumberMode = _NumberMode()
    number.NumberEntity = NumberEntity
    number.NumberEntityDescription = NumberEntityDescription

    select = _install_package("homeassistant.components.select")

    class SelectEntity:
        def async_write_ha_state(self):
            pass

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

        @property
        def current_option(self):
            return getattr(self, "_attr_current_option", None)

        @property
        def options(self):
            return list(getattr(self, "_attr_options", []))

    class SelectEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    select.SelectEntity = SelectEntity
    select.SelectEntityDescription = SelectEntityDescription

    sensor = _install_package("homeassistant.components.sensor")

    class _SensorDeviceClass:
        BATTERY = "battery"

    class _SensorStateClass:
        MEASUREMENT = "measurement"

    class SensorEntity:
        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class SensorEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    sensor.SensorDeviceClass = _SensorDeviceClass()
    sensor.SensorStateClass = _SensorStateClass()
    sensor.SensorEntity = SensorEntity
    sensor.SensorEntityDescription = SensorEntityDescription

    button = _install_package("homeassistant.components.button")

    class ButtonEntity:
        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class ButtonEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    button.ButtonEntity = ButtonEntity
    button.ButtonEntityDescription = ButtonEntityDescription

    binary_sensor = _install_package("homeassistant.components.binary_sensor")

    class _BinarySensorDeviceClass:
        CONNECTIVITY = "connectivity"

    class BinarySensorEntity:
        def async_write_ha_state(self):
            pass

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class BinarySensorEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    binary_sensor.BinarySensorDeviceClass = _BinarySensorDeviceClass()
    binary_sensor.BinarySensorEntity = BinarySensorEntity
    binary_sensor.BinarySensorEntityDescription = BinarySensorEntityDescription


    switch = _install_package("homeassistant.components.switch")

    class SwitchEntity:
        def async_write_ha_state(self):
            pass

        @property
        def is_on(self):
            return bool(getattr(self, "_attr_is_on", False))

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class SwitchEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    switch.SwitchEntity = SwitchEntity
    switch.SwitchEntityDescription = SwitchEntityDescription

    text = _install_package("homeassistant.components.text")

    class TextEntity:
        def async_write_ha_state(self):
            pass

        @property
        def native_value(self):
            return getattr(self, "_attr_native_value", None)

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class TextEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    text.TextEntity = TextEntity
    text.TextEntityDescription = TextEntityDescription

    media_player = _install_package("homeassistant.components.media_player")

    class MediaPlayerEntityFeature:
        PLAY = 1
        PAUSE = 2
        STOP = 4
        VOLUME_SET = 8
        PREVIOUS_TRACK = 16
        NEXT_TRACK = 32
        BROWSE_MEDIA = 64
        PLAY_MEDIA = 128
        TURN_OFF = 256

    class MediaPlayerState:
        OFF = "off"
        PLAYING = "playing"
        PAUSED = "paused"

    class RepeatMode:
        ALL = "all"

    class MediaType:
        MUSIC = "music"
        URL = "url"

    class BrowseMedia:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)
            self.children = kwargs.get("children")

    class MediaPlayerEntity:
        def async_write_ha_state(self):
            pass

        @property
        def state(self):
            return getattr(self, "_attr_state", None)

        @property
        def media_title(self):
            return getattr(self, "_attr_media_title", None)

        @property
        def volume_level(self):
            return getattr(self, "_attr_volume_level", None)

        @property
        def name(self):
            description = getattr(self, "entity_description", None)
            if description is None:
                return None
            return getattr(description, "translation_key", None) or getattr(
                description, "name", None
            )

        @property
        def unique_id(self):
            return getattr(self, "_attr_unique_id", None)

    class MediaPlayerEntityDescription:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    media_player.MediaPlayerEntityFeature = MediaPlayerEntityFeature
    media_player.MediaPlayerState = MediaPlayerState
    media_player.RepeatMode = RepeatMode
    media_player.MediaType = MediaType
    media_player.BrowseMedia = BrowseMedia
    media_player.MediaPlayerEntity = MediaPlayerEntity
    media_player.MediaPlayerEntityDescription = MediaPlayerEntityDescription


# --- shared fixture: fake Bluetooth API + device module ----------------------


class FakeBLEDevice:
    """Duck-typed BLEDevice for the wrapper."""

    address = "AA:BB:CC:DD:EE:FF"

    def __init__(self) -> None:
        # bleak_retry_connector's Linux connected-device check reads
        # device.details; a plain dict without "path" makes it return [].
        self.details: dict = {}


@pytest.fixture
def ble_env(monkeypatch):
    """Wire the fake Bluetooth API into the device module (device tests)."""
    import homeassistant.components.bluetooth as bt

    bt.async_ble_device_from_address = lambda hass, address, connectable=True: (
        FakeBLEDevice()
    )
    bt.async_last_service_info = lambda hass, address, connectable=True: object()
    FakeBleakClient.reset()
    FakeBleakClient.services_override = None
    FakeBleakClient.services_by_handle = False
    FakeBleakClient.empty_first_discovery = False
    FakeBleakClient.no_get_services = False
    FakeBleakClient.services_raise = False
    FakeBleakClient.fail_connect_times = 0
    FakeBleakClient.reply_map = {
        b"DeviceType;": b"C:11:00AA00AA00AA;",
        b"Battery;": b"85;",
    }

    from custom_components.lovense_wevibe import device as device_mod

    monkeypatch.setattr(device_mod, "PING_INTERVAL", 3600.0)
    monkeypatch.setattr(device_mod, "RECONNECT_BACKOFF", (0.05, 0.1))
    return device_mod
