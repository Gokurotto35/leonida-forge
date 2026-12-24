"""Names for item, slot and stat hashes: our own (data/items.txt) and the game tables' (gamedata.py).

Every internal name is checked against its hash before it is used. What has no name shows as its hash.
"""

from __future__ import annotations

import os

from . import gamedata
from .joaat import joaat

M32 = 0xFFFFFFFF
# Stat "owners" seen with GAME_LABELS' "(Jason)"/"(Lucia)" variants of the same stat.
OWNER_SCOPES = {0x5B5EEFFE: "Total", 0x25350E5C: "Jason", 0xB3634B85: "Lucia"}
INVENTORY_OWNERS = {0xC0000002: "Lucia", 0xC0000003: "Jason"}


class Catalog:
    def __init__(self):
        self.items: dict[int, str] = {}       # item/slot hash -> readable name
        self.internal: dict[int, str] = {}    # item/slot hash -> the item database's own name (weaponmod_..., slotid_...)
        self.stat_base: dict[int, str] = {}
        self.stat_qual: dict[int, str] = {}
        self.stat_owner: dict[int, str] = dict(OWNER_SCOPES)
        self.game_labels: dict[tuple, str] = {}

    def item(self, h: int) -> str:
        return self.items.get(h & M32, "0x%08x" % (h & M32))

    def stat_label(self, base: int, qual: int, owner: int) -> str:
        key = (base & M32, qual & M32, owner & M32)
        if key in self.game_labels:
            return self.game_labels[key]
        parts = [self.stat_base.get(key[0], "0x%08x" % key[0]),
                 self.stat_qual.get(key[1], "0x%08x" % key[1]),
                 self.stat_owner.get(key[2], "0x%08x" % key[2])]
        return " / ".join(parts)


_CAT: Catalog | None = None


def get() -> Catalog:
    global _CAT
    if _CAT is not None:
        return _CAT
    cat = _CAT = Catalog()

    def internal(word: str) -> None:
        cat.items.setdefault(joaat(word), word)
        cat.internal.setdefault(joaat(word), word)

    own = os.path.join(os.path.dirname(__file__), "data", "items.txt")      # our own cracked item names
    if os.path.exists(own):
        with open(own, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    internal(line.strip())
    for word in gamedata.tables("itemnames").get("NAMES", ()):
        internal(word)
    for row in gamedata.tables("itemcatalog").get("ITEMS", ()):
        if row.get("n") and "%08x" % joaat(row["n"]) == row["id"]:          # only names that hash to their id
            internal(row["n"])
    for h, v in gamedata.tables("gamenames").get("ITEMS", {}).items():      # the game's own text for the item
        if v and isinstance(v[0], str):
            cat.items[int(h, 16)] = v[0] + (" (%s)" % v[1] if len(v) > 1 and isinstance(v[1], str) else "")
    cat.items.update(gamedata.tables("itemnames").get("LABELS", {}))        # a real in-game name beats the internal one
    names = gamedata.part_names()                                           # mod-shop items: named through their part
    for word, item in gamedata.part_items().items():
        if item not in cat.items and word in names:
            cat.items[item] = names[word]
    for h, v in cat.items.items():                                          # the game's text table keeps CSV quoting:
        if len(v) > 2 and v[0] == v[-1] == '"':                             # "16.5"" Standard" is 16.5" Standard
            cat.items[h] = v[1:-1].replace('""', '"')
    st = gamedata.tables("statnames")
    for table, field in ((cat.stat_base, "BASE_NAMES"), (cat.stat_qual, "QUALIFIER_NAMES"), (cat.stat_owner, "OWNER_NAMES")):
        for name in st.get(field, ()):
            table.setdefault(joaat(name), name)
    gl = gamedata.tables("gamelabels")
    for *key, label in gl.get("GAME_LABELS", ()):
        cat.game_labels[tuple(key)] = label
    for h, label in gl.get("QUALIFIER_LABELS", {}).items():
        cat.stat_qual.setdefault(h, label)
    for h, label in gl.get("OWNER_LABELS", {}).items():
        cat.stat_owner.setdefault(h, label)
    return cat
