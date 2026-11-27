"""Unit tests for the Lovense protocol port.

Run from the project root:  python3 -m pytest tests/ -q
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from custom_components.lovense_wevibe.lovense import (
    LovenseProtocol,
    LovenseProtocolError,
    LovenseResponseAccumulator,
    model_from_ble_name,
    parse_battery,
    parse_device_type,
    resolve_model_key,
    variant_for,
)

# Minimal device definitions mirroring lovense.yml entries.
DEF_SINGLE = {"name": "Lovense Device", "outputs": [{"type": "vibrate", "index": 0}], "inputs": []}
DEF_EDGE = {
    "name": "Lovense Edge",
    "outputs": [{"type": "vibrate", "index": 0}, {"type": "vibrate", "index": 1}],
    "inputs": [],
}
DEF_NORA = {
    "name": "Lovense Nora",
    "outputs": [{"type": "vibrate", "index": 0}, {"type": "rotate", "index": 1}],
    "inputs": [],
}
DEF_MAX = {
    "name": "Lovense Max",
    "outputs": [{"type": "vibrate", "index": 0}, {"type": "constrict", "index": 1}],
    "inputs": [],
}
DEF_FLEXER = {
    "name": "Lovense Flexer",
    "outputs": [
        {"type": "vibrate", "index": 0},
        {"type": "vibrate", "index": 1},
        {"type": "oscillate", "index": 2},
    ],
    "inputs": [],
}
DEF_SOLACE = {
    "name": "Lovense Solace",
    "outputs": [{"type": "oscillate", "index": 0}],
    "inputs": [],
}
DEF_SOLACE_PRO = {
    "name": "Lovense Solace Pro",
    "outputs": [
        {"type": "hw_position_with_duration", "index": 0},
        {"type": "oscillate", "index": 0},
    ],
    "inputs": [],
}


# -- variant selection ----------------------------------------------------

def test_variant_selection() -> None:
    assert variant_for(DEF_SINGLE, "S") == "single"
    assert variant_for(DEF_EDGE, "P") == "dual"
    assert variant_for(DEF_NORA, "C") == "rotate"
    assert variant_for(DEF_MAX, "B") == "max"
    assert variant_for(DEF_FLEXER, "EI") == "mply"
    assert variant_for(DEF_SINGLE, "H") == "stroker"  # Solace
    assert variant_for(DEF_SINGLE, "BA") == "stroker"


# -- command encoding -----------------------------------------------------

def test_single_vibrate() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    assert proto.set_output("vibrate", 0, 10) == [b"Vibrate:10;"]


def test_single_oscillate_uses_vibrate() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    assert proto.set_output("oscillate", 0, 5) == [b"Vibrate:5;"]


def test_dual_indexing_matches_rust() -> None:
    proto = LovenseProtocol(DEF_EDGE, "P")
    assert proto.set_output("vibrate", 0, 7) == [b"Vibrate:1:7;"]
    assert proto.set_output("vibrate", 1, 3) == [b"Vibrate:2:3;"]


def test_max_constrict() -> None:
    proto = LovenseProtocol(DEF_MAX, "B")
    assert proto.set_output("vibrate", 0, 10) == [b"Vibrate:10;"]
    assert proto.set_output("constrict", 1, 3) == [b"Air:Level:3;"]


def test_nora_rotate_initial_positive_does_not_toggle() -> None:
    proto = LovenseProtocol(DEF_NORA, "C")
    assert proto.set_output("rotate", 1, 20) == [b"Rotate:20;"]


def test_nora_rotate_negative_toggles_once() -> None:
    proto = LovenseProtocol(DEF_NORA, "C")
    assert proto.set_output("rotate", 1, -20) == [b"RotateChange;", b"Rotate:20;"]
    assert proto.set_output("rotate", 1, -10) == [b"Rotate:10;"]


def test_nora_rotate_negative_then_positive_toggles_back() -> None:
    proto = LovenseProtocol(DEF_NORA, "C")
    assert proto.set_output("rotate", 1, -20) == [b"RotateChange;", b"Rotate:20;"]
    assert proto.set_output("rotate", 1, 20) == [b"RotateChange;", b"Rotate:20;"]


def test_nora_rotate_zero_does_not_toggle() -> None:
    proto = LovenseProtocol(DEF_NORA, "C")
    assert proto.set_output("rotate", 1, 0) == [b"Rotate:0;"]
    assert proto.set_output("rotate", 1, -20) == [b"RotateChange;", b"Rotate:20;"]
    assert proto.set_output("rotate", 1, -10) == [b"Rotate:10;"]


def test_mply_full_snapshot() -> None:
    proto = LovenseProtocol(DEF_FLEXER, "EI")
    assert proto.set_output("vibrate", 0, 10) == [b"Mply:10:0:0;"]
    assert proto.set_output("vibrate", 1, 15) == [b"Mply:10:15:0;"]
    assert proto.set_output("oscillate", 2, 5) == [b"Mply:10:15:5;"]
    # rotate on mply devices stores absolute speed in the same slot
    assert proto.set_output("rotate", 0, -20) == [b"Mply:20:15:5;"]


def test_stop_all() -> None:
    assert LovenseProtocol(DEF_SINGLE, "S").stop_all() == [b"Vibrate:0;"]
    assert LovenseProtocol(DEF_EDGE, "P").stop_all() == [b"Vibrate:1:0;", b"Vibrate:2:0;"]
    assert LovenseProtocol(DEF_NORA, "C").stop_all() == [b"Vibrate:0;", b"Rotate:0;"]
    assert LovenseProtocol(DEF_FLEXER, "EI").stop_all() == [b"Mply:0:0:0;"]


def test_unsupported_output_raises() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    try:
        proto.set_output("rotate", 0, 5)
    except LovenseProtocolError:
        return
    raise AssertionError("expected LovenseProtocolError")


# -- parsing --------------------------------------------------------------

def test_accumulator_single_packet() -> None:
    acc = LovenseResponseAccumulator()
    assert acc.feed(b"OK;") == ["OK"]


def test_accumulator_split_packets() -> None:
    acc = LovenseResponseAccumulator()
    assert acc.feed(b"C:1") == []
    assert acc.feed(b"1:0082059AD3") == []
    assert acc.feed(b"BD;") == ["C:11:0082059AD3BD"]


def test_accumulator_two_replies_in_one_packet() -> None:
    acc = LovenseResponseAccumulator()
    assert acc.feed(b"OK;85;") == ["OK", "85"]


def test_parse_device_type() -> None:
    assert parse_device_type("C:11:0082059AD3BD;") == ("C", 11, "0082059AD3BD")
    assert parse_device_type("garbage") == (None, None, None)


def test_parse_battery() -> None:
    assert parse_battery("85;") == 85
    assert parse_battery("s85;") == 85
    assert parse_battery("Battery:85;") == 85
    assert parse_battery("junk") is None


def test_model_from_ble_name() -> None:
    assert model_from_ble_name("LVS-EDGE36") == "EDGE"
    assert model_from_ble_name("LVS-Lush3") is None  # lowercase does not match Rust regex
    assert model_from_ble_name(None) is None


def test_apply_identify_reply_reselects_variant() -> None:
    # Identification flow: parse the reply, resolve the config key, rebuild the
    # protocol against the definition from the device table (Max example).
    proto = LovenseProtocol(DEF_SINGLE)
    model_key, version, mac = proto.apply_identify_reply("B:10:001122334455;")
    assert (model_key, version, mac) == ("B", 10, "001122334455")
    rebuilt = LovenseProtocol(DEF_MAX, model_key)
    assert rebuilt.variant == "max"
    assert rebuilt.set_output("constrict", 1, 3) == [b"Air:Level:3;"]


def test_resolve_model_key_flexer_firmware() -> None:
    assert resolve_model_key("EI", 3) == "EI-FW3"
    assert resolve_model_key("EI", 5) == "EI-FW3"
    assert resolve_model_key("EI", 2) == "EI"
    assert resolve_model_key("EI", None) == "EI"
    assert resolve_model_key("P", 10) == "P"


def test_variable_service_uuid_resolution() -> None:
    from custom_components.lovense_wevibe.lovense import variable_tx_rx

    # known table variant resolves to the same tx/rx as the static map
    assert variable_tx_rx("4e300001-0023-4bd4-bbd5-a6920e4c5653") == {
        "tx": "4e300002-0023-4bd4-bbd5-a6920e4c5653",
        "rx": "4e300003-0023-4bd4-bbd5-a6920e4c5653",
    }
    # unknown firmware variant not present in the device-config table
    assert variable_tx_rx("5b300001-0024-4bd4-bbd5-a6920e4c5653") == {
        "tx": "5b300002-0024-4bd4-bbd5-a6920e4c5653",
        "rx": "5b300003-0024-4bd4-bbd5-a6920e4c5653",
    }
    # non-Lovense UUIDs are rejected
    assert variable_tx_rx("6e400001-b5a3-f393-e0a9-e50e24dcca9e") is None
    assert variable_tx_rx("f000bb03-0451-4000-b000-000000000000") is None


def test_lovense_dynamic_tx_rx_hook() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    assert proto.dynamic_tx_rx("5b300001-0024-4bd4-bbd5-a6920e4c5653") == {
        "tx": "5b300002-0024-4bd4-bbd5-a6920e4c5653",
        "rx": "5b300003-0024-4bd4-bbd5-a6920e4c5653",
    }
    assert proto.dynamic_tx_rx("0000fff0-0000-1000-8000-00805f9b34fb") is None


# -- strokers -------------------------------------------------------------

def test_solace_oscillate_mply_zeroed_on_stop() -> None:
    proto = LovenseProtocol(DEF_SOLACE, "H")
    assert proto.set_output("oscillate", 0, 10) == [b"Mply:10:20;"]
    # "H" devices zero motor 2 on stop (need_range_zerod).
    assert proto.set_output("oscillate", 0, 0) == [b"Mply:0:0;"]


def test_solace_pro_oscillate_holds_range() -> None:
    proto = LovenseProtocol(DEF_SOLACE_PRO, "BA")
    assert proto.set_output("oscillate", 0, 10) == [b"Mply:10:20;"]
    # "BA" devices keep motor 2 at the full stroke range when stopped.
    assert proto.set_output("oscillate", 0, 0) == [b"Mply:0:20;"]


def test_position_state_and_step_command() -> None:
    proto = LovenseProtocol(DEF_SOLACE_PRO, "BA")
    assert proto.set_position(100, 500) == []
    assert proto.position_goal == 100
    assert proto.position_duration_ms == 500
    proto.set_position_current(42)
    assert proto.position_current == 42
    assert proto.position_step_command(42) == b"FSetSite:42;"


def test_stroker_stop_all_holds_position() -> None:
    proto = LovenseProtocol(DEF_SOLACE_PRO, "BA")
    proto.set_position_current(42)
    proto.set_position(100, 500)
    commands = proto.stop_all()
    assert commands == [b"Mply:0:20;"]
    assert proto.position_goal == 42  # hold, not yanked to 0
    assert proto.position_duration_ms == 0


def test_position_on_non_stroker_raises() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    try:
        proto.set_position(50, 0)
    except LovenseProtocolError:
        return
    raise AssertionError("expected LovenseProtocolError")


# -- protocol interface hooks ----------------------------------------------

def test_interface_hooks() -> None:
    proto = LovenseProtocol(DEF_SINGLE, "S")
    assert proto.identifies_device is True
    assert proto.write_ack_mode is False
    assert proto.keepalive_command() == b"DeviceType;"
    assert proto.battery_command() == b"Battery;"
    assert proto.power_off_command() == b"PowerOff;"
    assert proto.preset_command(3) == b"Preset:3;"
    assert proto.supports_linear_movement() is False
    assert LovenseProtocol(DEF_SOLACE_PRO, "BA").supports_linear_movement() is True
    assert proto.identify_commands() == [b"DeviceType;"]
    assert proto.identify_fallback("LVS-EDGE36") == "EDGE"


def test_preset_only_for_documented_models() -> None:
    # STPIHKAL: Preset works on Lush, Hush, Ambi, Domi, Edge, Osci.
    for letter in ("S", "Z", "L", "W", "P", "O"):
        assert LovenseProtocol(DEF_SINGLE, letter).preset_command(2) == b"Preset:2;"
    # Nora and others answer "ER;" to Preset — the entity is not created.
    assert LovenseProtocol(DEF_NORA, "C").preset_command(0) is None
    assert LovenseProtocol(DEF_SINGLE, None).preset_command(0) is None
