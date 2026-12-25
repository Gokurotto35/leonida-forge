"""Take back what a bulk edit put in a save that the game never would: this tool's before 1.0.2, or another editor's.

  * Guns: more finishes on one, more attachments under a finish or at one slot than the game keeps, or a slot with none
    fitted. Games crashed after edits like that (Save Garage's engine/items.py, WHAT ONE GUN HOLDS). Nothing in use comes
    off. A reward finish only does when the gun has no other to spare, and its award goes with it, so the game can give it
    again.
  * Clothes a mission still has to give (story.py). The game hands them out again in the mission.
  * Clothes from the stores, while a mission still sends the characters to buy some and one of them owns nearly all.
  * Jason's longarms, while Gear Up still has to sell him one and he owns nearly all.
A garment being worn or in a saved outfit stays, and so does a gun being carried. The bought ones can be added again after
the mission. The rows come out the way Save Garage's own repairs take them out (storyblock.py, removeclothes.py).
"""

from __future__ import annotations

from collections import Counter

from . import armory, gamedata, outfits, rawjson, rows, story
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .tables import column, raw_column
from .unlock import PARTS_MOST, SLOT_MOST, VEST_SLOT

WHO = ("lucia", "jason")
WARDROBE = 4
STORES = "the stores"
# So many that only a bulk edit adds them. At the end of the story a character has a few dozen to a few hundred garments
# from the stores, and Jason has 13 longarms. Gear Up is his third mission.
STORE_CLOTHES_MANY, LONGARMS_MANY = 1000, 10


def _set_fitted(save: Jsav, i: int, row: int) -> None:
    for key, val in rows._list(save, i, armory.MAIN):
        if key == rows.field_key("EquippedFlags"):
            (val.get("$data") if isinstance(val, rawjson.Obj) else val)[row] = True
    save.block(INVENTORY_BLOCK).touch()


def crowded_guns(save: Jsav, who: str) -> list[dict]:
    """[{"gun", "finishes": [rows to take off], "off": [attachments to take off], "fit": [attachments to fit]}] for the
    guns that aren't how the game keeps them."""
    db, reward = gamedata.item_db(), armory.reward_kits()
    _, _, weapons, main, pg = armory._ctx(save, who)
    factory = lambda r: "_regular_" in (db.get(r["item"]) or {}).get("n", "")
    keep_first = lambda r: (not r["eq"], not factory(r), "game" not in ((db.get(r["item"]) or {}).get("tg") or ()), r["guid"])
    out = []
    for gun in weapons:                                      # a mission's loaned guns too: the old edit reached those
        kits = armory._children(main, pg, gun["guid"])
        spare = sorted((k for k in kits if not k["eq"] and not (db.get(k["item"]) or {}).get("b")),
                       key=lambda k: (k["item"] in reward, -k["guid"]))             # the ones added last go first
        finishes = spare[:max(len(kits) - armory.finishes_most(gun["item"]), 0)]
        off, fit = [], []
        for kit in kits:
            if kit in finishes:
                continue                                     # its attachments go with it
            slots: dict[int, list[dict]] = {}
            for r in sorted(armory._children(main, pg, kit["guid"]), key=keep_first):
                slots.setdefault(r["slot"], []).append(r)
            extra = [r for rs in slots.values() for r in rs[SLOT_MOST:] if not r["eq"]]
            left = {s: [r for r in rs if r not in extra] for s, rs in slots.items()}
            while sum(len(rs) for rs in left.values()) > PARTS_MOST:
                s = max((s for s, rs in left.items() if len(rs) > 1 and not rs[-1]["eq"]), key=lambda s: len(left[s]), default=None)
                if s is None:
                    break
                extra.append(left[s].pop())
            off += extra
            fit += [rs[0] for rs in left.values() if rs and not any(r["eq"] for r in rs)]
        if finishes or off or fit:
            out.append({"gun": gun["item"], "finishes": finishes, "off": off, "fit": fit})
    return out


def overloaded(save: Jsav, who: str) -> list[dict]:
    """crowded_guns, when it is worth a repair: there is something to take off, or many slots have nothing fitted. (One
    such slot is in saves that play fine.)"""
    todo = crowded_guns(save, who)
    return todo if any(g["off"] or g["finishes"] for g in todo) or sum(len(g["fit"]) for g in todo) > 3 else []


def thin_out_guns(save: Jsav, who: str) -> tuple[int, int, int]:
    """Put them right. Returns (finishes taken off, attachments taken off, attachments fitted)."""
    todo = crowded_guns(save, who)
    i = rows.inventory_index(save, who)
    finishes, off, fit = ([r for g in todo for r in g[k]] for k in ("finishes", "off", "fit"))
    for r in fit:
        _set_fitted(save, i, r["row"])
    _take_out(save, i, [], finishes + off)
    gone = {k["item"] for k in finishes} - {r["item"] for r in rows.rows_of(save, i, armory.MAIN)}
    armory.drop_awards(save, who, gone)
    held = {r["item"] for w in WHO for r in rows.rows_of(save, rows.inventory_index(save, w), armory.MAIN)}
    _lower_marks(save, gone - held)                          # a finish nobody has isn't marked owned either
    return len(finishes), len(off), len(fit)


def _take_out(save: Jsav, i: int, guns: list[dict], main_rows: list[dict]) -> None:
    """Take guns and main-list rows (finishes, attachments) out whole: with everything under them, and the ParentGuids
    entries that leaves empty."""
    main, pg = rows.rows_of(save, i, armory.MAIN), column(rows._inv(save, i), "ParentGuids")
    guids, gone = [r["guid"] for r in guns + main_rows], {r["row"] for r in main_rows}
    for g in guids:                                          # it grows: a gun's finishes come in, then their attachments
        for r in armory._children(main, pg, g):
            gone.add(r["row"])
            guids.append(r["guid"])
    rows.remove_rows(save, i, armory.WEAPONS, {r["row"] for r in guns})
    rows.remove_rows(save, i, armory.MAIN, gone)
    for g in guids:
        parent = rows.parent_index(save, i, g)
        if parent is not None:
            rows.drop_parent_if_unused(save, i, parent)


def longarms(save: Jsav) -> list[dict]:
    """The weapons rows of the longarms Jason doesn't carry, while Gear Up still has to sell him one and he has so many
    that the shop may have none left."""
    wait = {h for m in story.unfinished(save) for h in m.guns}
    i = rows.inventory_index(save, "jason")
    mine = [r for r in rows.rows_of(save, i, armory.WEAPONS) if r["item"] in wait]
    if len(mine) < LONGARMS_MANY:
        return []
    carried = column(rows._list(save, i, armory.WEAPONS), armory.LOCATIONS)
    return [r for r in mine if not carried[r["row"]]]


def take_back_longarms(save: Jsav) -> list[int]:
    guns = longarms(save)
    _take_out(save, rows.inventory_index(save, "jason"), guns, [])
    return [g["item"] for g in guns]


def clothes_back(save: Jsav, who: str) -> dict[int, str]:
    """{garment: the unfinished mission that still has to give it, or STORES} for the ones that should come out."""
    early, shopping = story.early(save, who), bool(story.shopping_ahead(save))
    if not early and not shopping:
        return {}
    db, mine = gamedata.item_db(), rows.rows_of(save, rows.inventory_index(save, who), WARDROBE)
    closet = Counter(r["parent"] for r in mine).most_common(1)[0][0] if mine else -1    # a bought garment is a row right in it
    stay = {h for _, _, rec in outfits.saved(save, who) for h, _ in outfits.kits(rec)} \
        | {r["item"] for r in mine if r["eq"] or r["parent"] != closet}
    own = [h for h in dict.fromkeys(r["item"] for r in mine) if h not in stay]
    bought = [h for h in own if h not in early and _from_a_store(db.get(h) or {}, who)] if shopping else []
    return {**{h: early[h] for h in own if h in early}, **dict.fromkeys(bought if len(bought) >= STORE_CLOTHES_MANY else (), STORES)}


def _from_a_store(e: dict, who: str) -> bool:
    return e.get("k") == "clothing" and story.LETTER[who] in e.get("c", "") and "story" not in (e.get("tg") or ()) \
        and int(e["s"], 16) != VEST_SLOT


def take_back_clothes(save: Jsav, who: str) -> dict[int, str]:
    gone = clothes_back(save, who)
    i = rows.inventory_index(save, who)
    rows.remove_rows(save, i, WARDROBE, {r["row"] for r in rows.rows_of(save, i, WARDROBE) if r["item"] in gone})
    # Bird in the Hand's garments also carry a "handed out" mark in the unlock lists, which follows the mission exactly in
    # every game-written save: with the garment gone it goes back to 0 too
    marked = {h for h, title in gone.items() if title == "Bird in the Hand"}
    others = {r["item"] for w in WHO for r in rows.rows_of(save, rows.inventory_index(save, w), WARDROBE)}
    _lower_marks(save, marked - others)
    return gone


def _lower_marks(save: Jsav, items: set[int]) -> None:
    k_ids = rows.field_key(armory.UNLOCK_IDS)
    for blk in save.code:
        p = blk.payload
        if not items or not isinstance(p, rawjson.Obj) or not p.has(k_ids):
            continue
        states = raw_column(p, armory.UNLOCK_STATES)
        for j, h in enumerate(column(p, armory.UNLOCK_IDS)):
            if int(h) & 0xFFFFFFFF in items and int(states[j]) & 15:
                states[j] = rawjson.number(int(states[j]) & ~15)
                blk.touch()
