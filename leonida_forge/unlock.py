"""Give or unlock wardrobe, barber, tattoo and gun-attachment items, choosing from Save Garage's catalogues (read as
data). The writes are rows.py's, which re-create the game's own edits exactly and passed on PS5 (Test J, 11 Dec 2026).

What counts as safe by default:
  * garments: catalogue items of kind 'clothing' for that character in the wardrobe list (l 4) that game-written saves
    have held ('game' tag) or the game's item database lists ('itemdb'); never the three the game hides from the
    wardrobe. With every_color also the ones only seen in edited saves ('edited'), mostly more colors of the same
    clothes: 2,121 of them loaded and showed as owned on a PS5 (uploaded 11 Dec 2026). Left out even then: a garment a PS5
    hid an outfit for or dropped after a load, and one at a wardrobe slot no confirmed garment uses.
  * tattoos: applied one by one (row + look kit). Owning a tattoo without wearing it is the state that broke the
    parlours in Save Garage's research, so there is no "unlock all tattoos".
  * gun attachments: every catalogue part of a gun the character owns, added unfitted under the gun's base kit.
"""

from __future__ import annotations

from . import gamedata, rawjson, rows
from .tables import column, raw_column
from .jsav import Jsav

HIDDEN = {0x39FC8BAA, 0xE54125F5, 0xD63D6549}      # Lucia's vest and work boots, Jason's gloves: the game hides them
CH = {"jason": "J", "lucia": "L"}


class UnlockError(Exception):
    pass


def _who(who: str) -> str:
    w = who.lower()
    if w not in CH:
        raise UnlockError("character must be jason or lucia")
    return w


def owned(save: Jsav, who: str) -> set[int]:
    i = rows.inventory_index(save, who)
    return {r["item"] for L in (1, 4) for r in rows.rows_of(save, i, L)}


def garment_choices(who: str, story: bool = True, every_color: bool = False) -> list[dict]:
    from .outfits import refused
    c = CH[_who(who)]
    mine = [(h, e, set(e.get("tg") or ())) for h, e in gamedata.item_db().items()
            if e.get("k") == "clothing" and e.get("c") == c and e.get("l") == 4 and h not in HIDDEN]
    confirmed = [(h, e, t) for h, e, t in mine if t & {"game", "itemdb"}]
    out = [e for _, e, t in confirmed if story or "story" not in t]
    if every_color:
        slots, bad = {e["s"] for _, e, _ in confirmed}, refused()
        out += [e for h, e, t in mine if not t & {"game", "itemdb"} and e["s"] in slots and h not in bad
                and (story or "story" not in t)]
    return sorted(out, key=lambda e: (e.get("cat") or "", e.get("t") or e.get("n") or "", e["id"]))


def give_garments(save: Jsav, who: str, items: list[int], guids: rows.GuidCounter | None = None) -> list[int]:
    who = _who(who)
    db = gamedata.item_db()
    for h in items:
        e = db.get(h)
        if not e or e.get("k") != "clothing" or e.get("l") != 4:
            raise UnlockError("%08x is not a garment in the catalogue" % h)
        if e.get("c") != CH[who]:
            raise UnlockError("%08x is %s's, not %s's" % (h, e.get("c"), who))
    done = rows.give_garments(save, who, [(h, int(db[h]["s"], 16)) for h in items], guids or rows.GuidCounter(save))
    if done:
        fix_unlock_states(save)      # an owned garment at unlock state 0 isn't shown: 0 -> 15, as the game hands one out
    return done


def missing_garments(save: Jsav, who: str, story: bool = True, every_color: bool = False) -> list[int]:
    have = owned(save, who)
    return [int(e["id"], 16) for e in garment_choices(who, story, every_color) if int(e["id"], 16) not in have]


def unlock_all_garments(save: Jsav, who: str, story: bool = True, every_color: bool = False) -> list[int]:
    return give_garments(save, who, missing_garments(save, who, story, every_color))


def hair_choices(who: str) -> list[dict]:
    c = CH[_who(who)]
    return sorted((e for e in gamedata.item_db().values() if e.get("s") == "68146fbf" and e.get("c") == c),
                  key=lambda e: e["id"])


def tattoo_choices(who: str) -> list[tuple[int, tuple]]:
    w = _who(who)
    return sorted(((h, v) for h, v in gamedata.tattoo_db().items() if v[0] == w and v[1]), key=lambda x: x[1][1])


def find_tattoo(who: str, name: str) -> int:
    hits = [h for h, v in tattoo_choices(who) if v[1].lower() == name.lower()]
    if not hits:
        hits = [h for h, v in tattoo_choices(who) if name.lower() in v[1].lower()]
    if len(hits) != 1:
        raise UnlockError("%d tattoos match %r" % (len(hits), name))
    return hits[0]


def _part_prefix(name: str) -> str | None:
    if not name or not name.startswith("weaponmod_"):
        return None
    parts = name.split("_")
    # weaponmod_<class>_<gun>_<slot>... : the gun is the first two words after weaponmod
    return "_".join(parts[:3]) + "_" if len(parts) > 3 else None


def missing_gun_parts(save: Jsav, who: str) -> list[tuple[int, int, int]]:
    """(attachment, slot, the base kit's ParentGuids index) for every catalogue attachment a gun the character has
    parts for could still get."""
    who = _who(who)
    db = gamedata.item_db()
    i = rows.inventory_index(save, who)
    main = rows.rows_of(save, i, 1)
    by_prefix: dict[str, dict[int, int]] = {}
    for r in main:
        e = db.get(r["item"])
        p = _part_prefix(e.get("n", "")) if e else None
        if p:
            by_prefix.setdefault(p, {})
            by_prefix[p][r["parent"]] = by_prefix[p].get(r["parent"], 0) + 1
    out = []
    attachments = [(h, e) for h, e in sorted(db.items()) if e.get("k") == "attachment" and e.get("n")]
    for p, parents in by_prefix.items():
        parent = max(parents, key=parents.get)          # the base kit: the parent most of the gun's parts share
        have = {r["item"] for r in main if r["parent"] == parent}
        out += [(h, int(e["s"], 16), parent) for h, e in attachments if e["n"].startswith(p) and h not in have]
    return out


def unlock_gun_parts(save: Jsav, who: str) -> list[int]:
    """Every attachment missing_gun_parts names, added unfitted under that gun's base kit."""
    todo = missing_gun_parts(save, who)
    i, guids = rows.inventory_index(save, _who(who)), rows.GuidCounter(save)
    by_parent: dict[int, list] = {}
    for h, slot, parent in todo:
        by_parent.setdefault(parent, []).append(rows.NewRow(h, slot, guids.next()))
    for parent, new in by_parent.items():
        rows.insert_rows(save, i, 1, parent, new)
    return [h for h, _, _ in todo]


# ------------------------------------------------------------------------------------------------ unlock states
def fix_unlock_states(save: Jsav) -> dict:
    """Owned things the game hides while their unlock state says "not unlocked" (Save Garage's weaponunlocks notes):
    an owned garment at state 0 becomes 15, as the game writes when it hands one out (13 watches an editor added at 0
    were missing on a PS5; the game keeps the state an edit leaves); an owned weapon variant (a kit that isn't a
    gun's standard kit) becomes state | 15 (PS5-confirmed: the weapon locker then equips it). Nothing else moves; an
    id in neither list stays unlisted (the game decides where an id goes)."""
    db = gamedata.item_db()
    owned_items = set()
    for who in ("lucia", "jason"):
        i = rows.inventory_index(save, who)
        for L in (1, 3, 4):
            owned_items |= {r["item"] for r in rows.rows_of(save, i, L)}
    garments = {h for h in owned_items if (db.get(h) or {}).get("k") in ("clothing", "piercing")}
    variants = {h for h in owned_items if (db.get(h) or {}).get("k") == "weapon_kit" and not (db.get(h) or {}).get("b")}
    k_ids, k_states = rows.field_key("UnlockItemHashArray"), rows.field_key("UnlockItemPackedDataArray")
    changed = {"garments": 0, "variants": 0}
    for blk in save.code:
        p = blk.payload
        if not isinstance(p, rawjson.Obj) or not p.has(k_ids):
            continue
        ids = [int(x) & 0xFFFFFFFF for x in column(p, "UnlockItemHashArray")]
        st = raw_column(p, "UnlockItemPackedDataArray")
        touched = False
        for j, h in enumerate(ids):
            v = int(st[j])
            if h in garments and v == 0:
                st[j] = rawjson.number(15); changed["garments"] += 1; touched = True
            elif h in variants and v | 15 != v:
                st[j] = rawjson.number(v | 15); changed["variants"] += 1; touched = True
        if touched:
            blk.touch()
    return changed
