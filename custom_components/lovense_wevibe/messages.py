"""Buttplug spec v4 message encode/decode — server subset.

Wire format mirrors the Rust reference (serde JSON): every message is an object
with a single PascalCase MessageType key, frames are JSON arrays of messages.
Sources: docs.buttplug.io-master/docs/spec/ and
buttplug-master/crates/buttplug_core/src/message/v4/.
"""

from __future__ import annotations

import json
from typing import Any

PROTOCOL_MAJOR = 4
PROTOCOL_MINOR = 0

SERVER_NAME = "Home Assistant Buttplug"

# Buttplug error codes (spec, status.md).
ERROR_UNKNOWN = 0
ERROR_INIT = 1
ERROR_MSG = 3
ERROR_DEVICE = 4

#: our definition output types -> Buttplug OutputType names
OUTPUT_TYPE_NAMES = {
    "vibrate": "Vibrate",
    "rotate": "Rotate",
    "oscillate": "Oscillate",
    "constrict": "Constrict",
    "hw_position_with_duration": "HwPositionWithDuration",
}
_NAME_TO_TYPE = {name: key for key, name in OUTPUT_TYPE_NAMES.items()}

#: default duration range for HwPositionWithDuration (reference config: 0-100000 ms)
POSITION_DURATION_RANGE = [0, 100000]


def encode(messages: list[dict[str, Any]]) -> str:
    """Encode a list of messages into a JSON frame."""
    return json.dumps([{name: body} for name, body in messages])


def parse(raw: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse a JSON frame into (MessageType, body) pairs."""
    payload = json.loads(raw)
    if not isinstance(payload, list):
        payload = [payload]
    messages: list[tuple[str, dict[str, Any]]] = []
    for item in payload:
        if isinstance(item, dict) and len(item) == 1:
            (name, body), = item.items()
            messages.append((name, body if isinstance(body, dict) else {}))
    return messages


def ok(message_id: int) -> tuple[str, dict[str, Any]]:
    return ("Ok", {"Id": message_id})


def error(
    message_id: int, code: int, message: str
) -> tuple[str, dict[str, Any]]:
    return (
        "Error",
        {"Id": message_id, "ErrorCode": code, "ErrorMessage": message},
    )


def server_info(message_id: int) -> tuple[str, dict[str, Any]]:
    return (
        "ServerInfo",
        {
            "Id": message_id,
            "ProtocolVersionMajor": PROTOCOL_MAJOR,
            "ProtocolVersionMinor": PROTOCOL_MINOR,
            "MaxPingTime": 0,
            "ServerName": SERVER_NAME,
        },
    )


def scanning_finished() -> tuple[str, dict[str, Any]]:
    return ("ScanningFinished", {"Id": 0})


def device_entry(
    index: int, address: str, model_name: str | None, definition: dict[str, Any]
) -> dict[str, Any]:
    """Build one DeviceMessageInfoV4 entry from a device definition.

    Outputs sharing a feature index are grouped into one DeviceFeature with
    several entries in the Output map (mirrors DeviceFeatureOutput).
    """
    features_by_index: dict[int, dict[str, Any]] = {}
    for output in definition.get("outputs", []):
        output_type = output["type"]
        wire_name = OUTPUT_TYPE_NAMES.get(output_type)
        if wire_name is None:
            continue
        low, high = output.get("range") or (0, 20)
        wire_props: dict[str, Any]
        if wire_name == "HwPositionWithDuration":
            wire_props = {
                "Value": [int(low), int(high)],
                "Duration": POSITION_DURATION_RANGE,
            }
        else:
            wire_props = {"Value": [int(low), int(high)]}
        slot = features_by_index.setdefault(int(output["index"]), {})
        slot[wire_name] = wire_props

    features = [
        {
            "FeatureIndex": feature_index,
            "FeatureDescription": "",
            "Output": outputs,
        }
        for feature_index, outputs in sorted(features_by_index.items())
    ]
    return {
        "DeviceIndex": index,
        "DeviceName": address,
        "DeviceDisplayName": model_name or address,
        "DeviceMessageTimingGap": 0,
        "DeviceFeatures": features,
    }


def device_list(
    message_id: int, entries: list[dict[str, Any]]
) -> tuple[str, dict[str, Any]]:
    return (
        "DeviceList",
        {"Id": message_id, "Devices": {str(entry["DeviceIndex"]): entry for entry in entries}},
    )


def parse_output_command(command: dict[str, Any]) -> tuple[str, float, int | None]:
    """Decode an OutputCmd Command map into (output_type, value, duration_ms).

    Duration is only present for HwPositionWithDuration.
    """
    for wire_name, payload in command.items():
        output_type = _NAME_TO_TYPE.get(wire_name)
        if output_type is None:
            raise ValueError(f"unknown output command {wire_name}")
        if wire_name == "HwPositionWithDuration":
            return (
                output_type,
                float(payload["Value"]),
                int(payload.get("Duration", 0)),
            )
        return output_type, float(payload["Value"]), None
    raise ValueError("empty output command")
