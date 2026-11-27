"""WeVibe protocol: binary GATT protocol, ported from Buttplug's Rust core.

Reference:
- buttplug-master/crates/buttplug_server/src/device/protocol_impl/wevibe.rs
- buttplug-master/crates/buttplug_server_device_config/device-config/protocols/wevibe.yml

WeVibe devices are identified purely by their advertised name (the Rust core
uses generic_protocol_initializer_setup!, i.e. no identification exchange).
Vibration is packed into one byte: high nibble = internal (first) vibrator,
low nibble = external (second) vibrator; an all-zero payload stops the device.
Writes require a GATT acknowledgement.
"""

from __future__ import annotations

from typing import Any

from ..protocols import ButtplugProtocol, ButtplugProtocolError

#: initialize packets written right after connect (Rust WeVibeInitializer)
_INIT_WAKE = bytes([0x0F, 0x03, 0x00, 0x99, 0x00, 0x03, 0x00, 0x00])
_INIT_STOP = bytes([0x0F, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])


class WeVibeProtocol(ButtplugProtocol):
    """WeVibe toys: 1-2 vibrators packed into nibbles of one payload byte."""

    brand = "wevibe"
    write_ack_mode = True

    def __init__(
        self,
        device_def: dict[str, Any],
        model_key: str | None = None,
        brand_config: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(device_def, model_key)
        vibrators = [o for o in device_def.get("outputs", []) if o["type"] == "vibrate"]
        self.variant = "single" if len(vibrators) == 1 else "dual"
        self._speeds: dict[int, int] = {int(o["index"]): 0 for o in vibrators}
        self._num_vibrators = len(vibrators)
        self._services = (brand_config or {}).get("services", {})

    # -- connection phase ---------------------------------------------------

    def service_candidates(self) -> dict[str, dict[str, str]]:
        return self._services

    def initialize_commands(self) -> list[bytes]:
        # Wake the device, then stop it (Rust WeVibeInitializer::initialize).
        return [_INIT_WAKE, _INIT_STOP]

    def identify_fallback(self, adv_name: str | None) -> str | None:
        return adv_name  # advertised name doubles as the device-config key

    # -- encoding -----------------------------------------------------------

    def set_output(self, output_type: str, feature_index: int, value: int) -> list[bytes]:
        if output_type != "vibrate":
            raise ButtplugProtocolError(f"wevibe has no {output_type} output")
        max_speed = self._max_speed(feature_index)
        self._speeds[feature_index] = max(0, min(max_speed, value))
        return [self._packet()]

    def _max_speed(self, feature_index: int) -> int:
        for output in self.definition.get("outputs", []):
            if output["type"] == "vibrate" and int(output["index"]) == feature_index:
                return int((output.get("range") or (0, 15))[1])
        return 15

    def _packet(self) -> bytes:
        # Rust: int = speeds[0], ext = speeds[1] when dual, speeds[0] when single.
        max_vibrators = 1 if self._num_vibrators > 1 else 0
        r_speed_int = min(15, self._speeds.get(0, 0))
        r_speed_ext = min(15, self._speeds.get(max_vibrators, 0))
        if r_speed_int == 0 and r_speed_ext == 0:
            return _INIT_STOP
        return bytes(
            [
                0x0F,
                0x03,
                0x00,
                r_speed_ext | (r_speed_int << 4),
                0x00,
                0x03,
                0x00,
                0x00,
            ]
        )

    def stop_all(self) -> list[bytes]:
        for index in list(self._speeds):
            self._speeds[index] = 0
        return [_INIT_STOP]


class WeVibe8BitProtocol(WeVibeProtocol):
    """Older WeVibe generation (Melt, Moxie, Vector...): 8-bit speed packet.

    Same GATT service and identification-by-name as WeVibe, but the vibration
    payload carries each speed in its own byte (speed + 3) plus a status byte,
    and there are no wake/stop init packets (wevibe8bit.rs).
    """

    brand = "wevibe-8bit"

    def initialize_commands(self) -> list[bytes]:
        return []  # the 8-bit generation needs no init exchange

    def _packet(self) -> bytes:
        max_vibrators = 1 if self._num_vibrators > 1 else 0
        r_speed_int = self._speeds.get(0, 0)
        r_speed_ext = self._speeds.get(max_vibrators, 0)
        if r_speed_int == 0 and r_speed_ext == 0:
            return _INIT_STOP
        status_byte = (2 if r_speed_ext else 0) | (1 if r_speed_int else 0)
        return bytes(
            [
                0x0F,
                0x03,
                0x00,
                r_speed_ext + 3,
                r_speed_int + 3,
                status_byte,
                0x00,
                0x00,
            ]
        )


class WeVibeChorusProtocol(WeVibeProtocol):
    """Chorus generation (Chorus, Sync 2, Sync O...): raw speed bytes.

    Like the 8-bit packet but with raw speeds and a flipped motor order
    (byte 3 = internal, byte 4 = external) per wevibe_chorus.rs.
    """

    brand = "wevibe-chorus"

    def initialize_commands(self) -> list[bytes]:
        return []  # no init exchange

    def _packet(self) -> bytes:
        max_vibrators = 1 if self._num_vibrators > 1 else 0
        r_speed_int = self._speeds.get(0, 0)
        r_speed_ext = self._speeds.get(max_vibrators, 0)
        if r_speed_int == 0 and r_speed_ext == 0:
            return _INIT_STOP
        status_byte = (2 if r_speed_ext else 0) | (1 if r_speed_int else 0)
        return bytes(
            [
                0x0F,
                0x03,
                0x00,
                r_speed_int,
                r_speed_ext,
                status_byte,
                0x00,
                0x00,
            ]
        )
