#!/usr/bin/env python3
"""Standalone community-pattern importer (runs OUTSIDE Home Assistant).

Downloads a Funscript JSON / CSV pattern by URL (or reads a local file),
converts it to the integration's step-sequence format and pushes it into HA
over the WebSocket API: it sets the device's «Pattern sequence» text entity
and presses its «Save preset» button.

Usage:
    python3 tools/import_community_pattern.py \\
        --ha-url http://homeassistant.local:8123 \\
        --token <LONG_LIVED_ACCESS_TOKEN> \\
        --sequence-entity text.lovense_nora_pattern_sequence \\
        --save-button button.lovense_nora_save_preset \\
        --url https://example.com/pattern.funscript

Requires only `aiohttp` (pip install aiohttp).

Pattern links: any URL serving funscript JSON ({"actions": [...]}) or CSV
text (time,level per line). Community hubs: eroscripts.com, faptap.net,
funscript archives on GitHub — the URL must point directly at the file.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

import aiohttp

# reuse the integration's converters without importing the HA package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "custom_components"))
from lovense_wevibe.importers import PatternImportError, parse_pattern_text


async def load_payload(source: str, session: aiohttp.ClientSession) -> str:
    if source.startswith(("http://", "https://")):
        async with session.get(source, timeout=30) as response:
            response.raise_for_status()
            return await response.text()
    return Path(source).read_text()


async def push_to_ha(
    ws_url: str, token: str, sequence_entity: str, save_button: str, sequence: str
) -> None:
    async with aiohttp.ClientSession() as session, session.ws_connect(ws_url) as ws:
        await ws.send_json({"type": "auth", "access_token": token})
        auth = await ws.receive_json()
        if auth.get("type") != "auth_ok":
            raise RuntimeError(f"HA auth failed: {auth}")

        await ws.send_json(
            {
                "id": 1,
                "type": "call_service",
                "domain": "text",
                "service": "set_value",
                "service_data": {"entity_id": sequence_entity, "value": sequence},
            }
        )
        result = await ws.receive_json()
        if result.get("type") != "result" or not result.get("success"):
            raise RuntimeError(f"text.set_value failed: {result}")

        await ws.send_json(
            {
                "id": 2,
                "type": "call_service",
                "domain": "button",
                "service": "press",
                "service_data": {"entity_id": save_button},
            }
        )
        result = await ws.receive_json()
        if result.get("type") != "result" or not result.get("success"):
            raise RuntimeError(f"button.press failed: {result}")

        print(f"OK: preset saved from sequence ({len(sequence.split(','))} steps)")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ha-url", required=True, help="e.g. http://homeassistant.local:8123")
    parser.add_argument("--token", required=True, help="long-lived access token")
    parser.add_argument("--sequence-entity", required=True)
    parser.add_argument("--save-button", required=True)
    parser.add_argument("--url", dest="source", help="pattern URL or local file")
    parser.add_argument("--step", type=float, default=0.5)
    args = parser.parse_args()

    if not args.source:
        parser.error("--url is required")
    ws_url = args.ha_url.replace("http://", "ws://").replace("https://", "wss://")
    ws_url = ws_url.rstrip("/") + "/api/websocket"

    async with aiohttp.ClientSession() as session:
        payload = await load_payload(args.source, session)
    try:
        levels = parse_pattern_text(payload, args.step)
    except PatternImportError as err:
        print(f"pattern parse failed: {err}")
        return 1
    sequence = ",".join(str(level) for level in levels)
    await push_to_ha(ws_url, args.token, args.sequence_entity, args.save_button, sequence)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
