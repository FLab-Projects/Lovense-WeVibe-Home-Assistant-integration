"""The built-in pattern pack: recipes composed into multi-channel sessions."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.lovense_wevibe.pattern_model import MAX_KEYFRAMES
from custom_components.lovense_wevibe.pattern_pack import CATEGORIES, TRACKS, compose, recipes

RECIPES = recipes()
#: the first and last variant of each category (composing all 100 takes a while)
SAMPLE = [r for r in RECIPES if r["number"] % 10 in (1, 0)]


def test_recipes() -> None:
    assert len(RECIPES) == 100
    assert {r["category"] for r in RECIPES} == set(CATEGORIES)
    assert len({r["seed"] for r in RECIPES}) == 100
    assert all(8 <= r["minutes"] <= 20 for r in RECIPES)


@pytest.mark.parametrize("recipe", SAMPLE, ids=lambda r: f"{r['category']}-{r['number']}")
def test_every_session_uses_every_output(recipe: dict) -> None:
    pattern = compose(recipe, "x")
    assert set(pattern.tracks) == set(TRACKS)
    assert pattern.duration_ms == int(recipe["minutes"] * 60_000)
    assert pattern.keyframe_count < MAX_KEYFRAMES
    assert pattern.loop
    for track, frames in pattern.tracks.items():
        # seamless loop: every track ends where it starts
        assert frames[-1].value == pytest.approx(frames[0].value, abs=0.02), track
        # and it moves: not a flat line
        assert max(f.value for f in frames) - min(f.value for f in frames) > 0.2, track
    # rotation turns around at least once
    assert (
        min(f.value for f in pattern.tracks["rotate"])
        < 0
        < max(f.value for f in pattern.tracks["rotate"])
    )


def test_head_is_the_start_of_the_session() -> None:
    """The quickly built head plays exactly what the whole session starts with."""
    from custom_components.lovense_wevibe.pattern_pack import HEAD_MS

    for recipe in RECIPES[::17]:
        head, full = compose(recipe, "x", head_ms=HEAD_MS), compose(recipe, "x")
        assert head.duration_ms == full.duration_ms  # same timeline: swapped in place
        for track in full.tracks:
            for time_ms in range(0, HEAD_MS - 2_000, 500):
                # simplify() keeps within its tolerance either way
                assert head.value_at(track, time_ms) == pytest.approx(
                    full.value_at(track, time_ms), abs=0.03
                ), (recipe["number"], track, time_ms)


def test_composing_is_deterministic() -> None:
    first, second = compose(RECIPES[42], "a"), compose(RECIPES[42], "a")
    assert first.to_dict() == second.to_dict()


def test_shipped_previews_are_current() -> None:
    """The shipped thumbnails match pattern_pack.py (else: tools/generate_pack_previews.py)."""
    import json

    from custom_components.lovense_wevibe.library import PACK_PREVIEWS

    shipped = json.loads(PACK_PREVIEWS.read_text())
    assert set(shipped) == {str(r["number"]) for r in RECIPES}
    for recipe in RECIPES[::33]:
        assert compose(recipe, "x").preview() == shipped[str(recipe["number"])], (
            "run tools/generate_pack_previews.py"
        )


def test_preview_shape() -> None:
    from custom_components.lovense_wevibe.pattern_model import PREVIEW_POINTS, from_levels

    preview = from_levels([0, 20, 0], 500).preview()
    (line,) = preview.values()
    assert len(line) == PREVIEW_POINTS
    assert line[0] == "0"
    assert "v" in line  # full strength somewhere


async def test_one_build_at_a_time(hass) -> None:
    """Playing and drawing a pack pattern at once composes it once."""
    from unittest.mock import patch

    from custom_components.lovense_wevibe.library import PatternLibrary

    library = PatternLibrary(hass)
    await library.async_load()
    item = library.get("pack:001")
    calls = []
    real = item.factory

    def counted():
        calls.append(1)
        return real()

    with patch.object(item, "factory", counted):
        first, second = await asyncio.gather(
            library.async_prepare(item), library.async_prepare(item)
        )
    assert first is second
    assert len(calls) == 1
