"""Change how many of an item a character has, on a row the game already wrote.

Tested on a PS5 (8 Dec 2026): Jason's Zombix row (inventory 1, main list, slotid_pocket) set to 2 loaded as 2; set to
9 it loaded as 5, the game's limit (limits.py). Only the row's Quantities value changes, so the rest of the save is
untouched byte for byte when the number keeps its length.

Not done here: adding a row for an item a character doesn't have (a new row needs a Guid, a parent, an Items entry
and five more columns; Save Garage's consumables.py and ammo.py do that), and removing a row (the game never writes a
row holding 0).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import catalog, limits, rawjson
from .inventory import COLLECTIONS, INVENTORY_BLOCK, Row, rows
from .jsav import Jsav
from .joaat import joaat, key_of
from .tables import field, raw_column

M32 = 0xFFFFFFFF
POCKET, AMMO = joaat("slotid_pocket"), joaat("slotid_ammo")


class ItemEditError(Exception):
    pass


@dataclass
class Change:
    row: Row
    old: int
    new: int
    limit: limits.Limit | None


def find_item(text: str) -> set[int]:
    """Item hashes for what a person typed: 0x1234abcd, an item database name (ammo_pistol), or an in-game name
    (Zombix), matched without case. Several hashes can share one in-game name."""
    t = text.strip()
    if t.lower().startswith("0x"):
        return {int(t, 16) & M32}
    hits = {joaat(t)} if t.islower() and "_" in t else set()
    cat = catalog.get()
    for h, name in cat.items.items():
        if name.lower() == t.lower():
            hits.add(h)
    for h, lim in limits.BY_ITEM.items():
        if t and t.lower() in (lim.label.lower(), lim.name):
            hits.add(h)
    return hits


def candidates(save: Jsav, who: str, items: set[int]) -> list[Row]:
    return [r for r in rows(save) if r.owner.lower() == who.lower() and r.item in items]


def pick_row(found: list[Row], row: int | None = None) -> Row:
    if not found:
        raise ItemEditError("that character has no row of that item (adding new rows isn't supported)")
    if row is not None:
        for r in found:
            if r.row == row:
                return r
        raise ItemEditError("no such row; choose one of: %s" % ", ".join(str(r.row) for r in found))
    carried = [r for r in found if r.collection == "items" and r.slot in (POCKET, AMMO)]
    if len(carried) == 1:
        return carried[0]
    if len(found) == 1:
        return found[0]
    raise ItemEditError("several rows hold that item; add --row with one of: %s"
                        % ", ".join("%d (%s, %d)" % (r.row, r.collection, r.quantity) for r in found))


def set_quantity(save: Jsav, r: Row, qty: int, force: bool = False) -> Change:
    if qty < 1:
        raise ItemEditError("the game never keeps a row at 0; use at least 1")
    lim = limits.for_item(r.item)
    if lim and qty > lim.most and not force:
        raise ItemEditError("%s: the game carries at most %d and cuts anything higher back when it loads "
                            "(%s). Add --force to write it anyway." % (lim.label, lim.most, lim.source))
    blk = save.block(INVENTORY_BLOCK)
    inv = (field(blk.payload, "Inventories") or [])[r.inventory]
    coll = inv.get(key_of([h for h, n in COLLECTIONS.items() if n == r.collection][0]))
    col = raw_column(coll, "Quantities")
    if col is None or r.row >= len(col):
        raise ItemEditError("the row's Quantities column is missing")
    cur = col[r.row]
    old = int(cur.value()) if isinstance(cur, rawjson.RawNumber) else int(cur)
    col[r.row] = rawjson.number(qty)
    blk.touch()
    return Change(r, old, qty, lim)


def carried(save: Jsav, who: str | None = None, kinds: str = "all") -> list[Row]:
    """The consumables (slotid_pocket) and ammo (slotid_ammo) Lucia and Jason carry, or just `who`, that have a known
    limit. kinds: "all", "consumables" or "ammo"."""
    want = {"all": (POCKET, AMMO), "consumables": (POCKET,), "ammo": (AMMO,)}[kinds]
    return [r for r in rows(save) if r.owner in ("Lucia", "Jason") and (not who or r.owner.lower() == who.lower())
            and r.collection == "items" and r.slot in want and limits.for_item(r.item)]


def fill(save: Jsav, who: str | None = None, kinds: str = "all") -> list[Change]:
    """Top every carried item up to its limit. Only existing rows change; none is added."""
    return [set_quantity(save, r, limits.for_item(r.item).most) for r in carried(save, who, kinds)
            if int(r.quantity) < limits.for_item(r.item).most]
