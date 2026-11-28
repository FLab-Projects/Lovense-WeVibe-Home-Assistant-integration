"""Fitting patterns to toys (channels.py)."""

from __future__ import annotations

import pytest

from custom_components.lovense_wevibe.channels import channel_value, plan_channels
from custom_components.lovense_wevibe.pattern_model import Pattern

NORA = [("vibrate", 0), ("rotate", 0)]
MAX = [("vibrate", 0), ("constrict", 0)]
LUSH = [("vibrate", 0)]
EDGE = [("vibrate", 0), ("vibrate", 1)]


def sources(tracks, outputs):
    plan = plan_channels(tracks, outputs)
    return {f"{c.kind}:{c.index}": (c.track, c.mode) for c in plan.channels}, list(plan.unused)


def test_direct_match() -> None:
    assert sources(["vibrate", "rotate"], NORA) == (
        {"vibrate:0": ("vibrate", "direct"), "rotate:0": ("rotate", "direct")},
        [],
    )


def test_nora_pattern_on_max_and_back() -> None:
    # rotation has no output on a Max: it drives the air pump instead
    assert sources(["vibrate", "rotate"], MAX)[0]["constrict:0"] == ("rotate", "adapted")
    # and a Max pattern's constriction turns the Nora's head
    assert sources(["vibrate", "constrict"], NORA)[0]["rotate:0"] == ("constrict", "adapted")


def test_single_track_drives_every_output() -> None:
    assert sources(["vibrate"], NORA) == (
        {"vibrate:0": ("vibrate", "direct"), "rotate:0": ("vibrate", "derived")},
        [],
    )
    # a rotation-only pattern still plays on a plain vibrator
    assert sources(["rotate"], LUSH) == ({"vibrate:0": ("rotate", "adapted")}, [])


def test_two_motors() -> None:
    # "vibrate" drives every vibrator
    assert sources(["vibrate"], EDGE)[0] == {
        "vibrate:0": ("vibrate", "direct"),
        "vibrate:1": ("vibrate", "direct"),
    }
    # the second motor's track becomes the Nora's rotation
    assert sources(["vibrate", "vibrate:1"], NORA)[0]["rotate:0"] == ("vibrate:1", "adapted")
    # what does not fit anywhere is reported
    assert sources(["vibrate", "rotate", "constrict"], LUSH)[1] == ["constrict", "rotate"]


def test_value_conversions() -> None:
    pattern = Pattern.from_dict(
        {
            "name": "x",
            "tracks": {"rotate": [[0, -0.8], [4000, -0.8]], "vibrate": [[0, 0], [1000, 1]]},
        }
    )
    plan = {c.kind: c for c in plan_channels(pattern.tracks, MAX).channels}
    # signed rotation feeds the pump as a magnitude
    assert channel_value(plan["constrict"], pattern.value_at, 2000) == pytest.approx(0.8)
    # the pump averages a faster track over two seconds
    derived = plan_channels(["vibrate"], MAX).channels[1]
    assert derived.slow
    assert 0 < channel_value(derived, pattern.value_at, 1000) < 0.5
    assert channel_value(derived, pattern.value_at, 5000) == pytest.approx(1.0)


def test_adaptation_off_plays_direct_matches_only() -> None:
    plan = plan_channels(["vibrate", "constrict"], NORA, adapt=False)
    assert [(c.kind, c.track) for c in plan.channels] == [("vibrate", "vibrate")]
    assert plan.unused == ("constrict",)
    assert plan_channels(["rotate"], LUSH, adapt=False).channels == ()
