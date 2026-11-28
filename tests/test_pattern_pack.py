"""The built-in pattern pack: recipes composed into multi-channel sessions."""

from __future__ import annotations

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


def test_composing_is_deterministic() -> None:
    first, second = compose(RECIPES[42], "a"), compose(RECIPES[42], "a")
    assert first.to_dict() == second.to_dict()
