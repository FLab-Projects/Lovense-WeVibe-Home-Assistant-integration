"""Protocol ports (pure logic) and brand detection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.lovense_wevibe import catalog
from custom_components.lovense_wevibe.lovense import (
    LovenseProtocolError,
    LovenseResponseAccumulator,
    is_battery_reply,
    is_device_type_reply,
    model_from_ble_name,
    parse_battery,
    parse_device_type,
    resolve_model_key,
    variable_tx_rx,
)
from custom_components.lovense_wevibe.protocols import ButtplugProtocolError

STOP = bytes([0x0F, 0, 0, 0, 0, 0, 0, 0])


def lovense(model: str):
    return catalog.create_protocol("lovense", model)


# -- Lovense encoding ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("model", "variant"),
    [
        ("S", "single"),
        ("P", "dual"),
        ("A", "rotate"),
        ("B", "max"),
        ("EI-FW3", "mply"),
        ("H", "stroker"),
        ("BA", "stroker"),
    ],
)
def test_variant_selection(model: str, variant: str) -> None:
    assert lovense(model).variant == variant


def test_single_and_oscillate() -> None:
    assert lovense("S").set_output("vibrate", 0, 10) == [b"Vibrate:10;"]
    assert lovense("F").set_output("oscillate", 0, 5) == [b"Vibrate:5;"]


def test_dual_uses_documented_per_motor_command() -> None:
    proto = lovense("P")
    assert proto.set_output("vibrate", 0, 7) == [b"Vibrate1:7;"]
    assert proto.set_output("vibrate", 1, 3) == [b"Vibrate2:3;"]
    assert proto.stop_all() == [b"Vibrate1:0;", b"Vibrate2:0;"]


def test_max_air() -> None:
    proto = lovense("B")
    assert proto.set_output("vibrate", 0, 10) == [b"Vibrate:10;"]
    assert proto.set_output("constrict", 1, 3) == [b"Air:Level:3;"]


def test_rotation_direction_changes_only_on_sign_flip() -> None:
    proto = lovense("A")
    assert proto.set_output("rotate", 1, 20) == [b"Rotate:20;"]
    assert proto.set_output("rotate", 1, -20) == [b"RotateChange;", b"Rotate:20;"]
    assert proto.set_output("rotate", 1, -10) == [b"Rotate:10;"]
    assert proto.set_output("rotate", 1, 0) == [b"Rotate:0;"]
    assert proto.set_output("rotate", 1, 5) == [b"RotateChange;", b"Rotate:5;"]


def test_mply_snapshot_and_batching() -> None:
    proto = lovense("EI-FW3")
    assert proto.set_output("vibrate", 0, 10) == [b"Mply:10:0:0;"]
    assert proto.set_output("rotate", 2, 5) == [b"Mply:10:0:5;"]
    # several changes in one flush become one snapshot packet
    assert proto.encode_outputs([("vibrate", 0, 1), ("vibrate", 1, 2), ("rotate", 2, 3)]) == [
        b"Mply:1:2:3;"
    ]
    assert proto.stop_all() == [b"Mply:0:0:0;"]


def test_stroker() -> None:
    solace = lovense("H")
    assert solace.set_output("oscillate", 0, 10) == [b"Mply:10:20;"]
    assert solace.set_output("oscillate", 0, 0) == [b"Mply:0:0;"]  # "H" zeroes the range
    pro = lovense("BA")
    assert pro.set_output("oscillate", 0, 0) == [b"Mply:0:20;"]
    assert pro.position_step_command(42) == b"FSetSite:42;"
    assert pro.supports_linear_movement()
    with pytest.raises(LovenseProtocolError):
        lovense("S").position_step_command(1)


def test_unsupported_outputs_raise() -> None:
    with pytest.raises(LovenseProtocolError):
        lovense("S").set_output("rotate", 0, 1)
    with pytest.raises(LovenseProtocolError):
        lovense("BA").set_output("vibrate", 0, 1)


# -- Lovense replies ----------------------------------------------------------------


def test_accumulator() -> None:
    acc = LovenseResponseAccumulator()
    assert acc.feed(b"C:1") == []
    assert acc.feed(b"1:0082059AD3") == []
    assert acc.feed(b"BD;") == ["C:11:0082059AD3BD"]
    assert acc.feed(b"OK;85;") == ["OK", "85"]


def test_reply_parsing() -> None:
    assert parse_device_type("C:11:0082059AD3BD;") == ("C", 11, "0082059AD3BD")
    assert parse_device_type("garbage") == (None, None, None)
    assert parse_battery("85;") == 85
    assert parse_battery("s85;") == 85
    assert parse_battery("junk") is None
    assert model_from_ble_name("LVS-EDGE36") == "EDGE"
    assert model_from_ble_name(None) is None
    assert resolve_model_key("EI", 3) == "EI-FW3"
    assert resolve_model_key("EI", 2) == "EI"


def test_reply_matchers_keep_answers_apart() -> None:
    """A late battery answer is never taken for a DeviceType answer and vice versa."""
    assert is_device_type_reply("C:11:0082059AD3BD")
    assert is_device_type_reply("BA:2")
    assert not is_device_type_reply("85")
    assert not is_device_type_reply("OK")
    assert is_battery_reply("85")
    assert is_battery_reply("s100")
    assert not is_battery_reply("C:11:0082059AD3BD")
    assert not is_battery_reply("OK")


def test_variable_service_uuids() -> None:
    assert variable_tx_rx("4e300001-0023-4bd4-bbd5-a6920e4c5653") == {
        "tx": "4e300002-0023-4bd4-bbd5-a6920e4c5653",
        "rx": "4e300003-0023-4bd4-bbd5-a6920e4c5653",
    }
    assert variable_tx_rx("6e400001-b5a3-f393-e0a9-e50e24dcca9e") is None


# -- WeVibe --------------------------------------------------------------------------


def test_wevibe_packets() -> None:
    bloom = catalog.create_protocol("wevibe", "Bloom")
    assert bloom.write_ack_mode
    assert bloom.initialize_commands()[1] == STOP
    assert bloom.set_output("vibrate", 0, 7) == [bytes([0x0F, 0x03, 0, 0x77, 0, 0x03, 0, 0])]
    assert bloom.set_output("vibrate", 0, 99) == [bytes([0x0F, 0x03, 0, 0xFF, 0, 0x03, 0, 0])]
    assert bloom.stop_all() == [STOP]
    assert bloom.battery_request() is None
    with pytest.raises(ButtplugProtocolError):
        bloom.set_output("rotate", 0, 1)


def test_wevibe_8bit_and_chorus() -> None:
    melt = catalog.create_protocol("wevibe-8bit", "Melt")
    assert melt.initialize_commands() == []
    # a single motor drives both speed bytes
    assert melt.set_output("vibrate", 0, 5) == [bytes([0x0F, 0x03, 0, 8, 8, 3, 0, 0])]
    chorus = catalog.create_protocol("wevibe-chorus", "Chorus")
    chorus.set_output("vibrate", 0, 10)
    assert chorus.set_output("vibrate", 1, 4) == [bytes([0x0F, 0x03, 0, 10, 4, 3, 0, 0])]


# -- detection -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "manufacturer", "uuids", "brand"),
    [
        ("LVS-Lush3", {}, [], "lovense"),
        ("LOVE-Max", {}, [], "lovense"),
        (None, {620: bytes([255, 33, 1])}, [], "lovense"),
        (None, {}, ["5a300001-0023-4bd4-bbd5-a6920e4c5653"], "lovense"),
        ("Bloom", {}, [], "wevibe"),
        ("Melt", {}, [], "wevibe-8bit"),
        ("Sync O", {}, [], "wevibe-chorus"),
        ("Chorus", {}, [], "wevibe-chorus"),
        ("LED", {}, ["6e400001-b5a3-f393-e0a9-e50e24dcca9e"], None),
        ("Scale", {}, ["0000fff0-0000-1000-8000-00805f9b34fb"], None),
        (None, {620: bytes([1, 2])}, [], None),
        ("lvs-lush", {}, [], None),
    ],
)
def test_detect_brand(name, manufacturer, uuids, brand) -> None:
    assert catalog.detect_brand(name, manufacturer, uuids) == brand


def test_manifest_matchers_match_catalog() -> None:
    """Every discovery matcher is accepted by detect_brand; no generic ones."""
    manifest = json.loads(
        (Path(catalog.__file__).parent / "manifest.json").read_text(encoding="utf-8")
    )
    for matcher in manifest["bluetooth"]:
        name = matcher.get("local_name", "").replace("*", "Toy")
        data = {}
        if "manufacturer_id" in matcher:
            data = {matcher["manufacturer_id"]: bytes(matcher["manufacturer_data_start"])}
        uuids = [matcher["service_uuid"]] if "service_uuid" in matcher else []
        assert catalog.detect_brand(name or None, data, uuids) is not None, matcher
        assert matcher.get("local_name") not in catalog.GENERIC_WEVIBE_NAMES
        assert not matcher.get("service_uuid", "").startswith(("6e400001", "0000fff0"))
