"""Add guns a character doesn't have, and kits (finishes) to guns they do.

WHAT THE GAME WRITES (the owner's saves; slot 8 -> 9: Jason bought the Wortham W-10's standard kit, 11 Dec 2026):
  * Buying a gun's standard kit: one main-list row weaponkit_<gun>_001 under the gun's weapons-list row, at the gun's
    kit slot, quantity 1, EQUIPPED, and the kit the gun had equipped (Tyrone's W-10) loses the mark; under the new kit,
    one row per factory part (weaponmod_<gun>_<part>_regular_01) at its slot, quantity 1, equipped; the new kit gets a
    ParentGuids entry. Nothing else: no unlock state changed (standard kits stay 14 whether owned or not; the story kit
    was 15), and the compendium never lists standard kits (93 weapon entries: guns and variant kits only).
    Save Garage's factory recipe for the W-10 (itemcatalog GUNS) is the same 7 parts at the same slots.
  * A stored gun (every gun the character doesn't carry, in its weapons list under the weapon container at
    slotid_owned_weapons_0): quantity 1, not equipped, DamageModes 0, AttachPoints 0xffffffff, $0x73d707b5 0,
    Locations 0, SourceLocations = the character's InventoryId, IsFavourite true, $0x0882cd47 true, $0x590ad213 false
    (every stored row of the owner's saves; Save Garage found the same in 15 saves). A carried gun has the InventoryId
    in Locations and an attach point instead: the game decides that when the player takes it from the car's trunk,
    which is where a new stored gun is found (Save Garage, PS5-tested).
  * OwnedWeaponsHistory ($0x62edb0ef): every owned gun's hash once, sorted, as {"$data": "0x..."}.
  * Compendium (block dbf71c51, type 5): a gun not discovered yet goes in with flag 1, and the counters studied.weapons
    and studied.<8dc8c123> (standard issue, not the melee variants or the homing RPG) go up by one; the 100% line,
    totalprogressmade.weaponsdiscovered, is min(standard, 50) / 50 * 100 (Save Garage's compendium notes, 15 saves).
  * A finish/variant kit (not a standard kit) is owned with unlock state 15 (Save Garage, PS5-confirmed: the weapon
    locker equips it) and is a compendium entry; written equipped, as the PS5 tests found a reward kit shows only then.

RECIPES, best first: the factory kit and parts the game wrote in one of the owner's saves; Save Garage's itemcatalog
GUNS (from the game's item database and game-written saves). Read as data, never imported.
"""

from __future__ import annotations

import copy
import struct
from collections import Counter
from dataclasses import dataclass

from . import gamedata, rawjson, rows, stats, story
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .joaat import joaat
from .tables import column, field, raw_column

M32 = 0xFFFFFFFF
MAIN, WEAPONS = 1, 3
S_OWNED = joaat("slotid_owned_weapons_0")
K_HISTORY = "$0x62edb0ef"
K_INV_ID = "$0x3e226822"
(DAMAGE, ATTACH, X73, LOCATIONS, SOURCES, FAVOURITE, X08, X59) = (
    "$0x4b22373a", "$0xc0251e62", "$0x73d707b5", "$0xce559722", "$0x37cd3fc1", "$0xc84eb3e9", "$0x0882cd47", "$0x590ad213")
COMPENDIUM, K_DISC, WEAPON_TYPE = 0xDBF71C51, "$0x1b02caf4", 5
STUDIED, STD_QUAL, WEAPONS_QUAL = joaat("studied"), 0x8DC8C123, joaat("weapons")
PROGRESS, DISCOVERED_QUAL = joaat("totalprogressmade"), joaat("weaponsdiscovered")
NOT_STANDARD = {joaat(n) for n in ("weaponspec_melee_bat_metal", "weaponspec_melee_knife_diver", "weaponspec_melee_knife_edc",
                                   "weaponspec_melee_knife_fixed", "weaponspec_rpg_homing_default")}
UNLOCK_IDS, UNLOCK_STATES = "UnlockItemHashArray", "UnlockItemPackedDataArray"
OWNED_VARIANT = 15
# The most finishes the game itself keeps on a gun: 3, and more on ten guns (Save Garage's engine/items.py, from the saves
# of several players; a gun given more was among the edits a game crashed after).
FINISHES_MOST = 3
MORE_FINISHES = {0x298D4E30: 8, 0x63701876: 6, 0x241C85A2: 6, 0x5875B5DC: 7, 0x5DD5E66D: 5, 0x362C337E: 4, 0xB0942FB7: 4,
                 0x13A8DC79: 4, 0xF238661C: 4, 0x817F229B: 4}


class ArmoryError(Exception):
    pass


@dataclass
class Recipe:
    gun: int
    kit: int
    kit_slot: int
    parts: tuple            # ((item, slot), ...)
    source: str
    trusted: bool = True    # from a game-written save (yours, or Save Garage's), not one only an editor wrote
    thrown: bool = False    # a thrown weapon: carried at slotid_unowned_weapons_0, with an ammo row


def _h(x) -> int:
    return int(x, 16) if isinstance(x, str) else int(x) & M32


# ------------------------------------------------------------------------------------------------ names
def gun_names() -> dict[int, dict]:
    return {h: e for h, e in gamedata.item_db().items() if e.get("k") == "weapon"}


def find_gun(text: str) -> int:
    t = text.strip().lower()
    guns = gun_names()
    for h, e in guns.items():
        if t in ((e.get("t") or "").lower(), (e.get("n") or "").lower(), "%08x" % h, "0x%08x" % h):
            return h
    hits = [h for h, e in guns.items() if t in (e.get("t") or "").lower()]
    if len(hits) == 1:
        return hits[0]
    raise ArmoryError("no single gun matches %r%s" % (text, (": " + ", ".join(sorted(guns[h].get("t") or "?" for h in hits)))
                                                       if hits else ""))


def label(h: int) -> str:
    e = gamedata.item_db().get(h & M32) or {}
    return e.get("t") or e.get("n") or "0x%08x" % (h & M32)


# ------------------------------------------------------------------------------------------------ the character's rows
def _ctx(save: Jsav, who: str):
    i = rows.inventory_index(save, who)
    inv = field(save.block(INVENTORY_BLOCK).payload, "Inventories")[i]
    weap = rows.rows_of(save, i, WEAPONS)
    main = rows.rows_of(save, i, MAIN)
    pg = column(inv, "ParentGuids")
    return i, inv, weap, main, pg


def _children(main, pg, guid):
    return [r for r in main if r["parent"] >= 0 and pg[r["parent"]] & rows.M64 == guid]


def owned_guns(save: Jsav, who: str) -> dict[int, dict]:
    """gun hash -> its weapons-list row (the stored or carried one)."""
    _, _, weap, _, _ = _ctx(save, who)
    return {r["item"]: r for r in weap if r["slot"] == S_OWNED}


def finishes_most(gun: int) -> int:
    return MORE_FINISHES.get(gun, FINISHES_MOST)


def finishes_on(save: Jsav, who: str, gun: int) -> list[dict]:
    """The rows of the finishes a character's gun has."""
    _, _, _, main, pg = _ctx(save, who)
    g = owned_guns(save, who).get(gun)
    return [r for r in _children(main, pg, g["guid"]) if (gamedata.item_db().get(r["item"]) or {}).get("k") == "weapon_kit"] if g else []


def _room_for_a_finish(save: Jsav, who: str, gun: int) -> None:
    if len(finishes_on(save, who, gun)) >= finishes_most(gun):
        raise ArmoryError("The game never keeps more than %d finishes on the %s, and %s's has that many."
                          % (finishes_most(gun), label(gun), who.title()))


def held_guns(save: Jsav, who: str) -> set[int]:
    """Every gun with a row in the character's weapons list: owned ones, thrown weapons and a mission's loaned guns
    (slot 0xb0d77466). The game can hold a loaned and an owned row of one gun (Lucia's KZ-59), but Save Garage's
    PS5-tested adds never made such a pair, so add_gun leaves a gun alone while any row of it is there."""
    return {r["item"] for r in _ctx(save, who)[2]}


# ------------------------------------------------------------------------------------------------ recipes
def recipes(donors=()) -> dict[int, Recipe]:
    out: dict[int, Recipe] = {}
    db = gamedata.item_db()
    for gun, r in gamedata.tables("itemcatalog").get("GUNS", {}).items():
        if r.get("kit") or r.get("u"):
            src = r.get("src")
            out[_h(gun)] = Recipe(_h(gun), _h(r["kit"]) if r.get("kit") else 0, _h(r["ks"]) if r.get("ks") else 0,
                                  tuple((_h(a), _h(b)) for a, b in r["p"]),
                                  {"gundata": "Save Garage's PS5-verified recipe", "game": "recipe from game-written saves",
                                   "editor": "recipe seen only in editor-made saves (experimental)"}.get(src, str(src)),
                                  # trusted: the recipe and its kit both seen in game-written saves (a kit tagged
                                  # only 'edited' was written by another editor; Save Garage found guns given a kit
                                  # that isn't the game's own shop shape missing on a PS5)
                                  src in ("gundata", "game") and (not r.get("kit") or "game" in
                                  (db.get(_h(r["kit"])) or {}).get("tg", ())), bool(r.get("u")))
    # where Save Garage's own recipe tables give a gun another kit (or none: the speargun), neither shape is confirmed
    # on a PS5 for that gun, so ours is experimental (a recipe from the owner's own saves below is the game's, and wins)
    other: dict[int, int | None] = {}
    for module, names in (("gundata", ("RECIPES", "EXPERIMENTAL_RECIPES")), ("gamekits", ("RECIPES",)),
                          ("gunvariants", ("RECIPES",))):
        a = gamedata.tables(module)
        for n in names:
            for spec, r in (a.get(n) or {}).items():
                k = r[0] if r else None
                other[joaat(spec)] = (k & M32 if isinstance(k, int) else joaat(k)) if k else None
    for g, r in out.items():
        if g in other and (other[g] or 0) != (r.kit or 0) and r.trusted:
            r.trusted = False
            r.source += "; Save Garage writes it %s (experimental until a PS5 test)" % (
                "with no kit" if other[g] is None else "with another kit")
    for d in donors:                         # the game's own rows win
        for who in ("lucia", "jason"):
            try:
                i, inv, weap, main, pg = _ctx(d, who)
            except rows.RowError:
                continue
            for w in weap:
                for k in _children(main, pg, w["guid"]):
                    e = db.get(k["item"]) or {}
                    if e.get("k") != "weapon_kit" or not e.get("b"):
                        continue
                    parts = tuple(sorted((p["item"], p["slot"]) for p in _children(main, pg, k["guid"])
                                         if (db.get(p["item"]) or {}).get("n", "").endswith("_regular_01")))
                    full = out.get(w["item"])
                    # take it only when it is the whole factory set (bought parts replace a regular one's mark, not its row)
                    if full is None or set(full.parts) <= set(parts):
                        out[w["item"]] = Recipe(w["item"], k["item"], k["slot"], parts, "the game's own rows in your save")
    return out


# ------------------------------------------------------------------------------------------------ edits
def _container_parent(weap) -> int:
    ps = Counter(r["parent"] for r in weap if r["slot"] == S_OWNED)
    if not ps:
        raise ArmoryError("no weapon container")
    return ps.most_common(1)[0][0]


def _add_kit_rows(save, i, gun_guid, recipe_kit, kit_slot, parts, guids, equip=True):
    gidx = rows.parent_index(save, i, gun_guid, add=True)
    kg = guids.next()
    rows.insert_row(save, i, MAIN, recipe_kit, kit_slot, gidx, kg, 1, equip)
    if parts:
        kidx = rows.parent_index(save, i, kg, add=True)
        for item, slot in parts:
            rows.insert_row(save, i, MAIN, item, slot, kidx, guids.next(), 1, True)
    return kg


def _unequip(save, i, row_index):
    lst = rows._list(save, i, MAIN)
    data = column  # noqa
    for key, val in lst:
        if key == rows.field_key("EquippedFlags"):
            d = val.get("$data") if isinstance(val, rawjson.Obj) else val
            d[row_index] = False
    save.block(INVENTORY_BLOCK).touch()


def _history_add(inv, gun: int) -> bool:
    h = inv.get(K_HISTORY)
    if h is None:
        raise ArmoryError("no OwnedWeaponsHistory")
    vals = [int(e.get("$data"), 16) for e in h]
    if gun in vals:
        return False
    new = copy.deepcopy(h[0])
    new[new.index_of("$data")] = ("$data", "0x%08x" % gun)
    pos = sum(1 for v in vals if v < gun)
    h.insert(pos, new)
    return True


def _compendium_add(save: Jsav, hashes: list[int]) -> list[int]:
    """Add the missing entries to the compendium's weapons, flag 1, and keep its counters in step."""
    blk = save.block(COMPENDIUM)
    lst = field(blk.payload, K_DISC)
    entry = [e for e in lst if int(e[0][1]) == WEAPON_TYPE]
    if not entry:
        raise ArmoryError("no weapons page in the compendium")
    e = entry[0]
    names_obj, flags_obj = e[1][1], e[2][1]
    names, flags = names_obj.get("$data"), flags_obj.get("$data")
    have = {int(x) & M32 for x in names}
    added = [h for h in hashes if h not in have]
    for h in added:
        names.append(rawjson.number(h))
        flags.append(rawjson.number(1))
    if added:
        blk.touch()
        st = {(s.base, s.qualifier): s for s in stats.all_stats(save)}
        # studied.weapons: the standard guns plus every kit; the melee variants and the homing RPG count in neither
        n_std = sum(1 for h in added if h in gun_names() and h not in NOT_STANDARD)
        n_all = n_std + sum(1 for h in added if h not in gun_names())
        w = st.get((STUDIED, WEAPONS_QUAL))
        if w:
            stats.set_value(save, w, int(w.value) + n_all)
        s = st.get((STUDIED, STD_QUAL))
        if s and n_std:
            std = int(s.value) + n_std
            stats.set_value(save, s, std)
            p = st.get((PROGRESS, DISCOVERED_QUAL))
            if p:
                pct = struct.unpack("<f", struct.pack("<f", min(std, 50) / 50))[0] * 100
                stats.set_value(save, p, float(pct))
    return added


def _unlock_state(save: Jsav, item: int, state: int) -> bool:
    k_ids, k_states = rows.field_key(UNLOCK_IDS), rows.field_key(UNLOCK_STATES)
    for blk in save.code:
        p = blk.payload
        if not isinstance(p, rawjson.Obj) or not p.has(k_ids):
            continue
        ids = [int(x) & M32 for x in column(p, UNLOCK_IDS)]
        if item in ids:
            st = raw_column(p, UNLOCK_STATES)
            j = ids.index(item)
            if int(st[j]) != state:
                st[j] = rawjson.number(state)
                blk.touch()
            return True
    return False


def add_gun(save: Jsav, who: str, gun: int, donors=(), experimental: bool = False) -> dict:
    """Give a character a gun they don't have: stored (found in the car's trunk), with its standard kit and parts."""
    i, inv, weap, main, pg = _ctx(save, who)
    if gun in held_guns(save, who):
        raise ArmoryError("%s already has the %s" % (who.title(), label(gun)))
    mission = story.held_back(save, who).get(gun)
    if mission:
        raise ArmoryError("%s: %s still has to sell Jason a longarm. With every one owned there is nothing left to buy, and the "
                          "mission gets stuck. Finish it first." % (label(gun), mission))
    rec = recipes(donors).get(gun)
    if rec is None:
        raise ArmoryError("%s: no recipe (its standard kit and factory parts aren't known)" % label(gun))
    if not rec.trusted and not experimental:
        raise ArmoryError("%s: %s; add --experimental to write it anyway" % (label(gun), rec.source))
    if rec.thrown:
        return _add_thrown(save, who, gun, rec, donors)
    guids = rows.GuidCounter(save, step=1)
    gguid = guids.next()
    inv_id = int(field(inv, "InventoryId")) & M32
    extra = {DAMAGE: 0, ATTACH: M32, X73: 0, LOCATIONS: 0, SOURCES: inv_id, FAVOURITE: True, X08: True, X59: False}
    rows.insert_row(save, i, WEAPONS, gun, S_OWNED, _container_parent(weap), gguid, 1, False, extra)
    _add_kit_rows(save, i, gguid, rec.kit, rec.kit_slot, rec.parts, guids)
    hist = _history_add(inv, gun)
    save.block(INVENTORY_BLOCK).touch()
    comp = _compendium_add(save, [gun])
    return {"who": who, "gun": label(gun), "kit": label(rec.kit), "parts": len(rec.parts), "recipe": rec.source,
            "history": hist, "compendium": bool(comp), "where": "the car's trunk"}


S_UNOWNED = joaat("slotid_unowned_weapons_0")


def _thrown_columns(gun: int, donors=()) -> tuple[int, int]:
    """(DamageModes, $0x73d707b5) of a thrown weapon: the values a game-written row of it holds in the owner's saves
    (Jason's frag grenade 705205678, sticky bomb 3401008213, in every save), else Save Garage's table, else 0, 0."""
    for d in donors:
        for who in ("lucia", "jason"):
            try:
                i = rows.inventory_index(d, who)
            except rows.RowError:
                continue
            lst = rows._list(d, i, WEAPONS)
            for r in rows.rows_of(d, i, WEAPONS):
                if r["item"] == gun and r["slot"] == S_UNOWNED:
                    return int(raw_column(lst, DAMAGE)[r["row"]]), int(raw_column(lst, X73)[r["row"]])
    for spec, v in gamedata.tables("gundata").get("THROWN_COLUMNS", {}).items():
        if joaat(spec) == gun:
            return v[0] & M32, v[1] & M32
    return 0, 0


def _add_thrown(save: Jsav, who: str, gun: int, rec: "Recipe", donors=()) -> dict:
    """A thrown weapon the way the game holds one: a weapons-list row at slotid_unowned_weapons_0, carried (Locations
    = the InventoryId, SourceLocations 0), with its DamageModes, and its ammo row in the main list under the
    character (the parent and slot the character's other ammo rows have). Not in OwnedWeaponsHistory (the game
    leaves thrown weapons out). So it is in the weapon wheel, not the trunk."""
    i, inv, weap, main, pg = _ctx(save, who)
    ammo_item, amount = None, 0
    g = gamedata.tables("itemcatalog").get("GUNS", {}).get("%08x" % gun) or {}
    if g.get("ammo"):
        ammo_item, amount = _h(g["ammo"][0]), int(g["ammo"][1])
    db = gamedata.item_db()
    ammo_rows = [r for r in main if (db.get(r["item"]) or {}).get("k") == "ammo" or r["slot"] == AMMO_SLOT]
    guids = rows.GuidCounter(save, step=1)
    inv_id = int(field(inv, "InventoryId")) & M32
    damage, x73 = _thrown_columns(gun, donors)
    extra = {DAMAGE: damage, ATTACH: M32, X73: x73, LOCATIONS: inv_id, SOURCES: 0, FAVOURITE: True, X08: True, X59: False}
    rows.insert_row(save, i, WEAPONS, gun, S_UNOWNED, _container_parent(weap), guids.next(), 1, False, extra)
    added_ammo = False
    if ammo_item and not any(r["item"] == ammo_item for r in main):
        if not ammo_rows:
            raise ArmoryError("no ammo row to place the %s's ammo beside" % label(gun))
        parent = Counter(r["parent"] for r in ammo_rows).most_common(1)[0][0]
        rows.insert_row(save, i, MAIN, ammo_item, AMMO_SLOT, parent, guids.next(), amount, False)
        added_ammo = True
    save.block(INVENTORY_BLOCK).touch()
    comp = _compendium_add(save, [gun])
    return {"who": who, "gun": label(gun), "kit": "-", "parts": 0, "recipe": rec.source, "history": False,
            "compendium": bool(comp), "ammo": amount if added_ammo else 0, "where": "the weapon wheel"}


AMMO_SLOT = 0xB0117842                     # the slot every ammo row has in the owner's saves


def add_kit(save: Jsav, who: str, gun: int, kit: int, donors=(), equip: bool = True) -> dict:
    """Give a gun the character has another kit: its standard kit (with the factory parts) the way the shop does, or
    a finish/variant kit (unlock state 15, compendium). Equipped, the old kit unequipped, as the game writes it."""
    if kit in reward_kits() and reward_kits()[kit]["gun"] == gun:
        log = add_reward_kit(save, who, kit, donors)       # a reward or ex-con kit: equipped, with its award id
        return {"who": who, "gun": log["gun"], "kit": log["kit"], "standard": False, "parts": 0, "equipped": True,
                "unlock_15": log["unlock_15"], "compendium": log["compendium"], "reward": True,
                "ps5_tested": log["ps5_tested"]}
    i, inv, weap, main, pg = _ctx(save, who)
    owned = owned_guns(save, who)
    if gun not in owned:
        raise ArmoryError("%s doesn't have the %s (add the gun first)" % (who.title(), label(gun)))
    e = gamedata.item_db().get(kit) or {}
    if e.get("k") != "weapon_kit" or "%08x" % gun not in (e.get("g") or []):
        raise ArmoryError("%s isn't a kit of the %s" % (label(kit), label(gun)))
    g = owned[gun]
    kits = [r for r in _children(main, pg, g["guid"]) if (gamedata.item_db().get(r["item"]) or {}).get("k") == "weapon_kit"]
    if kit in {r["item"] for r in kits}:
        raise ArmoryError("the %s already has %s" % (label(gun), label(kit)))
    _room_for_a_finish(save, who, gun)
    base = bool(e.get("b"))
    rec = recipes(donors).get(gun)
    parts = rec.parts if base and rec and rec.kit == kit else ()
    slot = _h(e["s"]) if e.get("s") else (kits[0]["slot"] if kits else None)
    if slot is None:
        raise ArmoryError("the kit's slot isn't known")
    if equip:
        for r in kits:
            if r["eq"]:
                _unequip(save, i, r["row"])
    guids = rows.GuidCounter(save, step=1)
    _add_kit_rows(save, i, g["guid"], kit, slot, parts, guids, equip)
    unlocked = comp = False
    if not base:
        unlocked = _unlock_state(save, kit, OWNED_VARIANT)
        comp = bool(_compendium_add(save, [kit]))
    return {"who": who, "gun": label(gun), "kit": label(kit), "standard": base, "parts": len(parts),
            "equipped": equip, "unlock_15": unlocked, "compendium": comp}


def kits_of(gun: int) -> list[tuple[int, dict]]:
    return sorted(((h, e) for h, e in gamedata.item_db().items()
                   if e.get("k") == "weapon_kit" and "%08x" % gun in (e.get("g") or [])),
                  key=lambda x: (not x[1].get("b"), x[1].get("t") or x[1].get("n") or ""))


# ------------------------------------------------------------------------------------------------ reward kits
K_AWARDS, K_AWARD_IDS, K_AWARD_COUNTS = "$0x767f4a33", "$0x1234eb01", "$0x1085b437"
# Save Garage's PS5 tests (vyriith, 7 Dec 2026): the Little Friend W-10 and Lyle's H&L .38 showed in the game written
# equipped (added unequipped, the gun stayed on its old kit and the reward one didn't show)
REWARD_PS5_TESTED = {0x555E2464, 0xB45B016E}     # the Little Friend W-10, Lyle's H&L .38


def reward_kits() -> dict[int, dict]:
    """The reward and ex-con kits the game's award catalogue names: kit -> {award, gun, slot}."""
    out = {}
    for k, v in gamedata.tables("weaponawards").get("AWARDS", {}).items():
        out[k & M32] = {"award": v[0] & M32, "gun": v[1] & M32, "slot": v[2] & M32}
    return out


def drop_awards(save: Jsav, who: str, kits: set[int]) -> int:
    """Take the award ids of reward kits back out of the character's AwardIds, with their counts. Returns how many."""
    ids = {r["award"] for k, r in reward_kits().items() if k in kits}
    aw = _ctx(save, who)[1].get(K_AWARDS)
    have, counts = (raw_column(aw, k) or [] for k in (K_AWARD_IDS, K_AWARD_COUNTS)) if isinstance(aw, rawjson.Obj) else ([], [])
    gone = [n for n, x in enumerate(have) if int(x) & M32 in ids]
    for n in reversed(gone):
        del have[n], counts[n]
    if gone:
        save.block(INVENTORY_BLOCK).touch()
    return len(gone)


def add_reward_kit(save: Jsav, who: str, kit: int, donors=()) -> dict:
    """A reward or ex-con finish the way a pickup holds it: the kit row under the gun, equipped (the gun's kit in use
    unequipped), unlock state 15, the compendium, and the award id in the character's AwardIds with its count 1.
    The gun must be there (gun-add first). Experimental except the two PS5-tested kits."""
    r = reward_kits().get(kit)
    if r is None:
        raise ArmoryError("0x%08x isn't a reward kit the award catalogue knows" % kit)
    if r["gun"] not in owned_guns(save, who):
        raise ArmoryError("%s doesn't have the %s (gun-add it first)" % (who.title(), label(r["gun"])))
    i, inv, weap, main, pg = _ctx(save, who)
    g = owned_guns(save, who)[r["gun"]]
    kits = [x for x in _children(main, pg, g["guid"]) if x["slot"] == r["slot"]]
    if kit in {x["item"] for x in kits}:
        raise ArmoryError("the %s already has %s" % (label(r["gun"]), label(kit)))
    _room_for_a_finish(save, who, r["gun"])
    for x in kits:
        if x["eq"]:
            _unequip(save, i, x["row"])
    guids = rows.GuidCounter(save, step=1)
    _add_kit_rows(save, i, g["guid"], kit, r["slot"], (), guids, True)
    unlocked = _unlock_state(save, kit, OWNED_VARIANT)
    comp = bool(_compendium_add(save, [kit]))
    aw = inv.get(K_AWARDS)
    ids, counts = aw.get(K_AWARD_IDS).get("$data"), aw.get(K_AWARD_COUNTS).get("$data")
    award_added = False
    if r["award"] not in {int(x) & M32 for x in ids}:
        ids.append(rawjson.number(r["award"]))
        counts.append(rawjson.number(1))
        award_added = True
    save.block(INVENTORY_BLOCK).touch()
    return {"who": who, "gun": label(r["gun"]), "kit": label(kit), "unlock_15": unlocked, "compendium": comp,
            "award": award_added, "ps5_tested": kit in REWARD_PS5_TESTED}
