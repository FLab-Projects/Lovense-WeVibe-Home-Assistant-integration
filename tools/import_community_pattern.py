#!/usr/bin/env python3
"""Standalone pattern importer (runs OUTSIDE Home Assistant).

Two sources:
- the built-in catalog: patterns/community_pack.json (100 original patterns)
  via --list / --catalog <name or 1-100>;
- community funscript/CSV files by URL via --url.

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

# reuse the integration's converters WITHOUT importing the HA package
# (the package __init__ needs homeassistant, this script runs standalone)
import importlib.util
import json
from pathlib import Path
import sys

import aiohttp

_importers_path = (
    Path(__file__).resolve().parent.parent / "custom_components" / "lovense_wevibe" / "importers.py"
)
_importers_spec = importlib.util.spec_from_file_location(
    "lovense_wevibe_importers", _importers_path
)
_importers = importlib.util.module_from_spec(_importers_spec)
_importers_spec.loader.exec_module(_importers)
PatternImportError = _importers.PatternImportError
parse_pattern_text = _importers.parse_pattern_text


async def load_payload(source: str, session: aiohttp.ClientSession) -> str:
    if source.startswith(("http://", "https://")):
        async with session.get(source, timeout=30) as response:
            response.raise_for_status()
            return await response.text()
    return await asyncio.to_thread(Path(source).read_text, encoding="utf-8")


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


def _load_catalog() -> list[dict]:
    pack = Path(__file__).resolve().parent.parent / "patterns" / "community_pack.json"
    if not pack.is_file():
        raise SystemExit(f"catalog not found: {pack} (run tools/generate_pattern_pack.py)")
    return json.loads(pack.read_text())["patterns"]


def _resolve_catalog(selector: str) -> tuple[list[int], str]:
    patterns = _load_catalog()
    try:
        index = int(selector) - 1
        if 0 <= index < len(patterns):
            return patterns[index]["levels"], patterns[index]["name"]
    except ValueError:
        pass
    for item in patterns:
        if item["name"].lower() == selector.lower():
            return item["levels"], item["name"]
    raise SystemExit(f"unknown catalog entry: {selector!r} (use --list to see the catalog)")


def _require_ha_args(args: argparse.Namespace) -> None:
    missing = [
        flag
        for flag in ("ha_url", "token", "sequence_entity", "save_button")
        if not getattr(args, flag)
    ]
    if missing:
        raise SystemExit(
            "required for this operation: "
            + ", ".join(f"--{flag.replace('_', '-')}" for flag in missing)
        )


def ws_url(ha_url: str) -> str:
    url = ha_url.replace("http://", "ws://").replace("https://", "wss://")
    return url.rstrip("/") + "/api/websocket"


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ha-url", help="e.g. http://homeassistant.local:8123")
    parser.add_argument("--token", help="long-lived access token")
    parser.add_argument("--sequence-entity", help="pattern-sequence text entity")
    parser.add_argument("--save-button", help="save-preset button entity")
    parser.add_argument("--url", dest="source", help="pattern URL or local file")
    parser.add_argument("--catalog", help="built-in pattern: name or 1-100")
    parser.add_argument("--list", action="store_true", help="list the built-in catalog")
    parser.add_argument("--step", type=float, default=0.5)
    args = parser.parse_args()

    if args.list:
        for index, item in enumerate(_load_catalog(), 1):
            print(f"{index:3d}. {item['name']} ({len(item['levels'])} steps)")
        return 0

    if args.catalog:
        _require_ha_args(args)
        levels, name = _resolve_catalog(args.catalog)
        sequence = ",".join(str(level) for level in levels)
        print(f"Loading built-in pattern: {name}")
        await push_to_ha(
            ws_url(args.ha_url),
            args.token,
            args.sequence_entity,
            args.save_button,
            sequence,
        )
        return 0

    if not args.source:
        parser.error("--url or --catalog is required")
    _require_ha_args(args)
    async with aiohttp.ClientSession() as session:
        payload = await load_payload(args.source, session)
    try:
        levels = parse_pattern_text(payload, args.step)
    except PatternImportError as err:
        print(f"pattern parse failed: {err}")
        return 1
    sequence = ",".join(str(level) for level in levels)
    await push_to_ha(
        ws_url(args.ha_url), args.token, args.sequence_entity, args.save_button, sequence
    )
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
