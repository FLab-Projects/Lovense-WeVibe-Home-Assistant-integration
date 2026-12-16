"""Common protocol interface implemented by every brand module.

Mirrors the split between Buttplug's ProtocolHandler (device logic) and the
hardware layer: brand modules know nothing about GATT, the device layer knows
nothing about vendor command syntax. No Home Assistant imports here.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


class ButtplugProtocolError(Exception):
    """Raised when a command cannot be encoded by the selected protocol."""


@dataclass(frozen=True, slots=True)
class Request:
    """A command that expects a notification reply.

    ``accepts`` tells the transport which reply belongs to this request, so a
    late answer to an earlier request is never mistaken for the current one.
    """

    command: bytes
    accepts: Callable[[str], bool]


@dataclass(frozen=True)
class Setting:
    """Something the toy keeps and reports itself: a light, its colour, heating.

    ``parse`` turns a reply into the value (None: not about this setting); it
    sees the answer to ``read`` and also replies nobody asked for, since some
    toys report a change on their own. Without ``options`` the value is on/off
    (a switch); with them it is one of the named options (a select).
    """

    read: Request
    parse: Callable[[str], Any]
    command: Callable[[Any], bytes]
    options: tuple[str, ...] = ()
    #: switched off by "Stop all" (heating) and never left on by a panic
    off_on_stop: bool = False


class ProgramStore:
    """Patterns stored on the toy itself, which its own button plays.

    A program is a string of digits 0-9 (strength), one per PROGRAM_STEP_MS.
    """

    #: how many programs a toy keeps
    slots = 10

    def list_request(self) -> Request:
        raise NotImplementedError

    def parse_list(self, reply: str) -> list[int] | None:
        raise NotImplementedError

    def read_request(self, index: int) -> Request:
        raise NotImplementedError

    def parse_part(self, index: int, reply: str) -> tuple[int, int, str] | None:
        """(part, parts, digits) of one piece of a program, or None."""
        raise NotImplementedError

    def upload_commands(self, slot: int, digits: str) -> list[bytes]:
        raise NotImplementedError

    def upload_done(self, reply: str) -> bool:
        raise NotImplementedError

    def remove_request(self, index: int) -> Request:
        raise NotImplementedError


class ButtplugProtocol:
    """Base class for vendor protocol implementations.

    Commands are raw bytes written to the TX characteristic. Capabilities are
    reported through the ``*_request``/``*_command`` hooks: the device layer
    and the entity platforms only expose what the protocol supports.
    """

    brand: str = ""
    #: writes need a GATT acknowledgement (write-with-response)
    write_ack_mode = False

    def __init__(self, device_def: dict[str, Any], model_key: str | None = None) -> None:
        self.definition = device_def
        self.model_key = model_key
        self.variant: str = "unsupported"

    # -- connection phase -----------------------------------------------------

    def service_candidates(self) -> dict[str, dict[str, str]]:
        """GATT services this brand may use: {service_uuid: {tx, rx}}."""
        return {}

    def dynamic_tx_rx(self, service_uuid: str) -> dict[str, str] | None:
        """Resolve {tx, rx} for a service UUID missing from the static table."""
        return None

    def initialize_commands(self) -> list[bytes]:
        """Commands written once right after connecting (no reply expected)."""
        return []

    def identify_request(self) -> Request | None:
        """Identification exchange, or None when the brand identifies by name."""
        return None

    def parse_identify_reply(self, reply: str) -> tuple[str | None, int | None, str | None]:
        """Parse an identification reply into (model_key, firmware, mac)."""
        return None, None, None

    def identify_fallback(self, adv_name: str | None) -> str | None:
        """Model key derived from the advertised name."""
        return None

    # -- capabilities ---------------------------------------------------------

    def keepalive_request(self) -> Request | None:
        """Idle ping, or None when the brand needs no keepalive."""
        return None

    def battery_request(self) -> Request | None:
        """Battery query, or None when unsupported."""
        return None

    def parse_battery(self, reply: str) -> int | None:
        """Battery percentage from a battery reply."""
        return None

    def power_off_command(self) -> bytes | None:
        """Power-off command, or None when unsupported."""
        return None

    def settings(self) -> dict[str, Setting]:
        """What the toy keeps itself and can be read and changed (key -> setting)."""
        return {}

    def programs(self) -> ProgramStore | None:
        """Patterns the toy can keep itself (None: not this brand)."""
        return None

    def diagnostic_queries(self) -> tuple[bytes, ...]:
        """Read-only questions whose raw answers help support new models."""
        return ()

    def supports_linear_movement(self) -> bool:
        """True when the stroker position loop applies."""
        return False

    # -- outputs --------------------------------------------------------------

    def set_output(self, output_type: str, feature_index: int, value: int) -> list[bytes]:
        """Encode an output change; returns raw commands to write."""
        raise ButtplugProtocolError(f"{self.brand}: no outputs supported")

    def encode_outputs(self, changes: list[tuple[str, int, int]]) -> list[bytes]:
        """Encode several output changes at once (one flush of the scheduler)."""
        commands: list[bytes] = []
        for output_type, feature_index, value in changes:
            commands.extend(self.set_output(output_type, feature_index, value))
        return commands

    def stop_all(self) -> list[bytes]:
        """Encode commands that stop every output."""
        raise ButtplugProtocolError(f"{self.brand}: no outputs supported")

    # -- stroker linear position (optional) -----------------------------------

    def position_step_command(self, position: int) -> bytes:
        """One step of the stroker movement loop."""
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")
