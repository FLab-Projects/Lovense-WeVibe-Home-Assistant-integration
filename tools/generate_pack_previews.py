"""Write custom_components/lovense_wevibe/pattern_pack_previews.json.

The pack is composed on first play (pattern_pack.py), but the library shows
a thumbnail of every pattern before that: this file holds them. Run it after
changing pattern_pack.py (tests/test_pattern_pack.py checks it is current):

    python tools/generate_pack_previews.py
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from custom_components.lovense_wevibe import pattern_pack  # noqa: E402

OUT = ROOT / "custom_components/lovense_wevibe/pattern_pack_previews.json"


def main() -> None:
    previews = {
        str(recipe["number"]): pattern_pack.compose(recipe, "").preview()
        for recipe in pattern_pack.recipes()
    }
    OUT.write_text(json.dumps(previews, separators=(",", ":"), sort_keys=True) + "\n")
    print(f"{len(previews)} previews -> {OUT.relative_to(ROOT)} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
