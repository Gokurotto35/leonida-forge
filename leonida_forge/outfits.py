"""Saved outfits: save what a character wears as an outfit (the game's own action), build one from garments the character
owns, copy, and clear.

WHAT THE GAME WRITES WHEN THE PLAYER SAVES AN OUTFIT (the owner's saves 4 -> 5, 11 Dec 2026):
  * The garments of the record being worn (the entry's ActiveOutfitSlot $0x6a7e136d, 9d26590d before) are copied, in
    their order and with their StateNames, into an empty outfit slot: Jason's e251a9c6, though eight outfit slots come
    before it in the save's order. The record: {"$key", IncludedKits [...], KitPedDefinitions [], WardrobeName
    {"$data": "0xcbe62f7c"} ("Outfit"), flag 0}.
  * ActiveOutfitSlot and PreferredActiveOutfitSlot ($0x8272bc03) become the new slot: the character now wears it.
  Nothing else in the block changes for it.

THE RULES WE KEEP (Save Garage's outfit notes; most come from PS5 tests where one bad piece hid a whole outfit):
  * Only the 11 outfit slots are written, never the game's 20 own records. The 6th slot in the save's order
    (a1205245) is never filled: the wardrobe never lists it (PS5-tested); the game lists 10 outfits at most.
  * A garment must be made for this character's body (the catalogue's L/J): the game puts 25 of Lucia's story garments
    in Jason's wardrobe too, and they don't belong in his outfits.
  * A garment must be the character's own: a row in this character's wardrobe list (for clothes it doesn't have yet,
    `clothes` first). Never one of the pieces a PS5 showed hiding an outfit, nor one a PS5 dropped after a load.
  * Never two garments at one wardrobe slot (no game-written record has that; two lower-body pieces hid an outfit).
  * StateName (how it's worn): the one this garment has in any of this character's records; for a garment never worn,
    BASE only when every garment seen at its wardrobe slot is BASE; otherwise refused until it has been worn once.
  * At most 60 garments (a 60-piece game-written outfit is listed and wearable on a PS5).
  * The name is "Outfit" or a label this character's records already use.
"""

from __future__ import annotations

import copy
from collections import Counter
from functools import lru_cache

from . import gamedata, rawjson, rows
from .jsav import Jsav
from .rawjson import Obj

APPEARANCE = 0x9653B39D
K_ENTRIES, K_SAVED, K_KITS, K_PEDS, K_LABEL, K_FLAG = (
    "$0x32fe6867", "$0x05d6ce7c", "$0xfb5bb20d", "$0x890aca98", "$0xce95106e", "$0xd690d968")
K_KIT, K_STATE, K_ACTIVE, K_PREFERRED = "$0x65121749", "$0x3eaddcd7", "$0x6a7e136d", "$0x8272bc03"
ENTRY = {"jason": "0x072b3ff4", "lucia": "0xd058819f"}
OUTFIT_SLOTS = (0x563E915A, 0x6D89BEDC, 0x880274E1, 0x9C0B9D3B, 0x9DC7A0B3, 0xA1205245, 0xB8A05664, 0xCA6379EA,
                0xE251A9C6, 0xFD375F91, 0xFEFD631D)                 # the save's order
HIDDEN = 0xA1205245
# where a new outfit goes: the slot the owner's game filled first, then the save's order; never the hidden one
FILL = (0xE251A9C6,) + tuple(s for s in OUTFIT_SLOTS if s not in (0xE251A9C6, HIDDEN))
LIMIT, MAX_KITS = 10, 60
OUTFIT, BASE = 0xCBE62F7C, 0x44E21C90
WARDROBE = 4


class OutfitError(Exception):
    pass


def _hx(o) -> int:
    return int(o.get("$data"), 16) if isinstance(o, Obj) else int(o) & 0xFFFFFFFF


# ------------------------------------------------------------------------------------------------ reading
def _entry(save: Jsav, who: str) -> Obj:
    for e in save.block(APPEARANCE).payload.get(K_ENTRIES):
        if e.get("$key") == ENTRY[who]:
            return e
    raise OutfitError("no outfits entry for %s" % who)


def records(save: Jsav, who: str) -> dict[int, Obj]:
    return {int(r.get("$key"), 16): r for r in _entry(save, who).get(K_SAVED)}


def kits(rec: Obj) -> list[tuple[int, int]]:
    return [(_hx(k.get(K_KIT)), _hx(k.get(K_STATE))) for k in rec.get(K_KITS)]


def label(rec: Obj) -> int:
    return _hx(rec.get(K_LABEL))


def is_empty(rec: Obj) -> bool:
    """Free for a new outfit: no garments and no name, or a leftover (a name other than "Outfit" with no garments,
    which the game writes when it drops a record's pieces at a load; Save Garage's LEFTOVERS)."""
    return not rec.get(K_KITS) and label(rec) != OUTFIT


def active(save: Jsav, who: str) -> int:
    return _hx(_entry(save, who).get(K_ACTIVE))


def saved(save: Jsav, who: str) -> list[tuple[int, int, Obj]]:
    """[(number shown in the save's order, slot, record)] for the 11 outfit slots."""
    r = records(save, who)
    return [(n, s, r[s]) for n, s in enumerate(OUTFIT_SLOTS, 1) if s in r]


# ------------------------------------------------------------------------------------------------ evidence
@lru_cache(maxsize=None)
def refused() -> dict[int, str]:
    """Garments no edit may write: garment -> why."""
    out = {}
    for d in gamedata.tables("equip").get("HIDES", {}).values():
        for h, why in d.items():
            out[int(h, 16)] = "a PS5 showed it hiding a whole outfit (%s)" % why
    for h in gamedata.tables("garmentdrops").get("DROPPED", ()):
        out.setdefault(int(h, 16), "a PS5 dropped it from the inventory after a load")
    return out


def _wardrobe_slots(save: Jsav, who: str) -> dict[int, int]:
    i = rows.inventory_index(save, who)
    return {r["item"]: r["slot"] for r in rows.rows_of(save, i, WARDROBE)}


def slot_of(save_slots: dict[int, int], garment: int) -> int | None:
    """A garment's wardrobe slot: its wardrobe row's in this save, else the item catalogue's (a piece worn from a game
    outfit has no row: Lucia's Thong Bikini Bottoms in the main save)."""
    if garment in save_slots:
        return save_slots[garment]
    s = (gamedata.item_db().get(garment) or {}).get("s")
    return int(s, 16) if s else None


def _states_seen(save: Jsav, who: str) -> dict[int, set]:
    seen: dict[int, set] = {}
    for rec in records(save, who).values():
        for g, st in kits(rec):
            seen.setdefault(g, set()).add(st)
    return seen


def state_for(save: Jsav, who: str, garment: int) -> int | None:
    seen = _states_seen(save, who)
    if garment in seen:
        sts = seen[garment]
        return BASE if BASE in sts else sorted(sts)[0]
    slots = _wardrobe_slots(save, who)
    at = slot_of(slots, garment)
    peers = [st for g, sts in seen.items() if slot_of(slots, g) == at for st in sts]
    if peers and set(peers) == {BASE}:
        return BASE
    return None


def check(save: Jsav, who: str, pieces: list[tuple[int, int]]) -> list[str]:
    """What is wrong with an outfit's garments for this character; [] when it can be written."""
    errs = []
    owned = _wardrobe_slots(save, who)
    bad = refused()
    seen = _states_seen(save, who)
    if len(pieces) > MAX_KITS:
        errs.append("%d garments: at most %d" % (len(pieces), MAX_KITS))
    for g, st in pieces:
        name = gamedata.garment_labels().get(g) or "0x%08x" % g
        if g in bad:
            errs.append("%s: %s" % (name, bad[g]))
        made_for = (gamedata.item_db().get(g) or {}).get("c", "LJ")
        if who[0].upper() not in made_for:
            errs.append("%s: made for %s's body (the game keeps some of her/his story clothes in both wardrobes)" % (
                name, "Lucia" if made_for == "L" else "Jason"))
        if g not in owned and g not in seen:
            errs.append("%s: %s doesn't own it (give it with `clothes` first)" % (name, who.title()))
        if g in seen and st not in seen[g]:
            errs.append("%s: never worn that way in this save" % name)
    slots = Counter(x for x in (slot_of(owned, g) for g, _ in pieces) if x is not None)
    for slot, n in slots.items():
        if n > 1:
            errs.append("%d garments at one wardrobe slot (0x%08x): an outfit can hold one per slot" % (n, slot))
    return errs


# ------------------------------------------------------------------------------------------------ writing
def _free_slot(save: Jsav, who: str, avoid=()) -> int:
    recs = records(save, who)
    used = sum(1 for s in OUTFIT_SLOTS if s in recs and not is_empty(recs[s]) and s not in avoid)
    if used >= LIMIT:
        raise OutfitError("%s has %d saved outfits: the game lists %d at most (clear one first)" % (who.title(), used, LIMIT))
    for s in FILL:
        if s in recs and is_empty(recs[s]) and s not in avoid:
            return s
    raise OutfitError("no free outfit slot")


def _write(save: Jsav, who: str, slot: int, pieces: list[tuple[int, int]], name: int, flag: int = 0) -> None:
    rec = records(save, who)[slot]
    tmpl = None
    for r in records(save, who).values():
        if r.get(K_KITS):
            tmpl = r.get(K_KITS)[0]
            break
    new_kits = []
    for g, st in pieces:
        k = copy.deepcopy(tmpl) if tmpl is not None else Obj([(K_KIT, Obj([("$data", "")])), (K_STATE, Obj([("$data", "")]))])
        k.first(K_KIT)[0] = ("$data", "0x%08x" % g)
        k.first(K_STATE)[0] = ("$data", "0x%08x" % st)
        new_kits.append(k)
    lst = rec.first(K_KITS)
    lst[:] = new_kits
    rec.first(K_LABEL)[0] = ("$data", "0x%08x" % name)
    rec[rec.index_of(K_FLAG)] = (K_FLAG, rawjson.number(flag))
    save.block(APPEARANCE).touch()


def _set_active(save: Jsav, who: str, slot: int) -> None:
    e = _entry(save, who)
    for k in (K_ACTIVE, K_PREFERRED):
        e.first(k)[0] = ("$data", "0x%08x" % slot)
    save.block(APPEARANCE).touch()


def save_worn(save: Jsav, who: str, wear: bool = True) -> dict:
    """The game's "save outfit": what the character wears now, into a free slot, named "Outfit"."""
    recs = records(save, who)
    cur = active(save, who)
    if cur in OUTFIT_SLOTS:
        raise OutfitError("%s is wearing saved outfit %d already" % (who.title(), OUTFIT_SLOTS.index(cur) + 1))
    pieces = kits(recs[cur])
    if not pieces:
        raise OutfitError("%s wears nothing to save" % who.title())
    slot = _free_slot(save, who)
    _write(save, who, slot, pieces, OUTFIT)
    if wear:
        _set_active(save, who, slot)
    return {"who": who, "slot": slot, "number": OUTFIT_SLOTS.index(slot) + 1, "garments": len(pieces), "worn": wear}


def build(save: Jsav, who: str, garments: list[int], name: int = OUTFIT, slot: int | None = None) -> dict:
    """An outfit of garments the character owns, each worn the way the save shows it worn."""
    pieces, unknown = [], []
    for g in garments:
        st = state_for(save, who, g)
        if st is None:
            unknown.append(gamedata.garment_labels().get(g) or "0x%08x" % g)
        pieces.append((g, st if st is not None else BASE))
    errs = check(save, who, pieces) + ["%s: never worn in this save, so how it's worn isn't known (wear it once)" % u
                                       for u in unknown]
    labels = {label(r) for r in records(save, who).values()} | {OUTFIT}
    if name not in labels:
        errs.append("the name 0x%08x isn't one this character's outfits use" % name)
    if errs:
        raise OutfitError("; ".join(errs))
    if slot is None:
        slot = _free_slot(save, who)
    elif slot not in OUTFIT_SLOTS or slot == HIDDEN:
        raise OutfitError("not an outfit slot the game lists")
    elif not is_empty(records(save, who)[slot]):
        raise OutfitError("outfit slot %d is in use (clear it first)" % (OUTFIT_SLOTS.index(slot) + 1))
    _write(save, who, slot, pieces, name)
    return {"who": who, "slot": slot, "number": OUTFIT_SLOTS.index(slot) + 1, "garments": len(pieces)}


def clear(save: Jsav, who: str, slot: int) -> dict:
    if slot not in OUTFIT_SLOTS:
        raise OutfitError("not an outfit slot")
    if active(save, who) == slot:
        raise OutfitError("%s is wearing that outfit" % who.title())
    n = len(kits(records(save, who)[slot]))
    _write(save, who, slot, [], 0)
    return {"who": who, "slot": slot, "number": OUTFIT_SLOTS.index(slot) + 1, "garments": n}


def copy_outfit(src: Jsav, src_who: str, src_slot: int, save: Jsav, who: str) -> dict:
    """An outfit from one save (or slot) into a free slot of this save, checked like a built one."""
    if src_who != who:
        raise OutfitError("outfits don't move between characters (the other body)")
    rec = records(src, src_who)[src_slot]
    pieces = kits(rec)
    errs = check(save, who, pieces)
    if errs:
        raise OutfitError("; ".join(errs))
    slot = _free_slot(save, who)
    _write(save, who, slot, pieces, label(rec) or OUTFIT, int(rec.get(K_FLAG)))
    return {"who": who, "slot": slot, "number": OUTFIT_SLOTS.index(slot) + 1, "garments": len(pieces)}


def slot_by_number(n: int) -> int:
    if not 1 <= n <= len(OUTFIT_SLOTS):
        raise OutfitError("outfit slots are numbered 1 to %d" % len(OUTFIT_SLOTS))
    return OUTFIT_SLOTS[n - 1]
