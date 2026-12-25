"""Give or unlock wardrobe, barber, tattoo and gun-attachment items, choosing from Save Garage's catalogues (read as
data). The writes are rows.py's, which re-create the game's own edits exactly and passed on PS5 (Test J, 11 Dec 2026).

What counts as safe by default:
  * garments: catalogue items of kind 'clothing' for that character in the wardrobe list (l 4) that game-written saves
    have held ('game' tag) or the game's item database lists ('itemdb'); never the three the game hides from the
    wardrobe. With every_color also the ones only seen in edited saves ('edited'), mostly more colors of the same
    clothes: 2,121 of them loaded and showed as owned on a PS5 (uploaded 11 Dec 2026). Left out even then: a garment a PS5
    hid an outfit for or dropped after a load, and one at a wardrobe slot no confirmed garment uses.
    Never the body armor vests: the game keeps one, in a color that is for good, and more of them turned a bought one
    black again (Save Garage, item 1.64.0).
  * not yet: what an unfinished mission still has to give or sell (story.py), and a garment the character has on but
    doesn't own, which the game would then tick as worn and take off when picked.
  * "own everything" also leaves out the luxury watches, because a gang hideout may never count as finished when its
    watch is owned already, and waits for the missions that send the characters to buy clothes.
  * tattoos: applied one by one (row + look kit). Owning a tattoo without wearing it is the state that broke the
    parlours in Save Garage's research, so there is no "unlock all tattoos".
  * gun attachments: parts for the guns the character owns, under the gun's standard finish, within what the game itself
    keeps on one gun (PARTS_MOST, SLOT_MOST). In every game-written save a slot with parts has exactly one fitted, so the
    first part in an empty slot is fitted, as when you buy one. Games crashed after an editor went past this.
"""

from __future__ import annotations

from collections import Counter

from . import gamedata, rawjson, rows, story
from .tables import column, raw_column
from .jsav import Jsav

VEST_SLOT = 0x9FD13851                             # slotid_wardrobe_armor_torso
PARTS_MOST, SLOT_MOST = 34, 5                      # parts under one finish and at one slot: the most in about 900
                                                   # game-written guns (Save Garage's engine/gungear.py)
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
            if e.get("k") == "clothing" and e.get("c") == c and e.get("l") == 4 and h not in HIDDEN and int(e["s"], 16) != VEST_SLOT]
    confirmed = [(h, e, t) for h, e, t in mine if t & {"game", "itemdb"}]
    out = [e for _, e, t in confirmed if story or "story" not in t]
    if every_color:
        slots, bad = {e["s"] for _, e, _ in confirmed}, refused()
        out += [e for h, e, t in mine if not t & {"game", "itemdb"} and e["s"] in slots and h not in bad
                and (story or "story" not in t)]
    return sorted(out, key=lambda e: (e.get("cat") or "", e.get("t") or e.get("n") or "", e["id"]))


def worn_unowned(save: Jsav, who: str) -> set[int]:
    """What the outfit a character has on holds that isn't in the wardrobe: the story dresses them in things it only gives
    later."""
    from . import outfits
    try:
        on = {h for h, _ in outfits.kits(outfits.records(save, who)[outfits.active(save, who)])}
    except (KeyError, outfits.OutfitError):
        return set()
    return on - owned(save, who)


def is_watch(h: int) -> bool:
    return "watch" in (gamedata.item_db().get(h, {}).get("tg") or ())


def give_garments(save: Jsav, who: str, items: list[int], guids: rows.GuidCounter | None = None, anyway: bool = False) -> list[int]:
    who = _who(who)
    db = gamedata.item_db()
    later = {} if anyway else story.held_back(save, who)
    for h in items:
        if h in later:
            raise UnlockError("%s still has to give or sell that one. Owning it first can get the mission stuck." % later[h])
        e = db.get(h)
        if not e or e.get("k") != "clothing" or e.get("l") != 4:
            raise UnlockError("%08x is not a garment in the catalogue" % h)
        if e.get("c") != CH[who]:
            raise UnlockError("%08x is %s's, not %s's" % (h, e.get("c"), who))
    done = rows.give_garments(save, who, [(h, int(db[h]["s"], 16)) for h in items], guids or rows.GuidCounter(save))
    if done:
        fix_unlock_states(save)      # an owned garment at unlock state 0 isn't shown: 0 -> 15, as the game hands one out
    return done


def missing_garments(save: Jsav, who: str, story_items: bool = True, every_color: bool = False, anyway: bool = False) -> list[int]:
    """The garments a character can be given now, one by one."""
    skip = owned(save, who)
    if not anyway:
        skip = skip | set(story.held_back(save, who)) | worn_unowned(save, who)
    return [int(e["id"], 16) for e in garment_choices(who, story_items, every_color) if int(e["id"], 16) not in skip]


def all_garments(save: Jsav, who: str, story_items: bool = True, every_color: bool = False, anyway: bool = False) -> list[int]:
    """The garments "own everything" gives: the ones above without the watches. None while a mission still sends the
    characters to buy clothes."""
    if not anyway and story.shopping_ahead(save):
        return []
    return [h for h in missing_garments(save, who, story_items, every_color, anyway) if anyway or not is_watch(h)]


def unlock_all_garments(save: Jsav, who: str, story_items: bool = True, every_color: bool = False, anyway: bool = False) -> list[int]:
    ahead = story.shopping_ahead(save)
    if ahead and not anyway:
        raise UnlockError("Finish %s first. %s you to buy clothes, and owning them all can get you stuck there."
                          % (" and ".join(ahead), "They send" if len(ahead) > 1 else "It sends"))
    return give_garments(save, who, all_garments(save, who, story_items, every_color, anyway), anyway=anyway)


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


def part_slot(e: dict, gun: int) -> int:
    """The slot a part takes on a gun: a few parts sit somewhere else on one of the guns they fit."""
    return int((e.get("gs") or {}).get("%08x" % gun) or e["s"], 16)


def missing_gun_parts(save: Jsav, who: str) -> dict[int, list[tuple[int, int, bool]]]:
    """{the ParentGuids index of a gun's standard finish: [(attachment, slot, fitted)]}: what can still go on each gun a
    character owns within what the game keeps on one. Every slot gets its first part before another gets its second, and
    parts seen in game-written saves come first."""
    from . import armory
    who = _who(who)
    db = gamedata.item_db()
    _, _, _, main, pg = armory._ctx(save, who)
    fits: dict[int, list[int]] = {}
    for h, e in db.items():
        if e.get("k") == "attachment":
            for g in e.get("g") or ():
                fits.setdefault(int(g, 16), []).append(h)
    out: dict[int, list[tuple[int, int, bool]]] = {}
    for gun, row in armory.owned_guns(save, who).items():
        base = [k for k in armory._children(main, pg, row["guid"]) if (db.get(k["item"]) or {}).get("b")]
        if len(base) != 1:
            continue                                        # a part goes under the standard finish, and some guns have none
        parent = [i for i, g in enumerate(pg) if g & rows.M64 == base[0]["guid"]]
        kids = armory._children(main, pg, base[0]["guid"])
        if not parent:
            continue
        have, used = {r["item"] for r in kids}, Counter(r["slot"] for r in kids)
        fitted = {r["slot"] for r in kids if r["eq"]}
        todo: dict[int, list[int]] = {}
        for h in sorted((h for h in fits.get(gun, ()) if h not in have), key=lambda h: ("game" not in (db[h].get("tg") or ()), h)):
            todo.setdefault(part_slot(db[h], gun), []).append(h)
        room, new = PARTS_MOST - len(kids), []
        while room > 0:
            open_ = [s for s, hs in todo.items() if hs and used[s] < SLOT_MOST]
            if not open_:
                break
            s = min(open_, key=lambda s: (used[s], s))
            new.append((todo[s].pop(0), s, s not in fitted))
            fitted.add(s)
            used[s] += 1
            room -= 1
        if new:
            out[parent[0]] = new
    return out


def unlock_gun_parts(save: Jsav, who: str) -> list[int]:
    """Give a character everything missing_gun_parts names."""
    todo = missing_gun_parts(save, who)
    i, guids = rows.inventory_index(save, _who(who)), rows.GuidCounter(save)
    for parent, new in todo.items():
        rows.insert_rows(save, i, 1, parent, [rows.NewRow(h, slot, guids.next(), 1, fit) for h, slot, fit in new])
    return [h for new in todo.values() for h, _, _ in new]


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
