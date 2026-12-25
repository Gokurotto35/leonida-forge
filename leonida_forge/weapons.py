"""Guns, their kits and their attachments, and swapping what is fitted.

How the game keeps a gun (our saves, and Save Garage's guns.py, which built guns from 15 game-written saves):
  weapons list:  the gun (weaponspec_...), under the character's weapon container, slotid_owned_weapons_0
  main list:     under the gun, one row per kit it owns (weaponkit_<class>_001, a reward or story finish, ...), all at
                 the gun's kit slot; exactly one is equipped: the variant the gun is.
                 under the kit, every attachment the character owns for it (weaponmod_<class>_<part>_...), each at its
                 part's slot (sight, barrel, grip, ...); in each slot at most one is equipped: the part that is fitted
                 (some slots, an optional accessory, can have none fitted: 2 of 242 in our game-written saves).
A shop purchase adds a part row under the kit and moves the equipped mark to it (slot 0 -> 1 of our A/B test).

So fitting another part the character already owns, or switching the gun to another kit it owns, is only moving that
mark between rows that are there: no row is added or removed, and the save keeps the shape the game writes when you
change parts in the gun shop. Tested on a PS5 (9 Dec 2026).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import catalog, gamedata
from .jsav import Jsav
from .tree import Node, inventories, set_equipped


class WeaponEditError(Exception):
    pass


@dataclass
class Gun:
    owner: str
    node: Node
    kits: list[Node]

    @property
    def name(self) -> str:
        return self.node.name

    @property
    def active_kit(self) -> Node | None:
        on = [k for k in self.kits if k.equipped]
        return on[0] if len(on) == 1 else None

    @property
    def base_kit(self) -> Node | None:
        """The kit that carries the parts (the _001 kit; a reward finish has none of its own)."""
        with_parts = [k for k in self.kits if k.children]
        return max(with_parts, key=lambda k: len(k.children)) if with_parts else None

    def slots(self, kit: Node | None = None) -> dict[int, list[Node]]:
        kit = kit or self.base_kit
        out: dict[int, list[Node]] = {}
        for p in (kit.children if kit else []):
            out.setdefault(p.slot, []).append(p)
        return out


def slot_label(slot: int, parts: list[Node]) -> str:
    """'sight', 'barrel', ... from the slot's name, or from its parts' names when the slot's name isn't known."""
    cat = catalog.get()
    name = cat.internal.get(slot)
    if name:
        m = re.match(r"slotid_weapon(?:mod|kit)_(?:[a-z]+_[a-z]+)_(.+)$", name)
        if m:
            return m.group(1).replace("_default", "").replace("_def", "")
    words = []
    for p in parts:
        n = cat.internal.get(p.item) or ""
        m = re.match(r"weaponmod_[a-z]+_[a-z]+_([a-z]+)_", n)
        if m:
            words.append(m.group(1))
    if words:
        return max(set(words), key=words.count)
    return "0x%08x" % slot


def guns(save: Jsav, who: str | None = None) -> list[Gun]:
    out = []
    for inv in inventories(save):
        if inv.owner not in ("Lucia", "Jason") or (who and inv.owner.lower() != who.lower()):
            continue
        for n in inv.in_list("weapons"):
            kits = [c for c in n.children if c.list == "main"]
            out.append(Gun(inv.owner, n, kits))
    return out


def _match(text: str, nodes: list[Node]) -> list[Node]:
    t = text.strip().lower()
    if t.startswith("0x"):
        h = int(t, 16)
        return [n for n in nodes if n.item == h]
    exact = [n for n in nodes if n.name.lower() == t or (n.internal or "").lower() == t]
    return exact or [n for n in nodes if t in n.name.lower() or t in (n.internal or "").lower()]


def find_gun(save: Jsav, who: str, text: str) -> Gun:
    gs = [g for g in guns(save, who)]
    hits = [g for g in gs if g.node in _match(text, [x.node for x in gs])]
    if not hits:
        raise WeaponEditError("%s has no gun matching %r" % (who, text))
    if len({g.node.item for g in hits}) > 1:
        raise WeaponEditError("several guns match %r: %s" % (text, ", ".join(sorted({g.name for g in hits}))))
    return hits[0]


def fit_part(save: Jsav, who: str, gun_text: str, part_text: str) -> tuple[Gun, Node, list[Node]]:
    """Fit an attachment the character owns for that gun: equipped on it, off on the others in its slot.
    Returns (gun, the part, the parts that were taken off)."""
    g = find_gun(save, who, gun_text)
    kit = g.base_kit
    if kit is None:
        raise WeaponEditError("%s's %s has no attachments" % (who, g.name))
    slots = g.slots(kit)
    want_slot = None
    if ":" in part_text:                               # "sight:Standard": several slots have a "Standard"
        want_slot, part_text = (x.strip() for x in part_text.split(":", 1))
    parts = [p for sl, ps in slots.items() for p in ps
             if want_slot is None or slot_label(sl, ps).lower() == want_slot.lower()]
    hits = _match(part_text, parts)
    if not hits:
        raise WeaponEditError("%s doesn't own %r for the %s (owned: %s)"
                              % (who, part_text, g.name, ", ".join(sorted({p.name for p in parts}))))
    if len({p.item for p in hits}) > 1:
        raise WeaponEditError("several parts match %r; name the slot too, e.g. %s" % (part_text, ", ".join(
            sorted({"'%s:%s'" % (slot_label(p.slot, slots[p.slot]), p.name) for p in hits}))))
    part = hits[0]
    same = g.slots(kit)[part.slot]
    if sum(p.equipped for p in same) > 1:
        raise WeaponEditError("that slot has more than one fitted part; not a layout the game writes")
    off = [p for p in same if p.equipped and p is not part]
    for p in off:
        set_equipped(save, p, False)
    if not part.equipped:
        set_equipped(save, part, True)
    return g, part, off


def switch_kit(save: Jsav, who: str, gun_text: str, kit_text: str) -> tuple[Gun, Node, Node | None]:
    """Make another kit the gun owns its active one (a finish or reward variant). Returns (gun, new kit, old kit)."""
    g = find_gun(save, who, gun_text)
    old = g.active_kit
    if old is None:
        raise WeaponEditError("%s's %s has no single active kit" % (who, g.name))
    standard = [k for k in g.kits if (gamedata.item_db().get(k.item) or {}).get("b")]
    hits = standard if kit_text.strip().lower() == "standard" else _match(kit_text, g.kits)
    if len({k.item for k in hits}) != 1:
        raise WeaponEditError("choose one of the finishes it owns: %s" % ", ".join("Standard" if k in standard else k.name for k in g.kits))
    new = hits[0]
    if new.slot != old.slot:
        raise WeaponEditError("that kit sits in another slot; not a switch the game makes")
    if new is not old:
        set_equipped(save, old, False)
        set_equipped(save, new, True)
    return g, new, old
