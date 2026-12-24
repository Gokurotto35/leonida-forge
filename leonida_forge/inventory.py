"""The inventory block ($0xd3f59a5e): every character's items, vehicles, weapons, clothes.

Layout (confirmed on "The End of the Road"):
  Inventories[]: one per owner. InventoryId 0xc0000002 = Lucia, 0xc0000003 = Jason, others are stashes/garages.
    Each holds collections, all column tables of the same length:
      Guids, ParentGuidIndices, ItemIds (item hash), SlotIds (slot hash), Quantities, EquippedFlags, ...
    $0xfc8f2620 = general items, $0x6ebbccb1 = vehicles, $0xc500ddf4 = weapons,
    $0x9098d12e = clothes, $0x1085013f = named items.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import catalog
from .jsav import Jsav
from .joaat import key_of
from .tables import column, field

INVENTORY_BLOCK = 0xD3F59A5E
COLLECTIONS = {0xFC8F2620: "items", 0x6EBBCCB1: "vehicles", 0xC500DDF4: "weapons", 0x9098D12E: "clothes", 0x1085013F: "named"}
M32 = 0xFFFFFFFF


@dataclass
class Row:
    inventory: int        # index in Inventories
    owner: str            # Lucia / Jason / 0x...
    collection: str
    row: int              # row index inside the collection
    item: int
    slot: int
    quantity: int
    equipped: bool


def owner_name(inv_id: int) -> str:
    return catalog.INVENTORY_OWNERS.get(inv_id & M32, "0x%08x" % (inv_id & M32))


def rows(save: Jsav) -> list[Row]:
    out = []
    invs = field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []
    for n, inv in enumerate(invs):
        iid = field(inv, "InventoryId")
        owner = owner_name(int(iid)) if iid is not None else "?"
        for h, cname in COLLECTIONS.items():
            col = inv.get(key_of(h))
            if col is None:
                continue
            ids, slots, qty = column(col, "ItemIds"), column(col, "SlotIds"), column(col, "Quantities")
            eq = column(col, "EquippedFlags")
            for i, item in enumerate(ids):
                out.append(Row(n, owner, cname, i, item & M32, (slots[i] if i < len(slots) else 0) & M32,
                               qty[i] if i < len(qty) else 0, bool(eq[i]) if i < len(eq) else False))
    return out


def totals(save: Jsav, who: str | None = None, collection: str | None = None) -> dict[tuple[str, int], int]:
    """(owner, item hash) -> total quantity over all stacks."""
    out: dict[tuple[str, int], int] = {}
    for r in rows(save):
        if who and r.owner.lower() != who.lower():
            continue
        if collection and r.collection != collection:
            continue
        out[(r.owner, r.item)] = out.get((r.owner, r.item), 0) + int(r.quantity)
    return out
