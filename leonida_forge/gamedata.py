"""The game's own tables: car models and builds, mod-shop parts, plates, garments, tattoos, guns, and names for them.

They are Save Garage's (by NotHGM, GPL-3.0; credit and licence in NOTICE and third_party/save-garage), shipped with
Leonida Forge as JSON in data/game/ and loaded on first use. data/game/SOURCE.json says which version they are.

To try the tables of another Save Garage version without converting them, set LEONIDA_SAVEGARAGE to its engine folder.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).parent / "data" / "game"
# tables whose keys are hashes: 8 hex digits in the JSON, numbers here
HASH_KEYS = {("garagedata", "DONORS"), ("garagemods", "MODS"), ("itemnames", "LABELS"), ("weaponawards", "AWARDS"),
             ("gamelabels", "QUALIFIER_LABELS"), ("gamelabels", "OWNER_LABELS")}


def engine() -> str | None:
    """The Save Garage engine folder to read instead of the shipped tables, when LEONIDA_SAVEGARAGE names one."""
    path = os.environ.get("LEONIDA_SAVEGARAGE")
    return path if path and os.path.isdir(path) else None


@lru_cache(maxsize=None)
def tables(module: str) -> dict:
    """{table name: data} for one of sgtables.TABLES, e.g. tables("garagedata")["MODELS"]."""
    if engine():
        from . import sgtables
        return sgtables.read(engine(), module)
    path = DATA / (module + ".json")
    if not path.exists():
        return {}
    out = json.loads(path.read_text(encoding="utf-8"))
    for name in out:
        if (module, name) in HASH_KEYS:
            out[name] = {int(k, 16): v for k, v in out[name].items()}
    return out


@lru_cache(maxsize=None)
def source() -> str:
    """Where the tables come from, for people: "Save Garage 1.68.0"."""
    if engine():
        from . import sgtables
        return "Save Garage %s (%s)" % (sgtables.version(engine()), engine())
    try:
        return "Save Garage " + json.loads((DATA / "SOURCE.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "no game data"


def available() -> bool:
    return bool(model_labels())


# ------------------------------------------------------------------------------------------------ cars
@lru_cache(maxsize=None)
def model_labels() -> dict[int, tuple[str, str, str]]:
    """The model hash a vehicle record holds at offset 20 -> (model name, label, class)."""
    return {m[1]: (m[0], m[3], m[4]) for m in tables("garagedata").get("MODELS", ()) if len(m) > 4 and isinstance(m[1], int)}


def _words(x: str, lists: dict) -> tuple[int, ...]:
    if "|" not in x:
        return tuple(int(x[k:k + 8], 16) for k in range(0, len(x), 8))
    own, *refs = x.split("|")
    out = set(_words(own, lists))
    for r in refs:
        out.update(_words(lists.get(r, ""), lists))
    return tuple(sorted(out))


@lru_cache(maxsize=None)
def mod_slots(model: int) -> list[tuple[str, str, tuple[int, ...], tuple[int, ...]]]:
    """[(slot suffix, label, option words, stock words)] of a model's mod shop."""
    a = tables("garagemods")
    lists, labels = a.get("LISTS", {}), dict(a.get("SLOTS", ()))
    return [(suffix, labels.get(suffix, suffix), _words(spec[0], lists), _words(spec[1], lists))
            for suffix, spec in (a.get("MODS", {}).get(model) or {}).items()]


@lru_cache(maxsize=None)
def part_names() -> dict[int, str]:
    """A part word -> its name in the mod shop (the game's text, where Save Garage has it)."""
    a = tables("garagemods")
    lists = a.get("LISTS", {})
    return {w: name for name, x in (a.get("NAMES") or {}).items() for w in _words(x, lists)}


@lru_cache(maxsize=None)
def part_items() -> dict[int, int]:
    """A part word -> the mod-shop item the game writes under the car for it."""
    s = tables("garagemods").get("ITEMS", "")
    return {int(s[k:k + 8], 16): int(s[k + 8:k + 16], 16) for k in range(0, len(s) - 15, 16)}


@lru_cache(maxsize=None)
def plate_words() -> frozenset[int]:
    """The plate_text part words: a record holding one shows that word's plate, whatever its plate bytes say."""
    return frozenset(tables("garageplates").get("PLATE_TEXT_WORDS", ()))


# ------------------------------------------------------------------------------------------------ items and clothes
@lru_cache(maxsize=None)
def garment_labels() -> dict[int, str]:
    return {int(h, 16): name for h, name in (tables("garmentnames").get("LABELS") or {}).items()}


@lru_cache(maxsize=None)
def item_db() -> dict[int, dict]:
    """The item catalogue: item hash -> {id, k kind, l list, s slot, c character, n, t, cat, tg ...}."""
    return {int(e["id"], 16): e for e in tables("itemcatalog").get("ITEMS", ())}


@lru_cache(maxsize=None)
def tattoo_db() -> dict[int, tuple]:
    """Tattoo kit -> (character, name, style index, group, parlour-only flag)."""
    return {int(k, 16): v for k, v in (tables("tattoodata").get("TATTOOS") or {}).items()}
