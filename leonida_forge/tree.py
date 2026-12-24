"""An inventory as a tree: every row of every list, linked to its parent.

Each inventory (Inventories[n] of block $0xd3f59a5e) has five lists with the same first six columns (Guids,
ParentGuidIndices, ItemIds, SlotIds, Quantities, EquippedFlags): main ($0xfc8f2620), vehicles ($0x6ebbccb1), weapons
($0xc500ddf4), wardrobe ($0x9098d12e) and character ($0x1085013f). A row's parent is ParentGuids[ParentGuidIndices],
the Guid of a row in any of the lists. So a gun (weapons list) has its kit under it (main list), and the kit its
parts; a car (vehicles list) has its wear rows and trunk under it.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dfield

from . import catalog, rawjson
from .inventory import INVENTORY_BLOCK, owner_name
from .jsav import Jsav
from .tables import column, field, raw_column

M32 = 0xFFFFFFFF
LISTS = {"$0xfc8f2620": "main", "$0x6ebbccb1": "vehicles", "$0xc500ddf4": "weapons", "$0x9098d12e": "wardrobe",
         "$0x1085013f": "character"}


@dataclass
class Node:
    inventory: int
    owner: str
    list_key: str
    index: int
    guid: int
    parent: int | None            # parent's Guid, or None
    item: int
    slot: int
    quantity: int
    equipped: bool
    children: list["Node"] = dfield(default_factory=list, repr=False)

    @property
    def list(self) -> str:
        return LISTS[self.list_key]

    @property
    def name(self) -> str:
        return catalog.get().item(self.item)

    @property
    def internal(self) -> str | None:
        return catalog.get().internal.get(self.item)

    @property
    def slot_name(self) -> str:
        return catalog.get().item(self.slot)

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()


@dataclass
class Inventory:
    index: int
    owner: str
    nodes: list[Node]
    by_guid: dict[int, Node]

    def roots(self) -> list[Node]:
        return [n for n in self.nodes if n.parent is None or n.parent not in self.by_guid]

    def in_list(self, name: str) -> list[Node]:
        return [n for n in self.nodes if n.list == name]


def inventories(save: Jsav) -> list[Inventory]:
    out = []
    for i, inv in enumerate(field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []):
        iid = field(inv, "InventoryId")
        owner = owner_name(int(iid)) if iid is not None else "?"
        pg = column(inv, "ParentGuids")
        nodes = []
        for key in LISTS:
            c = inv.get(key)
            if c is None:
                continue
            g, p, it = column(c, "Guids"), column(c, "ParentGuidIndices"), column(c, "ItemIds")
            sl, q, e = column(c, "SlotIds"), column(c, "Quantities"), column(c, "EquippedFlags")
            for r in range(len(g)):
                pi = p[r] if r < len(p) else -1
                nodes.append(Node(i, owner, key, r, g[r] & 0xFFFFFFFFFFFFFFFF,
                                  (pg[pi] & 0xFFFFFFFFFFFFFFFF) if 0 <= pi < len(pg) else None,
                                  it[r] & M32, (sl[r] if r < len(sl) else 0) & M32,
                                  int(q[r]) if r < len(q) else 0, bool(e[r]) if r < len(e) else False))
        by_guid = {n.guid: n for n in nodes}
        for n in nodes:
            par = by_guid.get(n.parent) if n.parent is not None else None
            if par is not None and par is not n:
                par.children.append(n)
        out.append(Inventory(i, owner, nodes, by_guid))
    return out


def set_equipped(save: Jsav, node: Node, on: bool) -> None:
    inv = (field(save.block(INVENTORY_BLOCK).payload, "Inventories") or [])[node.inventory]
    col = raw_column(inv.get(node.list_key), "EquippedFlags")
    if col is None or node.index >= len(col) or not isinstance(col[node.index], bool):
        raise ValueError("no EquippedFlags value for that row")
    col[node.index] = bool(on)
    node.equipped = bool(on)
    save.block(INVENTORY_BLOCK).touch()


def set_column(save: Jsav, node: Node, column_name: str, value) -> None:
    inv = (field(save.block(INVENTORY_BLOCK).payload, "Inventories") or [])[node.inventory]
    col = raw_column(inv.get(node.list_key), column_name)
    if col is None or node.index >= len(col):
        raise ValueError("no %s value for that row" % column_name)
    col[node.index] = value if isinstance(value, bool) else rawjson.number(value)
    save.block(INVENTORY_BLOCK).touch()
