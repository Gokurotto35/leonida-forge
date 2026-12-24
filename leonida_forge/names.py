"""Known field names. The save only stores joaat hashes; this turns them back into words.

Two sources: data/names.txt, the names we cracked ourselves, and the key names Save Garage recovered (gamedata.py). Every
one of them hashes to the key it stands for.
"""

from __future__ import annotations

import os

from . import gamedata
from .joaat import hash_of_key, joaat, key_of

_DATA = os.path.join(os.path.dirname(__file__), "data", "names.txt")


def _read(path: str) -> dict[int, str]:
    names: dict[int, str] = {}
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                word = line.strip()
                if word and not word.startswith("#"):
                    names.setdefault(joaat(word), word)
    return names


NAMES: dict[int, str] = _read(_DATA)
SOURCES: list[str] = ["names.txt (%d)" % len(NAMES)]


def _add_shared() -> None:
    before = len(NAMES)
    for word in gamedata.tables("savekeys").get("NAMES", ()):
        NAMES.setdefault(joaat(word), word)
    SOURCES.append("%s (%d)" % (gamedata.source(), len(NAMES) - before))


_add_shared()


def name_of(h: int) -> str | None:
    return NAMES.get(h)


def readable(key: str) -> str:
    """"$0x74b31be3" -> "vehicles" when the name is known, else the key unchanged."""
    h = hash_of_key(key)
    return NAMES.get(h, key) if h is not None else key


def add(words: list[str]) -> list[str]:
    """Remember new confirmed names in data/names.txt. Returns the ones that were new."""
    new = [w for w in words if joaat(w) not in NAMES]
    if new:
        with open(_DATA, "a", encoding="utf-8") as f:
            for w in new:
                f.write(w + "\n")
                NAMES[joaat(w)] = w
    return new


def match_key(segment: str, keys) -> str | None:
    """The key in `keys` that a path segment names: the key itself, "$0x...", or a name to hash."""
    if segment in keys:
        return segment
    k = key_of(joaat(segment))
    return k if k in keys else None
