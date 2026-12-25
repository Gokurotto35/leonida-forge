"""Properties: which a save owns, and giving one (EXPERIMENTAL: nobody has tested a given property on a PS5 yet).

WHAT IS WRITTEN (Save Garage's garage.py notes, from every save that holds each property; none of the owner's saves
shows a purchase, so this rests on theirs; the property table, garagedata PROPERTIES, is read as data):
  * main list, Lucia's inventory (it holds every property and car of both characters): the property item at
    slotid_property under property_storage; each of its garage containers under it (slotid_garage_container, or
    slotid_garage_container_ambient); each container's garage_0N at slotid_garage; quantity 1, not equipped; GUIDs
    consecutive at the offsets every save holding the property shows (property g, container g+1, garage g+2, ...);
  * ParentGuids: the property and each container (a garage gets one only once a car is parked in it);
  * the unlock lists: the property at the state the game gives it once owned (15 mostly; the stockyard 14);
  * stats: propertiesowned + 1 for the kinds the game counts (garages, edition and unavailable garages);
  * the checking ledger, for a garage Vice City Real Estate sells: the purchase entry the game writes, for $0 here
    (nothing is paid), the oldest entry dropped when the list holds 100.
Impound lots are never given. Given only one by one, with experimental, and never offered on the page: homes and other
places of the story, which on a player's PS5 all showed as the current home and stopped the hotel's valet (Save Garage's
GitHub issue #544); garages a mission gives, because it isn't known what the mission does when you have its garage already;
garages that come with GTA+ or a special edition; and the garage the game doesn't have (cars.NOT_IN_GAME).
"""

from __future__ import annotations

from collections import Counter

from . import catalog, gamedata, rawjson, rows, stats
from .armory import _unlock_state
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .joaat import joaat
from .moneyedit import K_BALANCE, K_ENTRY, K_OWNER, LEDGER_BLOCK, LEDGER_CHECKING
from .tables import column, field

M32 = 0xFFFFFFFF
MAIN = 1
S_PROPERTY = joaat("slotid_property")
LEDGER_LISTS = ("$0x92a8e532", LEDGER_CHECKING, "$0xf4a14422")
LEDGER_CAP = 100
LUCIA = 0xC0000002
REAL_ESTATE, REAL_ESTATE_X706 = 0xBDE010D8, 6980245290434382473     # "Vice City Real Estate" and its fixed value
OWNED_STAT = joaat("propertiesowned")
STORY_KINDS = ("safehouse", "story", "unavailable")
NAMES = {0x5C9C70E7: "Y Hotel"}                      # by Save Garage's notes; the tables have no label for it


class PropertyError(Exception):
    pass


def table() -> dict[int, dict]:
    keys = ("id", "kind", "name", "label", "storage", "containers", "layout", "section", "state", "counted", "sold",
            "storyGiven")
    return {p[0]: dict(zip(keys, p)) for p in gamedata.tables("garagedata").get("PROPERTIES", ())}


def label(p: dict) -> str:
    """The property's name, from the table or from the item names; "Unnamed garage (4b6dc92f)" for the few that have none."""
    name = NAMES.get(p["id"]) or p.get("label") or catalog.get().item(p["id"])
    if not name.startswith(("0x", "property_")):
        return name
    kind = p["kind"] if p["kind"] in ("garage", "safehouse", "impound") else "property"
    return "Unnamed %s (%08x)" % (kind, p["id"])


def owned(save: Jsav) -> set[int]:
    from .cars import _cars_inv
    i = _cars_inv(save)
    return {r["item"] for r in rows.rows_of(save, i, MAIN) if r["slot"] == S_PROPERTY}


def choices(save: Jsav) -> list[dict]:
    """The properties a save doesn't own. "experimental": not one the game sells, and "why" says what it is instead."""
    from .cars import NOT_IN_GAME
    have = owned(save)
    out = []
    for pid, p in sorted(table().items(), key=lambda x: (x[1]["kind"], label(x[1]))):
        if pid in have or p["kind"] == "impound":
            continue
        gone, home, paid = pid in NOT_IN_GAME, p["kind"] in STORY_KINDS, p["kind"] == "edition"
        normal = p["kind"] == "garage" and p["sold"] and not gone
        out.append({"id": pid, "label": label(p), "kind": p["kind"], "sold": p["sold"], "storyGiven": p["storyGiven"],
                    "experimental": not normal, "why": None if normal else "the game has no such garage" if gone else
                    "part of the story: having it early breaks the map" if home else
                    "it comes with GTA+ or a special edition" if paid else "a mission gives it"})
    return out


def _add_ledger_entry(save: Jsav) -> dict | str:
    try:
        blk = save.block(LEDGER_BLOCK, "script")
    except KeyError:
        return "skipped: no ledger"
    node = blk.tree
    for k in ("$0x24d043f2", "$0x6296c122", "$0x45a134ec"):
        node = node.get(k)
    checking = node.get(LEDGER_CHECKING)
    real = [e for e in checking if int(e.get(K_OWNER)) in (LUCIA, LUCIA + 1)]
    if not real:
        return "skipped: the ledger has no entry yet"
    last = max(real, key=lambda e: int(e.get(K_ENTRY)))
    next_id = max(int(e.get(K_ENTRY)) for L in LEDGER_LISTS for e in (node.get(L) or []) if isinstance(e, rawjson.Obj)) + 1
    entry = rawjson.loads(('{"$0x9d8e7980":%d,"$0x6d0bd92f":%d,"$0xf0e40798":{"$data":"0x00000000"},'
                           '"$0x37f7ebed":{"$data":"0x00000000"},"$0xd876c338":{"$data":"0x%08x"},"$0xcfcdc72c":0,'
                           '"$0x706a1287":%d,"$0xa662d8be":0,"$0x818f6f6d":%d}') % (
        next_id, LUCIA, REAL_ESTATE, REAL_ESTATE_X706, int(last.get(K_BALANCE))))
    dropped = None
    if len(checking) + 1 > LEDGER_CAP:
        dropped = int(checking[0].get(K_ENTRY))
        del checking[0]
    checking.append(entry)
    blk.touch()
    return {"entry": next_id, "amount": 0, "balance": int(last.get(K_BALANCE)), "dropped": dropped}


def give(save: Jsav, pid: int, experimental: bool = False, ledger: bool = True) -> dict:
    p = table().get(pid)
    if p is None:
        raise PropertyError("unknown property 0x%08x" % pid)
    if pid in owned(save):
        raise PropertyError("%s is owned already" % label(p))
    if p["kind"] == "impound":
        raise PropertyError("impound lots aren't given")
    c = [x for x in choices(save) if x["id"] == pid][0]
    if c["experimental"] and not experimental:
        raise PropertyError("%s: %s; experimental only" % (label(p), c["why"]))
    from .cars import _cars_inv
    i = _cars_inv(save)
    main = rows.rows_of(save, i, MAIN)
    store = [r for r in main if r["item"] == p["storage"]]
    if len(store) != 1:
        raise PropertyError("the save's property storage isn't where it should be")
    size = 1 + max([x[2] for x in p["containers"]] + [x[4] for x in p["containers"] if x[4] is not None] + [0])
    guids = rows.GuidCounter(save, step=1)
    block = [guids.next() for _ in range(size)]
    if any(b - a != 1 for a, b in zip(block, block[1:])):
        raise PropertyError("no room for %d consecutive GUIDs" % size)
    sp = rows.parent_index(save, i, store[0]["guid"], add=True)
    rows.insert_row(save, i, MAIN, pid, S_PROPERTY, sp, block[0])
    prop_idx = rows.parent_index(save, i, block[0], add=True)
    for cont, cslot, coff, gitem, goff in p["containers"]:
        rows.insert_row(save, i, MAIN, cont, cslot, prop_idx, block[coff])
        if gitem is not None:
            cidx = rows.parent_index(save, i, block[coff], add=True)
            rows.insert_row(save, i, MAIN, gitem, joaat("slotid_garage"), cidx, block[goff])
    unlocked = _unlock_state(save, pid, int(p["state"])) if p["state"] is not None else False
    counted = False
    if p["counted"]:
        for s in stats.all_stats(save):
            if s.base == OWNED_STAT and s.qualifier == 0:
                stats.set_value(save, s, int(s.value) + 1)
                counted = True
                break
    led = _add_ledger_entry(save) if p["sold"] and ledger else None
    return {"property": label(p), "kind": p["kind"], "rows": 1 + sum(1 + (x[3] is not None) for x in p["containers"]),
            "unlock": p["state"] if unlocked else None, "counted": counted, "ledger": led}
