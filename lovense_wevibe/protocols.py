"""Common protocol interface implemented by every brand module.

Mirrors the split between Buttplug's ProtocolHandler (device logic) and the
Hardware layer: brand modules know nothing about GATT, the device layer knows
nothing about vendor command syntax.
"""

from __future__ import annotations

from typing import Any


class ButtplugProtocolError(Exception):
    """Raised when a command cannot be encoded by the selected protocol."""


class ButtplugProtocol:
    """Base class for vendor protocol implementations.

    Commands are raw bytes to be written to the TX characteristic. Subclasses
    report their capabilities via the ``*_command`` hooks: the device layer and
    entity platforms only expose features the protocol actually supports.
    """

    brand: str = ""
    #: writes need a GATT acknowledgement instead of a notification reply
    write_ack_mode = False
    #: protocol runs a DeviceType-style identification exchange after connect
    identifies_device = False

    def __init__(self, device_def: dict[str, Any], model_key: str | None = None) -> None:
        self.definition = device_def
        self.model_key = model_key
        self.model_name: str | None = device_def.get("name")
        self.variant: str = "unsupported"

    # -- connection phase ---------------------------------------------------

    def service_candidates(self) -> dict[str, dict[str, str]]:
        """GATT services this brand may use: {service_uuid: {tx, rx}}."""
        return {}

    def dynamic_tx_rx(self, service_uuid: str) -> dict[str, str] | None:
        """Resolve {tx, rx} for a service UUID not present in the static table.

        Some brands use variable service UUIDs (e.g. Lovense 3rd generation);
        return None when the UUID does not belong to this brand's pattern.
        """
        return None

    def initialize_commands(self) -> list[bytes]:
        """Commands sent once right after connecting (no reply expected)."""
        return []

    def identify_commands(self) -> list[bytes]:
        """Commands of the identification exchange (reply via notification)."""
        return []

    def apply_identify_reply(
        self, reply: str
    ) -> tuple[str | None, int | None, str | None]:
        """Parse an identification reply into (model_key, version, mac)."""
        return None, None, None

    def identify_fallback(self, adv_name: str | None) -> str | None:
        """Model key derived from the advertised name when no reply arrives."""
        return None

    # -- capabilities --------------------------------------------------------

    def keepalive_command(self) -> bytes | None:
        """Idle ping command, or None when the brand needs no keepalive."""
        return None

    def battery_command(self) -> bytes | None:
        """Battery query command, or None when unsupported."""
        return None

    def power_off_command(self) -> bytes | None:
        """Power-off command, or None when unsupported."""
        return None

    def preset_command(self, index: int) -> bytes | None:
        """Device-pattern command, or None when unsupported."""
        return None

    def supports_linear_movement(self) -> bool:
        """True when the stroker FSetSite-style movement loop applies."""
        return False

    # -- outputs --------------------------------------------------------------

    def set_output(
        self, output_type: str, feature_index: int, value: float
    ) -> list[bytes]:
        """Encode an output value change; returns raw commands to write."""
        raise ButtplugProtocolError(f"{self.brand}: no outputs supported")

    def stop_all(self) -> list[bytes]:
        """Encode commands that stop every output (sent before disconnecting)."""
        raise ButtplugProtocolError(f"{self.brand}: no outputs supported")

    # -- stroker linear position (optional) ------------------------------------

    @property
    def position_goal(self) -> int:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")

    @property
    def position_current(self) -> int:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")

    @property
    def position_duration_ms(self) -> int:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")

    def set_position(self, position: int, duration_ms: int) -> list[bytes]:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")

    def set_position_current(self, position: int) -> None:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")

    def position_step_command(self, position: int) -> bytes:
        raise ButtplugProtocolError(f"{self.brand}: no linear movement")
