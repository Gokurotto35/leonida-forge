"""Clothes: what each character owns and wears, and their saved outfits. Read only.

THE WARDROBE (wardrobe list $0x9098d12e of each character's inventory): one row per garment owned, at its slot
(slotid_wardrobe_*); EquippedFlags marks what is worn. The same list holds the character's gender row and the saved
outfit kits (slotid_loadout_*).

THE OUTFITS (PlayerAppearance $0x9653b39d, from Save Garage's outfits.py and equip.py notes): $0x32fe6867 holds one
entry per character (Jason $key 0x072b3ff4, Lucia 0xd058819f); its $0x05d6ce7c holds 31 outfit records, 11 of them the
player's saved outfits, the rest the game's own (the outfit being worn, story outfits). A record's $0xfb5bb20d lists
its garments ({$0x65121749 KitName, $0x3eaddcd7 StateName}) and $0xce95106e its name label. The entry's
$0x6a7e136d is the slot of the outfit being worn.

There is no "wear this" edit: the game records a worn garment twice (the row's flag and the active outfit's kits), and
Save Garage's PS5 tests show it doesn't always keep an outfit written that way (gloves didn't show; a mask was gone after
the next save). A saved outfit (outfits.py) is the reliable way: pick it at a wardrobe in the game.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field as dfield

from . import catalog, gamedata
from .jsav import Jsav
from .tables import field
from .tree import Node, inventories

APPEARANCE_BLOCK = 0x9653B39D
K_ENTRIES, K_SAVED, K_KITS, K_KIT, K_STATE, K_LABEL, K_ACTIVE = (
    "$0x32fe6867", "$0x05d6ce7c", "$0xfb5bb20d", "$0x65121749", "$0x3eaddcd7", "$0xce95106e", "$0x6a7e136d")
ENTRY_OWNER = {0x072B3FF4: "Jason", 0xD058819F: "Lucia"}
SAVED_SLOTS = {0x563E915A, 0x6D89BEDC, 0x880274E1, 0x9C0B9D3B, 0x9DC7A0B3, 0xA1205245, 0xB8A05664, 0xCA6379EA,
               0xE251A9C6, 0xFD375F91, 0xFEFD631D}           # Save Garage's outfitdata.OUTFIT_SLOTS
OUTFIT_LABEL = 0xCBE62F7C                                    # the name a player-saved outfit gets: "Outfit"


@dataclass
class Outfit:
    slot: int
    label: int
    kits: list[tuple[int, int]]            # (garment item, state)
    saved: bool
    worn: bool = False


@dataclass
class Wardrobe:
    owner: str
    garments: list[Node] = dfield(default_factory=list)
    outfits: list[Outfit] = dfield(default_factory=list)

    @property
    def worn(self) -> list[Node]:
        return [g for g in self.garments if g.equipped]


def garment_name(item: int) -> str:
    return gamedata.garment_labels().get(item) or catalog.get().item(item)


def slot_kind(slot: int) -> str:
    n = catalog.get().internal.get(slot) or catalog.get().item(slot)
    m = re.match(r"slotid_wardrobe_(.+)$", n)
    return m.group(1) if m else n


def is_garment(n: Node) -> bool:
    """A wardrobe row that is a garment: at a slotid_wardrobe_* slot, or a named garment at a slot we can't name."""
    slot = catalog.get().internal.get(n.slot)
    if slot is not None:
        return slot.startswith("slotid_wardrobe_")
    return n.item in gamedata.garment_labels()


def _hexval(o) -> int:
    v = o.get("$data") if hasattr(o, "get") else o
    return int(str(v), 16) if isinstance(v, str) else int(v or 0)


def read(save: Jsav, who: str | None = None) -> list[Wardrobe]:
    out = {}
    for inv in inventories(save):
        if inv.owner not in ("Lucia", "Jason") or (who and inv.owner.lower() != who.lower()):
            continue
        w = out.setdefault(inv.owner, Wardrobe(inv.owner))
        w.garments = [n for n in inv.in_list("wardrobe") if is_garment(n)]
    try:
        entries = field(save.block(APPEARANCE_BLOCK).payload, K_ENTRIES) or []
    except KeyError:
        entries = []
    for e in entries:
        owner = ENTRY_OWNER.get(_hexval(e.get("$key")) & 0xFFFFFFFF)
        if owner not in out:
            continue
        active = _hexval(e.get(K_ACTIVE)) if e.get(K_ACTIVE) is not None else None
        for r in e.get(K_SAVED) or []:
            slot = _hexval(r.get("$key")) & 0xFFFFFFFF
            kits = [(_hexval(k.get(K_KIT)) & 0xFFFFFFFF, _hexval(k.get(K_STATE)) & 0xFFFFFFFF) for k in (r.get(K_KITS) or [])]
            label = _hexval(r.get(K_LABEL)) & 0xFFFFFFFF if r.get(K_LABEL) is not None else 0
            out[owner].outfits.append(Outfit(slot, label, kits, slot in SAVED_SLOTS, slot == active))
    return [out[k] for k in sorted(out)]
