"""Unit tests for the community pattern importers."""

from __future__ import annotations

import pytest

from custom_components.lovense_wevibe.importers import (
    PatternImportError,
    parse_pattern_text,
    parse_sequence_plain,
)


def test_plain_sequence() -> None:
    assert parse_pattern_text("5,0,10") == [5, 0, 10]
    assert parse_pattern_text(" 3 , 7 ") == [3, 7]
    assert parse_sequence_plain("0,20") == [0, 20]


def test_csv_lines() -> None:
    assert parse_pattern_text("0,10\n1,20\n2,0") == [10, 20, 0]
    # 0-100 world values get scaled down to 0-20
    assert parse_pattern_text("0,50\n1,100") == [10, 20]


def test_funscript_json() -> None:
    payload = '{"actions": [{"at": 0, "pos": 0}, {"at": 500, "pos": 50}, {"at": 1000, "pos": 100}]}'
    assert parse_pattern_text(payload, step=0.5) == [0, 10, 20]


def test_funscript_resamples_to_step() -> None:
    payload = '{"actions": [{"at": 0, "pos": 0}, {"at": 1000, "pos": 100}]}'
    assert parse_pattern_text(payload, step=1.0) == [0, 20]


def test_errors() -> None:
    for bad in ("", "abc", "{}", '{"actions": []}', "1,,2", "x,y"):
        with pytest.raises(PatternImportError):
            parse_pattern_text(bad)


def test_levels_clamped() -> None:
    # CSV rows with out-of-range values get clamped/scaled
    assert parse_pattern_text("0,99\n1,-5") == [20, 0]
    assert parse_pattern_text("20,0") == [20, 0]
