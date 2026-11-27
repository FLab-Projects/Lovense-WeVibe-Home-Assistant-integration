"""Config flow: discovery, manual add, identification and the server entry."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_BLUETOOTH, SOURCE_USER
from homeassistant.const import CONF_ADDRESS, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.lovense_wevibe.const import (
    CONF_BRAND,
    CONF_ENTRY_TYPE,
    CONF_LOCAL_ONLY,
    CONF_MAX_LEVEL,
    CONF_MODEL_KEY,
    CONF_REQUIRE_TOKEN,
    CONF_TOKEN,
    DOMAIN,
    ENTRY_TYPE_SERVER,
    ENTRY_TYPE_TOY,
)

from .conftest import (
    BLOOM,
    LOVENSE_ADDRESS,
    LUSH,
    WEVIBE_ADDRESS,
    FakeRadio,
    make_service_info,
    setup_toy,
    wait_for,
)


async def _finish_progress(hass: HomeAssistant, result: dict) -> dict:
    """Wait for the identification step (instant with the fake radio)."""
    if result["type"] is FlowResultType.SHOW_PROGRESS:
        assert result["progress_action"] == "connecting"
        await hass.async_block_till_done()
        result = await hass.config_entries.flow.async_configure(result["flow_id"])
    await hass.async_block_till_done()
    return result


def _only_entry(hass: HomeAssistant):
    entries = hass.config_entries.async_entries(DOMAIN)
    assert len(entries) == 1
    return entries[0]


async def test_bluetooth_discovery_identifies_model(hass: HomeAssistant, radio: FakeRadio) -> None:
    radio.add(LOVENSE_ADDRESS, LUSH)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=radio.service_info(LOVENSE_ADDRESS)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "bluetooth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _finish_progress(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = _only_entry(hass)
    assert entry.title == "Lovense Lush"
    assert entry.data == {
        CONF_ENTRY_TYPE: ENTRY_TYPE_TOY,
        CONF_ADDRESS: LOVENSE_ADDRESS,
        CONF_BRAND: "lovense",
        CONF_MODEL_KEY: "S",
        "adv_name": "LVS-Lush3",
    }
    assert not radio.clients[0].connected  # the probe disconnects again
    await hass.async_block_till_done()


async def test_bluetooth_discovery_rejects_generic_devices(
    hass: HomeAssistant, radio: FakeRadio
) -> None:
    """Nordic UART / 0xFFF0 alone is not a toy."""
    for info in (
        make_service_info(
            "11:22:33:44:55:66", "LED Strip", service_uuids=["6e400001-b5a3-f393-e0a9-e50e24dcca9e"]
        ),
        make_service_info(
            "11:22:33:44:55:67", "Scale", service_uuids=["0000fff0-0000-1000-8000-00805f9b34fb"]
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=info
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "not_supported"


async def test_probe_failure_can_be_retried(hass: HomeAssistant, radio: FakeRadio) -> None:
    profile = radio.add(LOVENSE_ADDRESS, LUSH)
    profile.fail_connect = TimeoutError()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=radio.service_info(LOVENSE_ADDRESS)
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _finish_progress(hass, result)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "probe_failed"

    profile.fail_connect = None
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _finish_progress(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert _only_entry(hass).data[CONF_MODEL_KEY] == "S"


async def test_manual_add_lists_supported_toys(hass: HomeAssistant, radio: FakeRadio) -> None:
    radio.add(WEVIBE_ADDRESS, BLOOM)
    radio.add("11:22:33:44:55:66", BLOOM.__class__(name="Some Lamp", services=BLOOM.services))
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "toy"}
    )
    assert result["step_id"] == "toy"
    options = result["data_schema"].schema[CONF_ADDRESS].config["options"]
    assert [option["value"] for option in options] == [WEVIBE_ADDRESS]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_ADDRESS: WEVIBE_ADDRESS}
    )
    result = await _finish_progress(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = _only_entry(hass)
    assert entry.title == "WeVibe Bloom"
    assert entry.data[CONF_BRAND] == "wevibe"
    assert entry.data[CONF_MODEL_KEY] == "Bloom"


async def test_manual_add_without_toys(hass: HomeAssistant, radio: FakeRadio) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "toy"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_devices_found"


async def test_already_configured(hass: HomeAssistant, radio: FakeRadio) -> None:
    await setup_toy(hass, radio)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_BLUETOOTH}, data=radio.service_info(LOVENSE_ADDRESS)
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_toy_options_reload_with_new_cap(hass: HomeAssistant, radio: FakeRadio) -> None:
    entry = await setup_toy(hass, radio)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "settings"}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_MAX_LEVEL: 8}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    await wait_for(lambda: entry.runtime_data.toy.max_level == 8)
    assert hass.states.get("number.lovense_lush_vibration").attributes["max"] == 8


async def test_server_entry(
    hass: HomeAssistant, radio: FakeRadio, socket_enabled: None, unused_tcp_port: int
) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "server"}
    )
    assert result["step_id"] == "server"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_PORT: unused_tcp_port, CONF_LOCAL_ONLY: True, CONF_REQUIRE_TOKEN: True},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_ENTRY_TYPE] == ENTRY_TYPE_SERVER
    assert len(result["data"][CONF_TOKEN]) >= 16
    await hass.async_block_till_done()

    # only one server
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "server"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"

    entry = hass.config_entries.async_entries(DOMAIN)[0]
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert entry.data[CONF_TOKEN] in result["description_placeholders"]["url"]
    assert await hass.config_entries.async_unload(entry.entry_id)
