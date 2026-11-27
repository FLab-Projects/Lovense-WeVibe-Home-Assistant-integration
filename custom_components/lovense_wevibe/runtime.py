"""Runtime data attached to config entries."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry

from .pattern_player import PatternPlayer
from .toy import Toy


@dataclass(slots=True)
class ToyRuntime:
    """Everything a toy entry's platforms need."""

    toy: Toy
    player: PatternPlayer


type ToyConfigEntry = ConfigEntry[ToyRuntime]
