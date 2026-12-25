"""Add and remove inventory rows the way the game does, and the look kits that go with hair and tattoos.

What the game writes (watched in the owner's before/after saves, 11 Dec 2026, docs/lab/EXPERIMENTS.md):

  * A new row goes right after the last row of its list that has the same parent (ParentGuidIndices), so a
    container's children stay together; the later rows of that list move down one.
  * Its Items entry, (row << 4) | list number, goes right after the last Items entry whose row has that parent; the
    entries of the moved rows grow by 16.
  * A new GUID continues the console's counter: the high 32 bits of the newest GUIDs (the console's prefix), the low
    32 bits counting up. Any free 64-bit value would do for the game; following the pattern keeps saves looking
    game-written.
  * A bought garment: one wardrobe-list row at the garment's own slot (from the item database, Save Garage's
    itemcatalog 's'), Quantities 1, EquippedFlags false, WearStatusHashes 0. Nothing else changes.
  * A tattoo: one main-list row under the wardrobe container at slotid_tattoo, EquippedFlags true (and the tattoo that
    had it loses it: the game flags the last one bought), plus the kit {KitName, StateName BASE} at the end of the
    character's base look (PlayerAppearance 3db5f65a).
  * Hair: the old hair row (slot 0x68146fbf) leaves, a row for the new style is added at the end of the group
    (EquippedFlags true), and in the base look the old kit leaves and the new one goes at the end.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass

from . import rawjson
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .rawjson import Obj, RawNumber
from .tables import column, field, raw_column

M32 = 0xFFFFFFFF
M64 = 0xFFFFFFFFFFFFFFFF
LIST_KEYS = {1: "$0xfc8f2620", 2: "$0x6ebbccb1", 3: "$0xc500ddf4", 4: "$0x9098d12e", 5: "$0x1085013f"}
ROW_COLUMNS = ("Guids", "ParentGuidIndices", "ItemIds", "SlotIds", "Quantities")

APPEARANCE_BLOCK = 0x9653B39D
CHARACTERS = {"jason": "0x072b3ff4", "lucia": "0xd058819f"}   # PlayerAppearance $key per character
BASE_LOOK = "0x3db5f65a"
KITS, KIT_NAME, STATE_NAME, STATE_BASE = "$0xfb5bb20d", "$0x65121749", "$0x3eaddcd7", "0x44e21c90"
SLOT_TATTOO, SLOT_HAIR, SLOT_HAIR_COLOR = 0x1E13E02C, 0x68146FBF, 0xC428C925


class RowError(Exception):
    pass


def _inv(save: Jsav, inv_i: int) -> Obj:
    return (field(save.block(INVENTORY_BLOCK).payload, "Inventories") or [])[inv_i]


def _list(save: Jsav, inv_i: int, L: int) -> Obj:
    c = _inv(save, inv_i).get(LIST_KEYS[L])
    if c is None:
        raise RowError("inventory %d has no list %d" % (inv_i, L))
    return c


def _row_count(lst: Obj) -> int:
    return len(column(lst, "Guids"))


def all_guids(save: Jsav) -> set[int]:
    out = set()
    for inv in field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []:
        for k in LIST_KEYS.values():
            c = inv.get(k)
            if c is not None:
                out.update(g & M64 for g in column(c, "Guids"))
        out.update(g & M64 for g in column(inv, "ParentGuids"))
    return out


class GuidCounter:
    """New GUIDs in the console's pattern: the newest prefix, the low half counting up from its highest value."""

    def __init__(self, save: Jsav, step: int = 0x10):
        self.used = all_guids(save)
        # the console's newest prefix: the high half of the GUID added last is not knowable, so take the prefix whose
        # rows have the highest low halves among the prefixes the newest rows use
        by_prefix: dict[int, int] = {}
        for g in self.used:
            p = g >> 32
            by_prefix[p] = max(by_prefix.get(p, 0), g & M32)
        self.prefix = max(by_prefix, key=lambda p: (by_prefix[p] > 0x80000000, p)) if by_prefix else 0x1E0F0A6E
        self.low = by_prefix.get(self.prefix, 0)
        self.step = step

    def next(self) -> int:
        while True:
            self.low = (self.low + self.step) & M32
            g = (self.prefix << 32) | self.low
            if g not in self.used and g < (1 << 63):
                self.used.add(g)
                return g


def _num(v: int) -> RawNumber:
    return rawjson.number(int(v))


def _items_parent_map(save: Jsav, inv_i: int) -> dict[int, int]:
    """Items entry -> its row's ParentGuidIndices."""
    inv = _inv(save, inv_i)
    out = {}
    for L, k in LIST_KEYS.items():
        c = inv.get(k)
        if c is None:
            continue
        for r, p in enumerate(column(c, "ParentGuidIndices")):
            out[(r << 4) | L] = p
    return out


@dataclass(frozen=True)
class NewRow:
    item: int
    slot: int
    guid: int
    quantity: int = 1
    equipped: bool = False
    extra: dict | None = None       # values for the list's other columns by their raw key (the vehicles list's 13 more
                                    # columns, cars.py): a bool for a bool column, an int for the rest


def insert_row(save: Jsav, inv_i: int, L: int, item: int, slot: int, parent_index: int, guid: int,
               quantity: int = 1, equipped: bool = False, extra: dict | None = None) -> int:
    """Add one row the game's way; returns its row index."""
    return insert_rows(save, inv_i, L, parent_index, [NewRow(item, slot, guid, quantity, equipped, extra)])


def insert_rows(save: Jsav, inv_i: int, L: int, parent_index: int, new: list[NewRow]) -> int:
    """Add rows under one parent the game's way: after its other rows, in order. Returns the first one's row index."""
    inv = _inv(save, inv_i)
    lst = _list(save, inv_i, L)
    n = _row_count(lst)
    parents = column(lst, "ParentGuidIndices")
    pg = column(inv, "ParentGuids")
    if not 0 <= parent_index < len(pg):
        raise RowError("parent index %d out of range" % parent_index)
    same = [r for r, p in enumerate(parents) if p == parent_index]
    pos = (same[-1] + 1) if same else n
    known = {field_key(name): name for name in ROW_COLUMNS + ("WearStatusHashes", "EquippedFlags")}
    fill = []
    for key, val in lst:            # every per-row column must be one we know how to fill
        name = known.get(key)
        data = val.get("$data") if isinstance(val, Obj) else val
        if not isinstance(data, list) or len(data) != n:
            raise RowError("list %d has a column %s of an unexpected shape" % (L, key))
        if name is None and not all(r.extra and key in r.extra for r in new):
            raise RowError("list %d column %s: not a column this code can fill" % (L, key))
        fill.append((key, name, data))
    for r in new:
        lost = set(r.extra or ()) - {key for key, name, _ in fill if name is None}
        if lost:
            raise RowError("list %d has no column %s" % (L, ", ".join(sorted(lost))))

    def value(r: NewRow, key: str, name: str | None):
        if name is None:
            x = r.extra[key]
            return x if isinstance(x, bool) else _num(x)
        if name == "EquippedFlags":
            return bool(r.equipped)
        return _num({"Guids": r.guid, "ParentGuidIndices": parent_index, "ItemIds": r.item & M32, "SlotIds": r.slot & M32,
                     "Quantities": r.quantity, "WearStatusHashes": 0}[name])
    for key, name, data in fill:
        data[pos:pos] = [value(r, key, name) for r in new]
    # Items: shift the moved rows' entries, then put the new ones after the last entry with the same parent
    items = raw_column(inv, "Items")
    for i, e in enumerate(items):
        v = int(e)
        if v & 15 == L and (v >> 4) >= pos:
            items[i] = _num(v + 16 * len(new))
    pmap = _items_parent_map(save, inv_i)
    mine = {((pos + k) << 4) | L for k in range(len(new))}
    at = None
    for i, e in enumerate(items):
        v = int(e)
        if pmap.get(v) == parent_index and v not in mine:
            at = i + 1
    at = len(items) if at is None else at
    items[at:at] = [_num(v) for v in sorted(mine)]
    save.block(INVENTORY_BLOCK).touch()
    return pos


def parent_index(save: Jsav, inv_i: int, guid: int, add: bool = False) -> int | None:
    """The ParentGuids index of a GUID; with add, a new entry at the end when it has none (as Save Garage does, tested
    on PS5s: the game sorts the table again the next time it saves)."""
    pg = raw_column(_inv(save, inv_i), "ParentGuids")
    for i, g in enumerate(pg):
        if int(g) & M64 == guid & M64:
            return i
    if not add:
        return None
    signed = guid & M64
    pg.append(_num(signed - (1 << 64) if signed >= 1 << 63 else signed))
    save.block(INVENTORY_BLOCK).touch()
    return len(pg) - 1


def remove_row(save: Jsav, inv_i: int, L: int, row: int) -> None:
    remove_rows(save, inv_i, L, {row})


def remove_rows(save: Jsav, inv_i: int, L: int, which: set[int]) -> None:
    """Take rows out of a list, close up the rest, and do the same in Items."""
    if not which:
        return
    inv = _inv(save, inv_i)
    lst = _list(save, inv_i, L)
    n, gone = _row_count(lst), sorted(which)
    if gone[0] < 0 or gone[-1] >= n:
        raise RowError("no row %d" % (gone[0] if gone[0] < 0 else gone[-1]))
    for key, val in lst:
        data = val.get("$data") if isinstance(val, Obj) else val
        if isinstance(data, list) and len(data) == n:
            data[:] = [x for r, x in enumerate(data) if r not in which]
    items, left = raw_column(inv, "Items"), []
    for e in items:
        v = int(e)
        if v & 15 == L:
            if v >> 4 in which:
                continue
            before = bisect_left(gone, v >> 4)
            e = _num(v - 16 * before) if before else e
        left.append(e)
    items[:] = left
    save.block(INVENTORY_BLOCK).touch()


def drop_parent_if_unused(save: Jsav, inv_i: int, pidx: int) -> bool:
    """Take a ParentGuids entry out when no row of any list points to it any more (the game keeps none without a
    child), moving every later index down one."""
    inv = _inv(save, inv_i)
    lists = [inv.get(k) for k in LIST_KEYS.values() if inv.get(k) is not None]
    cols = [c for c in (raw_column(l, "ParentGuidIndices") for l in lists) if c is not None]     # Jason's has no cars
    if any(int(x) == pidx for c in cols for x in c):
        return False
    pg = raw_column(inv, "ParentGuids")
    del pg[pidx]
    for c in cols:
        for i, x in enumerate(c):
            if int(x) > pidx:
                c[i] = _num(int(x) - 1)
    save.block(INVENTORY_BLOCK).touch()
    return True


def field_key(name: str) -> str:
    from .joaat import joaat, key_of
    return key_of(joaat(name))


# ---------------------------------------------------------------------------------------------- helpers per feature
def inventory_index(save: Jsav, who: str) -> int:
    from .inventory import owner_name
    for i, inv in enumerate(field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []):
        iid = field(inv, "InventoryId")
        if iid is not None and owner_name(int(iid)).lower() == who.lower():
            return i
    raise RowError("no inventory for %s" % who)


def rows_of(save: Jsav, inv_i: int, L: int) -> list[dict]:
    lst = _list(save, inv_i, L)
    cols = {k: column(lst, k) for k in ROW_COLUMNS + ("EquippedFlags",)}
    return [{"row": r, "guid": cols["Guids"][r] & M64, "parent": cols["ParentGuidIndices"][r],
             "item": cols["ItemIds"][r] & M32, "slot": cols["SlotIds"][r] & M32, "qty": cols["Quantities"][r],
             "eq": bool(cols["EquippedFlags"][r])} for r in range(len(cols["Guids"]))]


def give_garments(save: Jsav, who: str, garments: list[tuple[int, int]], guids: GuidCounter) -> list[int]:
    """Garment rows, (item, slot) each, in the wardrobe list, as the game writes bought ones. Returns the items that
    were added; one already owned is left out."""
    i = inventory_index(save, who)
    rows = rows_of(save, i, 4)
    have = {r["item"] for r in rows}
    # the wardrobe container: the parent most garment rows share
    counts = Counter(r["parent"] for r in rows if r["slot"] != 0 and r["parent"] >= 0)
    new = []
    for item, slot in garments:
        if item not in have:
            have.add(item)
            new.append(NewRow(item, slot, guids.next()))
    if new:
        insert_rows(save, i, 4, max(counts, key=counts.get), new)
    return [r.item for r in new]


# --- PlayerAppearance looks -----------------------------------------------------------------------------------------
def _looks(save: Jsav):
    b = save.block(APPEARANCE_BLOCK)
    return b, b.payload.first("$0x32fe6867")


def _character_key(save: Jsav, who: str) -> str:
    if who.lower() in CHARACTERS:
        return CHARACTERS[who.lower()]
    raise RowError("no look records known for %s" % who)


def _base_kits(save: Jsav, who: str) -> list:
    b, chars = _looks(save)
    key = _character_key(save, who)
    for ch in chars:
        if ch.get("$key") == key:
            for rec in ch.get("$0x05d6ce7c") or []:
                if rec.get("$key") == BASE_LOOK:
                    kits = rec.get(KITS)
                    if isinstance(kits, list):
                        return kits
    raise RowError("no base look for %s" % who)


def kit_names(save: Jsav, who: str) -> list[int]:
    return [int(k.get(KIT_NAME).get("$data"), 16) for k in _base_kits(save, who)]


def _new_kit(item: int) -> Obj:
    return Obj([(KIT_NAME, Obj([("$data", "0x%08x" % item)])), (STATE_NAME, Obj([("$data", STATE_BASE)]))])


def add_kit(save: Jsav, who: str, item: int) -> None:
    kits = _base_kits(save, who)
    kits.append(_new_kit(item))
    save.block(APPEARANCE_BLOCK).touch()


def remove_kit(save: Jsav, who: str, item: int) -> None:
    kits = _base_kits(save, who)
    kits[:] = [k for k in kits if int(k.get(KIT_NAME).get("$data"), 16) != item]
    save.block(APPEARANCE_BLOCK).touch()


def _wardrobe_parent_main(save: Jsav, i: int) -> int:
    """The wardrobe container's index for main-list cosmetics: the parent of the hair, its color or a tattoo. (A hairstyle
    from the story has no row, but its color does.)"""
    for r in rows_of(save, i, 1):
        if r["slot"] in (SLOT_HAIR, SLOT_HAIR_COLOR, SLOT_TATTOO):
            return r["parent"]
    raise RowError("This save has no wardrobe to put it in yet. Play past the prologue first.")


def give_tattoo(save: Jsav, who: str, item: int, guids: GuidCounter) -> bool:
    i = inventory_index(save, who)
    rows = rows_of(save, i, 1)
    if any(r["item"] == item for r in rows):
        return False
    from .tree import set_equipped  # noqa: F401  (flags are written directly below)
    parent = _wardrobe_parent_main(save, i)
    flags = raw_column(_list(save, i, 1), "EquippedFlags")
    for r in rows:
        if r["slot"] == SLOT_TATTOO and r["eq"]:
            flags[r["row"]] = False
    insert_row(save, i, 1, item, SLOT_TATTOO, parent, guids.next(), 1, True)
    add_kit(save, who, item)
    return True


def set_hair(save: Jsav, who: str, item: int, guids: GuidCounter) -> int | None:
    """Swap the character's hairstyle; returns the old style's item (None when already this style)."""
    i = inventory_index(save, who)
    old = [r for r in rows_of(save, i, 1) if r["slot"] == SLOT_HAIR]
    if len(old) > 1:
        raise RowError("%s has %d hairstyles in this save, and the game keeps one. Take the extra ones out in the editor "
                       "that added them first." % (who.title(), len(old)))
    if not old or old[0]["item"] not in kit_names(save, who):      # changing it would leave two kinds of hair in the look
        raise RowError("%s is wearing a hairstyle from the story. Get a haircut in the game first, then you can change it "
                       "here." % who.title())
    old = old[0]
    if old["item"] == item:
        return None
    parent = old["parent"]
    remove_row(save, i, 1, old["row"])
    insert_row(save, i, 1, item, SLOT_HAIR, parent, guids.next(), 1, True)
    remove_kit(save, who, old["item"])
    add_kit(save, who, item)
    return old["item"]


def give_gun_part(save: Jsav, who: str, item: int, slot: int, sibling_item: int, guids: GuidCounter,
                  fit: bool = True) -> bool:
    """A gun attachment the way the game writes a bought one: a main-list row next to the part it replaces
    (sibling_item, an owned part of the same gun at the same slot), fitted, and that part un-fitted."""
    i = inventory_index(save, who)
    rows = rows_of(save, i, 1)
    sib = [r for r in rows if r["item"] == sibling_item and r["slot"] == slot]
    if len(sib) != 1:
        raise RowError("need exactly one owned part %08x at slot %08x, found %d" % (sibling_item, slot, len(sib)))
    parent = sib[0]["parent"]
    if any(r["item"] == item and r["parent"] == parent for r in rows):
        return False
    if fit:
        flags = raw_column(_list(save, i, 1), "EquippedFlags")
        for r in rows:
            if r["parent"] == parent and r["slot"] == slot and r["eq"]:
                flags[r["row"]] = False
    insert_row(save, i, 1, item, slot, parent, guids.next(), 1, fit)
    return True
