"""Unit tests for the WeVibe binary protocol port."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))

from custom_components.lovense_wevibe.wevibe import WeVibeProtocol

DEF_BLOOM = {
    "name": "WeVibe Bloom",
    "outputs": [{"type": "vibrate", "index": 0}],
    "inputs": [],
}
DEF_NOVA = {
    "name": "WeVibe Nova",
    "outputs": [{"type": "vibrate", "index": 0}, {"type": "vibrate", "index": 1}],
    "inputs": [],
}

_STOP = bytes([0x0F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])


def test_variant_selection() -> None:
    assert WeVibeProtocol(DEF_BLOOM, "Bloom").variant == "single"
    assert WeVibeProtocol(DEF_NOVA, "Nova").variant == "dual"


def test_initialize_commands() -> None:
    proto = WeVibeProtocol(DEF_BLOOM, "Bloom")
    assert proto.initialize_commands() == [
        bytes([0x0F, 0x03, 0x00, 0x99, 0x00, 0x03, 0x00, 0x00]),
        _STOP,
    ]


def test_single_vibrator_nibble_mirrors_rust() -> None:
    # Rust: num_vibrators == 1 -> int and ext both read speeds[0].
    proto = WeVibeProtocol(DEF_BLOOM, "Bloom")
    assert proto.set_output("vibrate", 0, 5) == [bytes([0x0F, 0x03, 0x00, 0x55, 0x00, 0x03, 0x00, 0x00])]
    assert proto.set_output("vibrate", 0, 15) == [bytes([0x0F, 0x03, 0x00, 0xFF, 0x00, 0x03, 0x00, 0x00])]


def test_dual_vibrator_nibbles() -> None:
    proto = WeVibeProtocol(DEF_NOVA, "Nova")
    # feature 0 = internal (high nibble), feature 1 = external (low nibble)
    assert proto.set_output("vibrate", 0, 15) == [bytes([0x0F, 0x03, 0x00, 0xF0, 0x00, 0x03, 0x00, 0x00])]
    assert proto.set_output("vibrate", 1, 3) == [bytes([0x0F, 0x03, 0x00, 0xF3, 0x00, 0x03, 0x00, 0x00])]


def test_zero_packet_on_full_stop() -> None:
    proto = WeVibeProtocol(DEF_NOVA, "Nova")
    proto.set_output("vibrate", 0, 10)
    proto.set_output("vibrate", 1, 5)
    assert proto.stop_all() == [_STOP]
    assert proto.set_output("vibrate", 0, 0) == [_STOP]


def test_no_battery_no_keepalive() -> None:
    proto = WeVibeProtocol(DEF_BLOOM, "Bloom")
    assert proto.battery_command() is None
    assert proto.keepalive_command() is None
    assert proto.power_off_command() is None
    assert proto.preset_command(1) is None
    assert proto.identifies_device is False
    assert proto.write_ack_mode is True
    assert proto.identify_fallback("Bloom") == "Bloom"


# -- WeVibe 8-bit -------------------------------------------------------------

def test_8bit_variant_and_no_init() -> None:
    from custom_components.lovense_wevibe.wevibe import WeVibe8BitProtocol

    proto = WeVibe8BitProtocol(DEF_NOVA, "Nova2")
    assert proto.variant == "dual"
    assert proto.brand == "wevibe-8bit"
    assert proto.initialize_commands() == []


def test_8bit_single_vibrator_packet() -> None:
    from custom_components.lovense_wevibe.wevibe import WeVibe8BitProtocol

    proto = WeVibe8BitProtocol(DEF_BLOOM, "Melt")
    # single: ext slot reads speeds[0] too -> both speed bytes s+3, status 3
    assert proto.set_output("vibrate", 0, 5) == [
        bytes([0x0F, 0x03, 0x00, 0x08, 0x08, 0x03, 0x00, 0x00])
    ]
    assert proto.set_output("vibrate", 0, 0) == [_STOP]


def test_8bit_dual_vibrator_packet() -> None:
    from custom_components.lovense_wevibe.wevibe import WeVibe8BitProtocol

    proto = WeVibe8BitProtocol(DEF_NOVA, "Nova2")
    # int speed 10 -> byte4 = 13; ext speed 5 -> byte3 = 8; status = 3
    assert proto.set_output("vibrate", 0, 10) == [
        bytes([0x0F, 0x03, 0x00, 0x03, 0x0D, 0x01, 0x00, 0x00])
    ]
    assert proto.set_output("vibrate", 1, 5) == [
        bytes([0x0F, 0x03, 0x00, 0x08, 0x0D, 0x03, 0x00, 0x00])
    ]
