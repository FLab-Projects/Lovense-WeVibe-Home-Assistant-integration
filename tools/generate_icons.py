#!/usr/bin/env python3
"""Generate integration branding images (icon/logo with @2x variants).

Home Assistant picks these up automatically:
- HA < 2026.3: from the integration folder root;
- HA >= 2026.3: from the integration's brand/ subfolder (written too).
- icon.png       256x256   (integration list icon)
- icon@2x.png    512x512   (retina icon)
- logo.png       512x512   (integration page / brand card)
- logo@2x.png    1024x1024 (retina logo)

Run: .venv-ha/bin/python tools/generate_icons.py
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
DST = ROOT / "custom_components/lovense_wevibe"

BACKGROUND = (26, 16, 56)  # deep indigo
ACCENT = (255, 92, 148)  # warm pink
ACCENT_SOFT = (120, 96, 220)  # violet

SIZES = {
    "icon.png": 256,
    "icon@2x.png": 512,
    "logo.png": 512,
    "logo@2x.png": 1024,
}


def _draw(size: int) -> Image.Image:
    image = Image.new("RGB", (size, size), BACKGROUND)
    draw = ImageDraw.Draw(image)
    margin = size * 0.16
    width = size - 2 * margin
    center_y = size / 2

    # three "vibration" waves, amplitudes shrinking with the row
    for row, amplitude in enumerate((0.30, 0.22, 0.14)):
        y = center_y + (row - 1) * size * 0.16
        color = ACCENT if row == 1 else ACCENT_SOFT
        draw.line(
            _sine_points(margin, y, width, amplitude * size / 2, 2.5, 64),
            fill=color,
            width=max(2, size // 64),
        )
    return image


def _sine_points(x0, y0, width, amplitude, cycles, steps):
    import math

    points = []
    for step in range(steps + 1):
        x = x0 + width * step / steps
        y = y0 + amplitude * math.sin(2 * math.pi * cycles * step / steps)
        points.append((x, y))
    return points


def main() -> None:
    for filename, size in SIZES.items():
        image = _draw(size)
        image.save(DST / filename)
        brand_dir = DST / "brand"
        brand_dir.mkdir(exist_ok=True)
        image.save(brand_dir / filename)
        print(f"wrote {DST / filename} and {brand_dir / filename} ({size}x{size})")


if __name__ == "__main__":
    main()
