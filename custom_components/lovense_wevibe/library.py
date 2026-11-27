"""The pattern library shared by every toy.

Three categories:
- ``user``: patterns saved or imported by the user (``.storage``);
- ``generated``: built-in generators (wave, pulse, ramp, random);
- ``pack``: the 100 original patterns shipped in pattern_pack.json.

Built-in names are translated into the Home Assistant server language.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re
from typing import Any
import uuid

from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util.hass_dict import HassKey

from . import pattern_codec
from .const import DOMAIN
from .pattern_model import Keyframe, Pattern, PatternError

_LOGGER = logging.getLogger(__name__)

STORAGE_KEY = f"{DOMAIN}.patterns"
STORAGE_VERSION = 1
SAVE_DELAY = 2
#: presets written by 0.8.0 development builds
LEGACY_PRESETS_KEY = f"{DOMAIN}.presets"

CATEGORY_USER = "user"
CATEGORY_GENERATED = "generated"
CATEGORY_PACK = "pack"
CATEGORIES = (CATEGORY_USER, CATEGORY_GENERATED, CATEGORY_PACK)

PACK_FILE = Path(__file__).parent / "pattern_pack.json"
PACK_STEP_MS = 1000
MAX_USER_PATTERNS = 500

_DATA_KEY: HassKey[PatternLibrary] = HassKey(f"{DOMAIN}_library")


@dataclass(slots=True)
class LibraryItem:
    """One library entry."""

    id: str
    name: str
    category: str
    pattern: Pattern
    #: display position of built-ins
    order: int = 0

    @property
    def editable(self) -> bool:
        return self.category == CATEGORY_USER

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "editable": self.editable,
            "duration_ms": self.pattern.duration_ms,
            "keyframes": self.pattern.keyframe_count,
            "tracks": sorted(self.pattern.tracks),
            "loop": self.pattern.loop,
        }


class LibraryFullError(Exception):
    """Too many user patterns."""


def _load_pack() -> list[dict[str, Any]]:
    return json.loads(PACK_FILE.read_text(encoding="utf-8"))["patterns"]


class PatternLibrary:
    """All patterns, keyed by id."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._items: dict[str, LibraryItem] = {}
        self._labels: dict[str, str] = {}
        self._listeners: list[Callable[[], None]] = []

    # -- loading -------------------------------------------------------------------

    async def async_load(self) -> None:
        await self._async_load_labels()
        for order, kind in enumerate(pattern_codec.GENERATORS):
            pattern = pattern_codec.generate(kind)
            pattern.name = self.label("pattern_generator", kind, kind.title())
            self._add(
                LibraryItem(f"generated:{kind}", pattern.name, CATEGORY_GENERATED, pattern, order)
            )

        for index, entry in enumerate(await self.hass.async_add_executor_job(_load_pack)):
            category, _, number = entry["name"].rpartition(" ")
            label = self.label("pack_category", category.lower(), category)
            name = f"{label} {number}"
            frames = [
                Keyframe(step * PACK_STEP_MS, level / 20)
                for step, level in enumerate([*entry["levels"], entry["levels"][0]])
            ]
            pattern = Pattern(name=name, tracks={"vibrate": frames}, tags=[category.lower()])
            self._add(LibraryItem(f"pack:{index + 1:03d}", name, CATEGORY_PACK, pattern, index))

        data = await self._store.async_load() or {}
        for item_id, raw in (data.get("patterns") or {}).items():
            try:
                pattern = Pattern.from_dict(raw)
            except PatternError as err:
                _LOGGER.warning("skipping broken saved pattern %s: %s", item_id, err)
                continue
            self._add(LibraryItem(item_id, pattern.name, CATEGORY_USER, pattern))
        await self._async_migrate_presets()

    async def _async_load_labels(self) -> None:
        # English first, then the server language on top of it
        prefix = f"component.{DOMAIN}.selector."
        for language in dict.fromkeys(("en", self.hass.config.language)):
            translations = await async_get_translations(self.hass, language, "selector", {DOMAIN})
            for key, value in translations.items():
                if key.startswith(prefix):
                    self._labels[key.removeprefix(prefix)] = value

    def label(self, selector: str, option: str, default: str) -> str:
        """Translated option label (server language)."""
        return self._labels.get(f"{selector}.options.{option}", default)

    async def _async_migrate_presets(self) -> None:
        legacy: Store[dict[str, Any]] = Store(self.hass, 1, LEGACY_PRESETS_KEY)
        data = await legacy.async_load()
        if not data:
            return
        count = 0
        for presets in (data.get("presets") or {}).values():
            for preset in presets:
                try:
                    pattern = pattern_codec.from_sequence(
                        [int(x) for x in preset["levels"]], 1000, name=str(preset["name"])
                    )
                except KeyError, TypeError, ValueError, PatternError:
                    continue
                self._save(pattern)
                count += 1
        await legacy.async_remove()
        if count:
            self._changed()
        _LOGGER.info("moved %d saved preset(s) into the pattern library", count)

    # -- queries ---------------------------------------------------------------------

    def items(self, category: str | None = None) -> list[LibraryItem]:
        """Items in display order: user, generated, pack."""
        order = {name: index for index, name in enumerate(CATEGORIES)}
        items = [i for i in self._items.values() if category is None or i.category == category]
        return sorted(items, key=lambda item: (order[item.category], _sort_key(item)))

    def get(self, item_id: str) -> LibraryItem | None:
        return self._items.get(item_id)

    def find(self, reference: str) -> LibraryItem | None:
        """By id, or by name (case-insensitive)."""
        if (item := self._items.get(reference)) is not None:
            return item
        wanted = reference.strip().lower()
        return next((i for i in self._items.values() if i.name.lower() == wanted), None)

    def names(self) -> list[str]:
        return [item.name for item in self.items()]

    # -- changes -----------------------------------------------------------------------

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(self._data_to_save, SAVE_DELAY)
        for listener in list(self._listeners):
            listener()

    def _data_to_save(self) -> dict[str, Any]:
        return {
            "patterns": {
                item.id: item.pattern.to_dict()
                for item in self._items.values()
                if item.category == CATEGORY_USER
            }
        }

    def _add(self, item: LibraryItem) -> None:
        self._items[item.id] = item

    def _unique_name(self, name: str, keep_id: str | None = None) -> str:
        taken = {i.name.lower() for i in self._items.values() if i.id != keep_id}
        candidate, number = name, 2
        while candidate.lower() in taken:
            candidate = f"{name} ({number})"
            number += 1
        return candidate

    def _save(self, pattern: Pattern, item_id: str | None = None) -> LibraryItem:
        if item_id is None and len(self.items(CATEGORY_USER)) >= MAX_USER_PATTERNS:
            raise LibraryFullError(MAX_USER_PATTERNS)
        item_id = item_id or f"user:{_slug(pattern.name)}-{uuid.uuid4().hex[:6]}"
        pattern.name = self._unique_name(pattern.name, keep_id=item_id)
        item = LibraryItem(item_id, pattern.name, CATEGORY_USER, pattern)
        self._add(item)
        return item

    @callback
    def async_save(self, pattern: Pattern, item_id: str | None = None) -> LibraryItem:
        """Add a user pattern, or replace the user pattern ``item_id``."""
        if item_id is not None:
            existing = self._items.get(item_id)
            if existing is None or not existing.editable:
                raise KeyError(item_id)
        item = self._save(pattern, item_id)
        self._changed()
        return item

    @callback
    def async_delete(self, item_id: str) -> None:
        item = self._items.get(item_id)
        if item is None or not item.editable:
            raise KeyError(item_id)
        del self._items[item_id]
        self._changed()


def _sort_key(item: LibraryItem) -> tuple[int, str]:
    # user patterns alphabetically, built-ins in their fixed order
    return (0, item.name.lower()) if item.category == CATEGORY_USER else (item.order, "")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "pattern"


async def async_setup_library(hass: HomeAssistant) -> PatternLibrary:
    library = PatternLibrary(hass)
    await library.async_load()
    hass.data[_DATA_KEY] = library
    return library


def get_library(hass: HomeAssistant) -> PatternLibrary:
    return hass.data[_DATA_KEY]
