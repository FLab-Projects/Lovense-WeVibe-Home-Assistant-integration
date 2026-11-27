"""Lovense protocol: pure encode/decode logic, ported from Buttplug's Rust core.

Reference:
- buttplug-master/crates/buttplug_server/src/device/protocol_impl/lovense/
- docs.buttplug.io-master/stpihkal/protocols/lovense/index.md

This module has no Home Assistant imports so it can be unit-tested standalone.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from ..protocols import ButtplugProtocol, ButtplugProtocolError

# Matches BLE names like "LVS-EDGE36", "LVS-Lush3" (uppercase token + digits).
_BLE_NAME_RE = re.compile(r"LVS-([A-Z]+)\d+")

# 3rd-generation Lovense service UUIDs are variable: XY300001-002Z-4bd4-bbd5-
# a6920e4c5653, X = 0x4/0x5, Y = 0x0-0xF, Z = 0x3/0x4 (STPIHKAL notes). The
# tx/rx characteristics are derived from the service UUID itself.
_VARIABLE_SERVICE_RE = re.compile(
    r"^[0-9a-fA-F]{4}0001-002[34]-4bd4-bbd5-a6920e4c5653$"
)


def variable_tx_rx(service_uuid: str) -> dict[str, str] | None:
    """Resolve {tx, rx} for a 3rd-gen variable service UUID, or None.

    Service XY300001-002Z-… carries tx as XY300002-002Z-… and rx as
    XY300003-002Z-… (same pattern as the static table).
    """
    if _VARIABLE_SERVICE_RE.match(service_uuid) is None:
        return None
    head, rest = service_uuid.split("-", 1)
    return {
        "tx": f"{head[:4]}0002-{rest}",
        "rx": f"{head[:4]}0003-{rest}",
    }

#: keepalive / identification / battery / power-off packets
DEVICE_TYPE_CMD = b"DeviceType;"
BATTERY_CMD = b"Battery;"
POWER_OFF_CMD = b"PowerOff;"


class LovenseProtocolError(ButtplugProtocolError):
    """Raised when a command cannot be encoded for the selected device variant."""


Variant = Literal["single", "dual", "max", "rotate", "mply", "stroker", "unsupported"]


def variant_for(device_def: dict[str, Any], model_letter: str | None) -> Variant:
    """Select the actuator variant exactly like LovenseInitializer in the Rust core."""
    outputs: list[dict[str, Any]] = device_def.get("outputs", [])
    out_count = len(outputs)
    types = [o["type"] for o in outputs]
    vibrator_count = sum(1 for t in types if t in ("vibrate", "oscillate"))
    vibrate_count = types.count("vibrate")
    rotate_count = types.count("rotate")
    constrict_count = types.count("constrict")

    if model_letter in ("BA", "H"):
        return "stroker"
    if out_count == 1:
        return "single"
    if out_count == 2 and vibrate_count == 1 and constrict_count == 1:
        return "max"
    if out_count == 2 and vibrate_count == 1 and rotate_count == 1:
        return "rotate"
    if (vibrator_count == 2 and out_count > 2) or vibrator_count > 2:
        return "mply"
    if out_count == 0:
        return "unsupported"
    return "dual"


def parse_device_type(response: str) -> tuple[str | None, int | None, str | None]:
    """Parse a DeviceType; reply like ``C:11:0082059AD3BD;``.

    Returns (model letter, firmware version, mac address). Mirrors
    lovense_model_resolver(): parts[0] is the letter, parts[1] the version.
    """
    parts = response.strip().rstrip(";").split(":")
    if len(parts) < 2 or not parts[0]:
        return None, None, None
    letter = parts[0]
    version = int(parts[1]) if parts[1].lstrip("-").isdigit() else None
    mac = parts[2] if len(parts) > 2 and parts[2] else None
    return letter, version, mac


def model_from_ble_name(name: str | None) -> str | None:
    """Fallback identification from the advertised name (Rust identifier fallback)."""
    if not name:
        return None
    match = _BLE_NAME_RE.match(name)
    return match.group(1) if match else None


def resolve_model_key(letter: str, version: int | None) -> str:
    """Map an identified model letter to the device-config key.

    Port of lovense_model_resolver(): Flexer ("EI") firmware 3+ controls its
    actuators separately and has its own definition ("EI-FW3").
    """
    if letter == "EI" and version is not None and version >= 3:
        return "EI-FW3"
    return letter


def parse_battery(response: str) -> int | None:
    """Parse a Battery; reply: ``85;`` or ``s85;`` (Rust parser semantics)."""
    value = response.strip().rstrip(";")
    if ":" in value:
        value = value.rsplit(":", 1)[-1]
    value = value.removeprefix("s")
    try:
        return int(value)
    except ValueError:
        return None


class LovenseResponseAccumulator:
    """Accumulates raw BLE notification chunks into complete ';'-terminated replies.

    Lovense replies are frequently split across 20-byte BLE packets, so a single
    notification is not guaranteed to hold a whole reply.
    """

    def __init__(self) -> None:
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[str]:
        """Feed raw bytes, return every complete reply found (without the trailing ';')."""
        self._buffer.extend(data)
        replies: list[str] = []
        while True:
            end = self._buffer.find(b";")
            if end == -1:
                break
            reply = bytes(self._buffer[:end]).decode("utf-8", errors="replace").strip()
            del self._buffer[: end + 1]
            if reply:
                replies.append(reply)
        return replies


class LovenseProtocol(ButtplugProtocol):
    """Encodes abstract outputs into Lovense wire commands for one device.

    Stateful bits (rotation direction, Mply snapshot, stroker position) mirror
    the Rust handlers:
    - rotate: positive speed = power-on direction (clockwise=True initially),
      RotateChange; sent only when the sign actually flips (never at 0).
    - mply: full snapshot of all slots after each change (Rust never sends -1).
    - stroker: oscillate via Mply, linear position via the device layer's
      FSetSite movement loop (update_linear_movement port).
    """

    brand = "lovense"
    identifies_device = True

    #: models where STPIHKAL documents Preset: support
    #: (Lush, Hush, Ambi, Domi, Edge, Osci); others answer "ER;".
    _PRESET_MODEL_LETTERS = frozenset({"S", "Z", "L", "W", "P", "O"})

    def __init__(
        self,
        device_def: dict[str, Any],
        model_key: str | None = None,
        brand_config: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(device_def, model_key)
        self.model_letter = model_key
        self.variant = variant_for(device_def, model_key)
        self._clockwise = True
        self._multi_values: dict[int, int] = {}
        if self.variant == "mply":
            for output in device_def.get("outputs", []):
                self._multi_values.setdefault(int(output["index"]), 0)
        # Stroker linear movement state (LovenseStrokerState in the Rust core).
        # FSetSite is driven by the device layer's movement loop.
        self._stroker_position_goal = 0
        self._stroker_current_position = 0
        self._stroker_duration_ms = 0
        self._need_range_zerod = model_key == "H"
        self._services = (brand_config or {}).get("services", {})

    # -- connection phase ---------------------------------------------------

    def service_candidates(self) -> dict[str, dict[str, str]]:
        return self._services

    def dynamic_tx_rx(self, service_uuid: str) -> dict[str, str] | None:
        return variable_tx_rx(service_uuid)

    def identify_commands(self) -> list[bytes]:
        return [DEVICE_TYPE_CMD]

    def apply_identify_reply(
        self, reply: str
    ) -> tuple[str | None, int | None, str | None]:
        letter, version, mac = parse_device_type(reply)
        if letter is None:
            return None, None, None
        return resolve_model_key(letter, version), version, mac

    def identify_fallback(self, adv_name: str | None) -> str | None:
        return model_from_ble_name(adv_name)

    # -- capabilities --------------------------------------------------------

    def keepalive_command(self) -> bytes:
        return DEVICE_TYPE_CMD

    def battery_command(self) -> bytes:
        return BATTERY_CMD

    def power_off_command(self) -> bytes:
        return POWER_OFF_CMD

    def preset_command(self, index: int) -> bytes | None:
        if self.model_letter not in self._PRESET_MODEL_LETTERS:
            return None
        return f"Preset:{index};".encode()

    def supports_linear_movement(self) -> bool:
        return self.variant == "stroker"

    # -- encoding -----------------------------------------------------------

    def set_output(
        self, output_type: str, feature_index: int, value: float
    ) -> list[bytes]:
        """Encode an output value change; returns the raw commands to write."""
        speed = round(value)
        if self.variant == "single":
            if output_type not in ("vibrate", "oscillate"):
                raise LovenseProtocolError(f"variant 'single' has no {output_type} output")
            return [f"Vibrate:{speed};".encode()]

        if self.variant == "dual":
            # Rust: Vibrate{feature_index + 1}:speed;
            return [f"Vibrate:{feature_index + 1}:{speed};".encode()]

        if self.variant == "max":
            if output_type == "constrict":
                return [f"Air:Level:{speed};".encode()]
            return [f"Vibrate:{speed};".encode()]

        if self.variant == "rotate":
            if output_type == "rotate":
                commands: list[bytes] = []
                if speed != 0:
                    clockwise = speed > 0
                    if clockwise != self._clockwise:
                        commands.append(b"RotateChange;")
                        self._clockwise = clockwise
                    commands.append(f"Rotate:{abs(speed)};".encode())
                else:
                    commands.append(b"Rotate:0;")
                return commands
            return [f"Vibrate:{speed};".encode()]

        if self.variant == "mply":
            if output_type not in ("vibrate", "oscillate", "rotate"):
                raise LovenseProtocolError(f"variant 'mply' has no {output_type} output")
            self._multi_values[feature_index] = abs(speed)
            return [self._mply_packet()]

        if self.variant == "stroker":
            if output_type != "oscillate":
                raise LovenseProtocolError(f"variant 'stroker' has no {output_type} output")
            if speed == 0:
                # Hold the current stroke position (Rust: goal = current, duration 0).
                self._stroker_duration_ms = 0
                self._stroker_position_goal = self._stroker_current_position
            # Motor 2 strokes with a fixed range; "H" devices need it zeroed on stop.
            second = 0 if speed == 0 and self._need_range_zerod else 20
            return [f"Mply:{speed}:{second};".encode()]

        raise LovenseProtocolError(f"variant '{self.variant}' cannot set output")

    def _mply_packet(self) -> bytes:
        values = [str(self._multi_values.get(int(o["index"]), 0)) for o in self._def_outputs()]
        return ("Mply:" + ":".join(values) + ";").encode()

    def _def_outputs(self) -> list[dict[str, Any]]:
        return self.definition.get("outputs", [])

    # -- stroker linear position ------------------------------------------

    @property
    def position_goal(self) -> int:
        return self._stroker_position_goal

    @property
    def position_current(self) -> int:
        return self._stroker_current_position

    @property
    def position_duration_ms(self) -> int:
        return self._stroker_duration_ms

    def set_position(self, position: int, duration_ms: int) -> list[bytes]:
        """Set the linear goal position; the device layer drives FSetSite.

        Mirrors handle_hw_position_with_duration_cmd(): no immediate command,
        the movement loop picks the new goal up on its next iteration.
        """
        if self.variant != "stroker":
            raise LovenseProtocolError(f"variant '{self.variant}' has no position output")
        self._stroker_position_goal = int(position)
        self._stroker_duration_ms = int(duration_ms)
        return []

    def set_position_current(self, position: int) -> None:
        self._stroker_current_position = position

    def position_step_command(self, position: int) -> bytes:
        """One FSetSite step of the stroker movement loop."""
        return f"FSetSite:{position};".encode()

    def stop_all(self) -> list[bytes]:
        """Encode commands that stop every output (send before disconnecting)."""
        commands: list[bytes] = []
        for output in self._def_outputs():
            output_type = output["type"]
            if self.variant == "mply":
                continue
            if output_type == "hw_position_with_duration":
                # Hold the current stroke position instead of yanking it to 0.
                self._stroker_duration_ms = 0
                self._stroker_position_goal = self._stroker_current_position
                continue
            commands.extend(self.set_output(output_type, int(output["index"]), 0))
        if self.variant == "mply":
            self._multi_values = {int(o["index"]): 0 for o in self._def_outputs()}
            commands.append(self._mply_packet())
        return commands

    @staticmethod
    def pattern_commands(levels: list[int]) -> list[bytes]:
        """Encode a software vibration pattern (each level is 0-20)."""
        return [f"Vibrate:{level};".encode() for level in levels]
