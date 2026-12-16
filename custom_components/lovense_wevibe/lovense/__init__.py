"""Lovense protocol: pure encode/decode logic, ported from Buttplug's Rust core.

Reference:
- buttplug-master/crates/buttplug_server/src/device/protocol_impl/lovense/
- docs.buttplug.io-master/stpihkal/protocols/lovense/index.md

This module has no Home Assistant imports so it can be unit-tested standalone.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from ..protocols import ButtplugProtocol, ButtplugProtocolError, ProgramStore, Request, Setting

# Matches BLE names like "LVS-EDGE36", "LVS-Lush3" (uppercase token + digits).
_BLE_NAME_RE = re.compile(r"LVS-([A-Z]+)\d+")

# 3rd-generation Lovense service UUIDs are variable: XY300001-002Z-4bd4-bbd5-
# a6920e4c5653, X = 0x4/0x5, Y = 0x0-0xF, Z = 0x3/0x4 (STPIHKAL notes). The
# tx/rx characteristics are derived from the service UUID itself.
_VARIABLE_SERVICE_RE = re.compile(r"^[0-9a-fA-F]{4}0001-002[34]-4bd4-bbd5-a6920e4c5653$")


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

#: the toy's own lights, remembered by the toy (STPIHKAL "Configure Toy Settings"):
#: the power/connection indicator on every toy, the white ring on the Domi
_LIGHT_RE = re.compile(r"^Light:([01])$")
_RING_RE = re.compile(r"^Alight:([01])$", re.IGNORECASE)
DOMI = "W"

# Read from Lovense Remote's own traffic (a PacketLogger trace):
#: Gemini's LED colour: GetColor; -> GetColor:1, SetColor:1|2|3; (red, green, blue)
_COLOR_RE = re.compile(r"^GetColor:(\d+)$")
COLORS = ("red", "green", "blue")
COLOR_MODELS = frozenset({"N"})
#: Spinel's heating: Heat:1;/Heat:0; -> HeatS:<state>:<on>; the toy also sends
#: HeatS on its own (e.g. when an attachment is changed)
_HEAT_RE = re.compile(r"^HeatS:(\d+):([01])$")
HEAT_MODELS = frozenset({"WD"})
#: Spinel's turbo ("burst"): BurstMode:1;/BurstMode:0; -> BurstMode:<state>:<on>;
#: the toy ends it by itself after BurstTime seconds and says so (BurstMode:0:0)
_BURST_RE = re.compile(r"^BurstMode:(\d+):([01])$")
_BURST_TIME_RE = re.compile(r"^BurstTime:(\d+)$")
TURBO_MODELS = frozenset({"WD"})
TURBO_TIMES = ("15", "30", "45", "60")


def _matches(pattern: re.Pattern[str]) -> Any:
    return lambda reply: pattern.match(reply.strip()) is not None


def _flag(pattern: re.Pattern[str], group: int = 1) -> Any:
    def parse(reply: str) -> bool | None:
        match = pattern.match(reply.strip())
        return None if match is None else match.group(group) == "1"

    return parse


def _turbo_time(reply: str) -> str | None:
    match = _BURST_TIME_RE.match(reply.strip())
    if match is None:
        return None
    seconds = int(match.group(1))  # other values (the app's slider allows them) round
    return min(TURBO_TIMES, key=lambda option: abs(int(option) - seconds))


def _color(reply: str) -> str | None:
    match = _COLOR_RE.match(reply.strip())
    if match is None:
        return None
    index = int(match.group(1)) - 1
    return COLORS[index] if 0 <= index < len(COLORS) else None


#: programs on the toy (Gemini, read from Lovense Remote's traffic): GetPatten; ->
#: P:0123 (the indexes); GetPatten:<n>; -> P<n>:<part>/<parts>:<digits>;
#: Pl<slot>:<part>/<parts>:<5 digits>; uploads, the last part is answered OK;
#: Remove:<n>; -> <free bytes>b
_PROGRAM_LIST_RE = re.compile(r"^P:(\d*)$")
_PROGRAM_PART_RE = re.compile(r"^P(\d):(\d+)/(\d+):(\d*)$")
_PROGRAM_REMOVED_RE = re.compile(r"^\d+b$")
PROGRAM_CHUNK = 5


class LovensePrograms(ProgramStore):
    def list_request(self) -> Request:
        return Request(b"GetPatten;", _matches(_PROGRAM_LIST_RE))

    def parse_list(self, reply: str) -> list[int] | None:
        match = _PROGRAM_LIST_RE.match(reply.strip())
        return None if match is None else sorted({int(digit) for digit in match.group(1)})

    def read_request(self, index: int) -> Request:
        return Request(
            f"GetPatten:{index};".encode(), lambda reply: self.parse_part(index, reply) is not None
        )

    def parse_part(self, index: int, reply: str) -> tuple[int, int, str] | None:
        match = _PROGRAM_PART_RE.match(reply.strip())
        if match is None or int(match.group(1)) != index:
            return None
        return int(match.group(2)), int(match.group(3)), match.group(4)

    def upload_commands(self, slot: int, digits: str) -> list[bytes]:
        if not 0 <= slot < self.slots:
            raise LovenseProtocolError(f"no program slot {slot}")
        if not digits or not digits.isdigit():
            raise LovenseProtocolError("a program is a string of digits 0-9")
        chunks = [digits[i : i + PROGRAM_CHUNK] for i in range(0, len(digits), PROGRAM_CHUNK)]
        return [
            f"Pl{slot}:{part}/{len(chunks)}:{chunk};".encode()
            for part, chunk in enumerate(chunks, start=1)
        ]

    def upload_done(self, reply: str) -> bool:
        return reply.strip().startswith("OK")

    def remove_request(self, index: int) -> Request:
        return Request(f"Remove:{index};".encode(), _matches(_PROGRAM_REMOVED_RE))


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


_DEVICE_TYPE_REPLY_RE = re.compile(r"^[A-Za-z]+:-?\d+(:[0-9A-Fa-f]*)?$")
_BATTERY_REPLY_RE = re.compile(r"^s?\d{1,3}$")


def is_device_type_reply(reply: str) -> bool:
    """True for a DeviceType; answer such as ``C:11:0082059AD3BD``."""
    return _DEVICE_TYPE_REPLY_RE.match(reply.strip()) is not None


def is_battery_reply(reply: str) -> bool:
    """True for a Battery; answer such as ``85`` or ``s85``."""
    return _BATTERY_REPLY_RE.match(reply.strip()) is not None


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

    @property
    def pending(self) -> bool:
        return bool(self._buffer)

    def flush(self) -> str | None:
        """Give up waiting for the ';': some replies come without one (e.g.
        Spinel's ``BurstMode:2:1``); the caller flushes once the toy goes quiet."""
        reply = bytes(self._buffer).decode("utf-8", errors="replace").strip()
        self._buffer.clear()
        return reply or None


class LovenseProtocol(ButtplugProtocol):
    """Encodes abstract outputs into Lovense wire commands for one device.

    Stateful bits mirror the Rust handlers:
    - rotate: positive speed = power-on direction; RotateChange is sent only
      when the sign actually flips (never at 0).
    - mply: full snapshot of all slots after each change.
    - stroker: oscillate via Mply; linear position is driven by the device
      layer's movement loop through FSetSite steps.
    """

    brand = "lovense"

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
            for output in self._outputs():
                self._multi_values.setdefault(int(output["index"]), 0)
        self._need_range_zeroed = model_key == "H"
        self._services: dict[str, dict[str, str]] = (brand_config or {}).get("services", {})

    # -- connection phase -----------------------------------------------------

    def service_candidates(self) -> dict[str, dict[str, str]]:
        return self._services

    def dynamic_tx_rx(self, service_uuid: str) -> dict[str, str] | None:
        return variable_tx_rx(service_uuid)

    def identify_request(self) -> Request:
        return Request(DEVICE_TYPE_CMD, is_device_type_reply)

    def parse_identify_reply(self, reply: str) -> tuple[str | None, int | None, str | None]:
        letter, version, mac = parse_device_type(reply)
        if letter is None:
            return None, None, None
        return resolve_model_key(letter, version), version, mac

    def identify_fallback(self, adv_name: str | None) -> str | None:
        return model_from_ble_name(adv_name)

    # -- capabilities ---------------------------------------------------------

    def keepalive_request(self) -> Request:
        return Request(DEVICE_TYPE_CMD, is_device_type_reply)

    def battery_request(self) -> Request:
        return Request(BATTERY_CMD, is_battery_reply)

    def parse_battery(self, reply: str) -> int | None:
        return parse_battery(reply)

    def power_off_command(self) -> bytes:
        return POWER_OFF_CMD

    def settings(self) -> dict[str, Setting]:
        settings = {
            "light_indicator": Setting(
                Request(b"GetLight;", _matches(_LIGHT_RE)),
                _flag(_LIGHT_RE),
                lambda on: b"Light:on;" if on else b"Light:off;",
            )
        }
        if self.model_letter == DOMI:
            settings["light_ring"] = Setting(
                Request(b"GetAlight;", _matches(_RING_RE)),
                _flag(_RING_RE),
                lambda on: b"ALight:On;" if on else b"ALight:Off;",
            )
        if self.model_letter in COLOR_MODELS:
            settings["light_color"] = Setting(
                Request(b"GetColor;", _matches(_COLOR_RE)),
                _color,
                lambda color: f"SetColor:{COLORS.index(color) + 1};".encode(),
                options=COLORS,
            )
        if self.model_letter in HEAT_MODELS:
            settings["heating"] = Setting(
                Request(b"HeatS;", _matches(_HEAT_RE)),
                _flag(_HEAT_RE, 2),
                lambda on: b"Heat:1;" if on else b"Heat:0;",
                off_on_stop=True,
            )
        if self.model_letter in TURBO_MODELS:
            settings["turbo"] = Setting(
                Request(b"BurstMode;", _matches(_BURST_RE)),
                _flag(_BURST_RE, 2),
                lambda on: b"BurstMode:1;" if on else b"BurstMode:0;",
                off_on_stop=True,
            )
            settings["turbo_time"] = Setting(
                Request(b"BurstTime;", _matches(_BURST_TIME_RE)),
                _turbo_time,
                lambda seconds: f"BurstTime:{seconds};".encode(),
                options=TURBO_TIMES,
            )
        return settings

    def programs(self) -> ProgramStore | None:
        # whether a model keeps programs shows when it answers GetPatten;
        return LovensePrograms()

    def diagnostic_queries(self) -> tuple[bytes, ...]:
        # all read-only: identity, capabilities, programs stored on the toy,
        # lights, Domi's auto-switch
        return (
            b"DeviceType;",
            b"GetCap;",
            b"DeviceInfo;",
            b"GetParts;",
            b"GetPatten;",
            b"GetLight;",
            b"GetAlight;",
            b"GetColor;",
            b"HeatS;",
            b"BurstMode;",
            b"BurstTime;",
            b"GetAS;",
        )

    def supports_linear_movement(self) -> bool:
        return self.variant == "stroker"

    # -- encoding ---------------------------------------------------------------

    def set_output(self, output_type: str, feature_index: int, value: int) -> list[bytes]:
        """Encode an output value change; returns the raw commands to write."""
        speed = value
        if self.variant == "single":
            if output_type not in ("vibrate", "oscillate"):
                raise LovenseProtocolError(f"variant 'single' has no {output_type} output")
            return [f"Vibrate:{speed};".encode()]

        if self.variant == "dual":
            # Rust: Vibrate{feature_index + 1}:speed;
            return [f"Vibrate{feature_index + 1}:{speed};".encode()]

        if self.variant == "max":
            if output_type == "constrict":
                return [f"Air:Level:{speed};".encode()]
            return [f"Vibrate:{speed};".encode()]

        if self.variant == "rotate":
            if output_type != "rotate":
                return [f"Vibrate:{speed};".encode()]
            if speed == 0:
                return [b"Rotate:0;"]
            commands: list[bytes] = []
            clockwise = speed > 0
            if clockwise != self._clockwise:
                commands.append(b"RotateChange;")
                self._clockwise = clockwise
            commands.append(f"Rotate:{abs(speed)};".encode())
            return commands

        if self.variant == "mply":
            if output_type not in ("vibrate", "oscillate", "rotate"):
                raise LovenseProtocolError(f"variant 'mply' has no {output_type} output")
            self._multi_values[feature_index] = abs(speed)
            return [self._mply_packet()]

        if self.variant == "stroker":
            if output_type != "oscillate":
                raise LovenseProtocolError(f"variant 'stroker' has no {output_type} output")
            # Motor 2 strokes with a fixed range; "H" devices need it zeroed on stop.
            second = 0 if speed == 0 and self._need_range_zeroed else 20
            return [f"Mply:{speed}:{second};".encode()]

        raise LovenseProtocolError(f"variant '{self.variant}' cannot set output")

    def encode_outputs(self, changes: list[tuple[str, int, int]]) -> list[bytes]:
        if self.variant != "mply" or not changes:
            return super().encode_outputs(changes)
        # every Mply packet is a full snapshot: send only the last one
        packet = b""
        for output_type, feature_index, value in changes:
            packet = self.set_output(output_type, feature_index, value)[-1]
        return [packet]

    def stop_all(self) -> list[bytes]:
        """Encode commands that stop every output."""
        if self.variant == "mply":
            self._multi_values = {int(o["index"]): 0 for o in self._outputs()}
            return [self._mply_packet()]
        commands: list[bytes] = []
        for output in self._outputs():
            if output["type"] == "hw_position_with_duration":
                continue  # the device layer holds the current stroke position
            commands.extend(self.set_output(output["type"], int(output["index"]), 0))
        return commands

    def position_step_command(self, position: int) -> bytes:
        if self.variant != "stroker":
            raise LovenseProtocolError(f"variant '{self.variant}' has no position output")
        return f"FSetSite:{position};".encode()

    def _mply_packet(self) -> bytes:
        values = [str(self._multi_values.get(int(o["index"]), 0)) for o in self._outputs()]
        return ("Mply:" + ":".join(values) + ";").encode()

    def _outputs(self) -> list[dict[str, Any]]:
        return self.definition.get("outputs", [])
