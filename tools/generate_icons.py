#!/usr/bin/env python3
"""Render the integration's brand images from images/logo.svg.

Home Assistant (2026.3+) serves them from the integration's brand/ folder:
- icon.png       256x256   (integration list icon)
- icon@2x.png    512x512   (retina icon)
- logo.png       256x256   (integration page / brand card; hassfest: 128-256)
- logo@2x.png    512x512   (retina logo; hassfest: 256-512)

Needs Playwright with a Chromium-based browser (the SVG uses filters that
simple rasterisers get wrong):

    pip install playwright pillow && playwright install chromium
    python3 tools/generate_icons.py
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "images/logo.svg"
DST = ROOT / "custom_components/lovense_wevibe/brand"
SIZES = {"icon.png": 256, "icon@2x.png": 512, "logo.png": 256, "logo@2x.png": 512}


async def main() -> None:
    svg = SOURCE.read_text(encoding="utf-8")
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch()
        for name, size in SIZES.items():
            page = await browser.new_page(viewport={"width": size, "height": size})
            sized = svg.replace('width="512" height="512"', f'width="{size}" height="{size}"')
            await page.set_content(f'<body style="margin:0;background:transparent">{sized}</body>')
            png = await page.screenshot(
                omit_background=True, clip={"x": 0, "y": 0, "width": size, "height": size}
            )
            Image.open(BytesIO(png)).convert("RGBA").save(DST / name, optimize=True)
            print(f"wrote {DST / name}")
        await browser.close()


if __name__ == "__main__":
    asyncio.run(main())
