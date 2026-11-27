#!/usr/bin/env python3
"""Validate custom_components/lovense_wevibe/manifest.json against Home Assistant's
official manifest JSON schema (vendored from home-assistant/core:
script/json_schemas/manifest_schema.json).

Two relaxations are applied because the schema targets core integrations while
we are a custom component:
- "version": documented key for custom integrations;
- "documentation": free-form URL (core requires home-assistant.io pattern).

Usage: python3 tools/validate_manifest.py
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "custom_components/lovense_wevibe/manifest.json"
SCHEMA = Path(__file__).resolve().parent / "manifest_schema.json"


def relax(node):
    """Allow the custom-integration-only keys throughout the schema."""
    if isinstance(node, dict):
        properties = node.get("properties")
        if isinstance(properties, dict):
            properties = dict(properties)
            properties.setdefault("version", {"type": "string"})
            # required by the HACS/Marketplace validator, absent in the core
            # schema (issue_tracker)
            properties.setdefault("issue_tracker", {"type": "string"})
            if "documentation" in properties:
                documentation = dict(properties["documentation"])
                documentation.pop("pattern", None)
                properties["documentation"] = documentation
            node["properties"] = properties
        for value in node.values():
            relax(value)
    elif isinstance(node, list):
        for item in node:
            relax(item)


def main() -> int:
    schema = json.loads(SCHEMA.read_text())
    manifest = json.loads(MANIFEST.read_text())
    relax(schema)
    errors = sorted(
        jsonschema.Draft7Validator(schema).iter_errors(manifest),
        key=lambda error: list(error.path),
    )
    if errors:
        for error in errors:
            print(f"INVALID: {error.message} | path: {list(error.path)}")
        return 1
    # regression guard: the manifest domain MUST match the folder name
    folder = MANIFEST.parent.name
    if manifest.get("domain") != folder:
        print(
            f"INVALID: manifest domain {manifest.get('domain')!r} does not "
            f"match the folder name {folder!r}"
        )
        return 1
    print(f"{MANIFEST.relative_to(ROOT)} is valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
