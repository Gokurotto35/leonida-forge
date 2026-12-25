"""What each page shows, as plain data for the browser. Nothing here changes a save."""

from __future__ import annotations

import re
from functools import lru_cache

from .. import (armory, cars, catalog, gamedata, health, inventory, itemedit, limits, money, moneyedit, names, outfits,
                properties, repair, rows, stats, story, unlock, vehicles, wardrobe, weapons, world)
from ..joaat import key_of
from ..jsav import Jsav
from . import actions

WHO = ("lucia", "jason")
INTERNAL = re.compile(r"0x[0-9a-f]{8}|[a-z][a-z0-9]*(_[a-z0-9]+)+")      # a name from the game's code, not for people
PART_KIND = {
    "rcvr": "Receiver", "receiver": "Receiver", "frame": "Frame", "barrel": "Barrel", "mag": "Magazine", "bolt": "Bolt",
    "stock": "Stock", "sight": "Sights", "optic": "Optic", "scope": "Optic", "muzzle": "Muzzle", "pgrip": "Grip",
    "grip": "Grip", "hguard": "Handguard", "accs": "Accessory", "acc": "Accessory", "light": "Light", "laser": "Laser",
    "slide": "Slide", "trigger": "Trigger", "hammer": "Hammer", "charm": "Charm", "strap": "Strap", "camo": "Pattern",
    "cyl": "Cylinder", "cylinder": "Cylinder", "ub": "Underbarrel", "underbarrel": "Underbarrel", "fgrip": "Foregrip",
}


def item_name(h: int) -> str:
    name = catalog.get().item(h)
    lim = limits.for_item(h)
    return lim.label if lim and INTERNAL.fullmatch(name) else name


def _known(name: str) -> bool:
    return not INTERNAL.fullmatch(name)


# ------------------------------------------------------------------------------------------------ quick edits
def quick(save: Jsav) -> dict:
    """The one-click edits, each with what it would do to this save. `left` 0: already done. `wait`: not yet."""
    out = []

    def add(action, args, title, button, left, detail, wait=False):
        out.append({"action": action, "args": args, "title": title, "button": button, "left": left, "detail": detail, "wait": wait,
                    **actions.status(action)})

    back = [title for w in WHO for title in repair.clothes_back(save, w).values()]
    early, bought = [t for t in back if t != repair.STORES], back.count(repair.STORES)
    if back:
        gives, ahead = _and(sorted(set(early))), story.shopping_ahead(save)
        send = "%s %s you to buy some" % (_and(ahead), "send" if len(ahead) > 1 else "sends")
        rest = " What the two wear and their saved outfits stay. After that you can own every garment again."
        add("fix_clothes", {}, "Take back clothes the story still needs", "Take them back", len(back),
            "%s from %s. Players who owned them early got stuck in the mission. It gives them again when you get there."
            % (_n(len(early), "garment"), gives) if not bought else
            "%s from the stores. %s, and players who owned them all got stuck there.%s" % (_n(bought, "garment"), send, rest)
            if not early else
            "%s from %s, and %s from the stores. Players who owned them this early got stuck: %s, and %s.%s"
            % (_n(len(early), "garment"), gives, "{:,}".format(bought),
               "that mission gives you its own" if len(set(early)) == 1 else "those missions give you their own", send, rest))
    guns = repair.longarms(save)
    if guns:
        add("fix_longarms", {}, "Take back Jason's shotguns, rifles and launchers", "Take them back", len(guns),
            "%s. Gear Up sends him to buy one, and a player who owned them all had none left to buy. What he carries stays. After "
            "Gear Up you can add them again." % _n(len(guns), "gun"))
    full = [g for w in WHO for g in repair.overloaded(save, w)]
    if full:
        extra = {what: sum(len(g[k]) for g in full) for k, what in (("off", "attachment"), ("finishes", "finish"))}
        extra = {what: n for what, n in extra.items() if n}
        add("fix_guns", {}, "Take extra %s off their guns" % " and ".join(PLURAL[x] for x in extra) if extra
            else "Fit the loose attachments on their guns", "Fix them", len(full),
            "%s in a state the game never writes, which has crashed games. %s" % (
                _n(len(full), "gun") + (" are" if len(full) != 1 else " is"),
                "%s would come off, none of them in use." % " and ".join(_n(n, what) for what, n in extra.items())
                if extra else "One attachment goes on in each empty slot."))
    try:
        bank = moneyedit.find_bank(save)
        add("bank", {"amount": "max"}, "Fill the bank", "Fill it", bank.most - bank.spendable,
            "${:,} now. This account holds ${:,} at most.".format(bank.spendable, bank.most) if bank.spendable != bank.most
            else "${:,}, the most this account holds.".format(bank.most))
    except moneyedit.MoneyEditError:
        pass
    low = [r for r in itemedit.carried(save) if int(r.quantity) < limits.for_item(r.item).most]
    add("fill", {}, "Fill health items and ammo", "Fill them", len(low),
        ("%s below the limit: %s." % (_n(len(low), "item"), _some(["%s's %s" % (r.owner, item_name(r.item)) for r in low])))
        if low else "Everything Lucia and Jason carry is at its limit.")
    c = {w: _clothes_left(save, w) for w in WHO}
    n = sum(x["all"] for x in c.values())
    add("clothes_all", {"who": "both"}, "Own every garment in every color", "Add them", n or bool(c["lucia"]["wait"]),
        c["lucia"]["wait"] or " ".join(x for x in (
            "%s for Lucia and %s for Jason, in their wardrobes and in the shops as owned."
            % (_n(c["lucia"]["all"], "garment"), "{:,}".format(c["jason"]["all"])) if n else "Both wardrobes have everything we can add.",
            _later_text([c["lucia"]["later"], c["jason"]["later"]]),
            WATCHES if n and any(x["watches"] for x in c.values()) else "") if x), bool(c["lucia"]["wait"]))
    missing = {w: actions.confirmed_guns(save, w) for w in WHO}
    n = sum(len(m) for m in missing.values())
    add("gun_add", {"who": "both", "guns": "all"}, "Own every gun", "Add them", n,
        ("%d for Lucia and %d for Jason, with their standard parts. Take them out of your car's trunk."
         % (len(missing["lucia"]), len(missing["jason"])) if n else "Both have every gun we know how to add safely.")
        + (" " + LONGARMS if _guns_later(save, "jason") else ""))
    parts = {w: _parts_left(save, w) for w in WHO}
    n = sum(parts.values())
    add("gun_parts", {"who": "both"}, "Add attachments to their guns", "Add them", n,
        "{:,} for Lucia and {:,} for Jason, as many as the game keeps on a gun. The first one in an empty slot goes on.".format(
            parts["lucia"], parts["jason"]) if n else "Their guns have as many attachments as the game keeps on one.")
    tracked = [t for t in cars.trackers(save) if not t["why"]]
    add("tracker_remove", {"guids": "all"}, "Remove trackers from parked cars", "Remove them", len(tracked),
        "%s: %s." % (_n(len(tracked), "car"), _some(["%s (%s)" % (t["label"], ", ".join(t["kinds"])) for t in tracked]))
        if tracked else "No car in a garage has a tracker.")
    return {"rows": out}


PLURAL = {"attachment": "attachments", "finish": "finishes"}
WATCHES = "Luxury watches stay out: a gang hideout may never count as finished if you own its watch first."
LONGARMS = "Jason's shotguns, rifles and launchers wait for Gear Up, a mission that still has to sell him one."


def _and(xs: list[str]) -> str:
    return " and ".join([", ".join(xs[:-1]), xs[-1]] if len(xs) > 1 else xs)


def _clothes_left(save: Jsav, who: str) -> dict:
    """What "own everything" would add, what it leaves for later and why."""
    ahead = story.shopping_ahead(save)
    have = unlock.owned(save, who)
    later: dict[str, int] = {}
    for h, title in story.held_back(save, who).items():
        if h not in have and h in gamedata.item_db() and gamedata.item_db()[h].get("k") == "clothing":
            later[title] = later.get(title, 0) + 1
    one = unlock.missing_garments(save, who, True, True)
    return {"all": len(unlock.all_garments(save, who, True, True)), "one": len(one), "later": later,
            "watches": sum(unlock.is_watch(h) for h in one),
            "wait": "Finish %s first. %s you to buy clothes, and players who already owned them all got stuck there."
                    % (_and(ahead), "It sends" if len(ahead) == 1 else "They send") if ahead else ""}


def _later_text(laters: list[dict]) -> str:
    total: dict[str, int] = {}
    for x in laters:
        for title, n in x.items():
            total[title] = total.get(title, 0) + n
    if not total:
        return ""
    n = sum(total.values())
    titles = [m.title for m in story.MISSIONS if m.title in total]
    return "%s still %s to give %s, so %s for later." % (_and(titles) if len(titles) < 3 else "%d missions" % len(titles), "has" if len(total) == 1 else "have", _n(n, "garment"),
                                                        "that one is" if n == 1 else "those are")


def _guns_later(save: Jsav, who: str) -> bool:
    held = armory.held_guns(save, who)
    return any(h not in held and h in armory.gun_names() for h in story.held_back(save, who))


def _parts_left(save: Jsav, who: str) -> int:
    return sum(map(len, unlock.missing_gun_parts(save, who).values()))


def _n(n: int, what: str) -> str:
    return "{:,} {}".format(n, what if n == 1 else PLURAL.get(what, what + "s"))


def _some(xs: list[str], most: int = 4) -> str:
    return ", ".join(xs[:most]) + (" and %d more" % (len(xs) - most) if len(xs) > most else "")


# ------------------------------------------------------------------------------------------------ money and items
def money_items(save: Jsav) -> dict:
    out = {"bank": None, "savings": None, "status": {a: actions.status(a) for a in ("bank", "item", "fill")}}
    try:
        b = moneyedit.find_bank(save)
        out["bank"] = {"spendable": b.spendable, "most": b.most, "extra": b.stacks}
    except moneyedit.MoneyEditError as e:
        out["bankError"] = str(e)
    for a in money.accounts(save):
        if a.kind == "savings":
            out["savings"] = a.spendable
    out["items"] = [{"who": r.owner, "name": item_name(r.item), "row": r.row, "item": "%08x" % r.item,
                     "have": int(r.quantity), "most": limits.for_item(r.item).most,
                     "kind": "ammo" if r.slot == itemedit.AMMO else "item"} for r in itemedit.carried(save)]
    out["items"].sort(key=lambda x: (x["who"] != "Lucia", x["kind"] == "ammo", x["name"]))
    return out


# ------------------------------------------------------------------------------------------------ cars
STORAGE = {"vehicle_storage_personal": "Personal cars", "vehicle_storage_exclusive": "Edition cars"}


def _place_of(save: Jsav) -> dict[int, tuple[cars.Garage, str]]:
    table = properties.table()
    return {g.guid: (g, properties.label(table[g.prop]) if g.prop in table else "Unnamed place (%08x)" % g.prop)
            for g in cars.garages(save)}


def garage(save: Jsav) -> dict:
    places = _place_of(save)
    tracked = {t["guid"]: t for t in cars.trackers(save)}
    groups: dict[str, dict] = {}
    for guid, (g, name) in places.items():
        if g.ambient and not g.taken:
            continue                                        # a spot only the story parks in
        groups["%016x" % guid] = {"id": "%016x" % guid, "name": name, "spots": g.capacity, "free": len(g.free()),
                                  "addable": not g.ambient and g.kind in cars.KIND_ORDER and bool(g.free()) and g.prop not in cars.NOT_IN_GAME,
                                  "gone": g.prop in cars.NOT_IN_GAME, "cars": []}
    for c in vehicles.cars(save):
        r = c.record
        guid = c.node.parent
        plate = r.plate() if r else None
        t = tracked.get(c.node.guid)
        car = {"key": c.key, "guid": "%016x" % c.node.guid, "name": c.model_label, "plate": "", "plateWhy": "", "parts": False,
               "tracker": {"kinds": t["kinds"], "why": t["why"]} if t else None}
        in_garage = guid in places
        if r and plate and r.plate_text() not in ("(none yet)", "?"):
            car["plate"] = r.plate_text()
        if not (r and plate and in_garage and plate[0] == "garage"):
            car["plateWhy"] = "Park it in a garage in the game and save there to edit it." if in_garage or not r \
                else "Only a car parked in a garage can be edited."
        else:
            car["parts"] = bool(vehicles.swappable(r))
        if in_garage:
            groups["%016x" % guid]["cars"].append(car)
        else:
            kind = next((v for k, v in STORAGE.items() if k in c.place), "Other cars")
            groups.setdefault(kind, {"id": "", "name": kind, "spots": None, "free": 0, "addable": False, "cars": []})
            groups[kind]["cars"].append(car)
    order = sorted(groups.values(), key=lambda g: (g["spots"] is None, not g["cars"], g["name"]))
    return {"groups": order, "models": _models(), "defaultPlate": cars.DEFAULT_PLATE.replace("  ", " "),
            "properties": [{"id": "%08x" % c["id"], "name": c["label"]} for c in properties.choices(save) if not c["experimental"]],
            "status": {a: actions.status(a) for a in ("plate", "car_part", "tracker_remove", "car_add", "property_give")}}


@lru_cache(maxsize=None)
def _models() -> list[dict]:
    """The cars that can be added: seen parked in a garage by the game, with a known build."""
    return [{"model": "%08x" % m.model, "name": m.label, "group": m.cls, "note": cars.CALL_NOTE if m.model in cars.CRASH_WHEN_CALLED else ""}
            for m in sorted(cars.models().values(), key=lambda m: (m.cls, m.label.lstrip("'")))
            if m.tag == "garage_seen" and cars.builds(m.model)]


def car_parts(save: Jsav, key: str) -> dict:
    car, slots = vehicles.part_options(save, key)
    out = []
    can = set(vehicles.swappable(car.record))
    for suffix, label, options in slots:
        if suffix not in can:
            continue
        seen: dict[str, int] = {}
        opts = []
        for word, name, fitted, stock in options:
            name = name if _known(name) else "Unnamed (%08x)" % word
            seen[name] = seen.get(name, 0) + 1
            opts.append({"id": "%08x" % word, "name": name if seen[name] == 1 else "%s (%d)" % (name, seen[name]),
                         "fitted": fitted, "stock": stock})
        out.append({"slot": suffix, "name": label, "options": opts, "tested": label in ("Rims",)})
    return {"name": car.model_label, "key": car.key, "slots": out}


# ------------------------------------------------------------------------------------------------ guns
def guns(save: Jsav) -> dict:
    out = {}
    rewards = armory.reward_kits()
    for who in WHO:
        mine = []
        for g in weapons.guns(save, who):
            if not g.kits:
                continue                    # fists, and things the game keeps there that aren't guns
            have = {k.item: k for k in g.kits}
            finishes = []
            for h, e in armory.kits_of(g.node.item):
                finishes.append({"kit": "%08x" % h, "name": "Standard" if e.get("b") else armory.label(h), "owned": h in have,
                                 "on": bool(have.get(h) and have[h].equipped), "reward": h in rewards})
            slots = []
            for slot, parts in g.slots().items():
                label = weapons.slot_label(slot, parts)
                shown = [{"part": "%s:0x%08x" % (label, p.item), "name": p.name if _known(p.name) else "Unnamed (%08x)" % p.item,
                          "on": p.equipped} for p in parts]
                slots.append({"name": PART_KIND.get(label, "Other part" if not _known(label) else label.capitalize()),
                              "parts": shown})
            slots.sort(key=lambda s: (s["name"] == "Other part", -len(s["parts"])))
            on = [f for f in finishes if f["on"]]
            most = armory.finishes_most(g.node.item)
            mine.append({"gun": "%08x" % g.node.item, "name": g.name if _known(g.name) else armory.label(g.node.item),
                         "finish": on[0]["name"] if on else "", "finishes": finishes, "slots": slots,
                         "most": most if len(g.kits) >= most else 0})
        have = armory.held_guns(save, who) | set(story.held_back(save, who))
        add = [{"gun": "%08x" % g, "name": armory.label(g), "sure": r.trusted and not r.thrown}
               for g, r in armory.recipes([save]).items() if g not in have and _known(armory.label(g))]
        out[who] = {"guns": sorted(mine, key=lambda g: g["name"]), "add": sorted(add, key=lambda g: (not g["sure"], g["name"])),
                    "later": LONGARMS if _guns_later(save, who) else "", "partsMissing": _parts_left(save, who)}
    return {"who": out, "status": {a: actions.status(a) for a in ("gun_add", "gun_parts", "gun_finish", "gun_kit", "gun_fit")}}


# ------------------------------------------------------------------------------------------------ clothes
def clothes(save: Jsav) -> dict:
    labels = gamedata.garment_labels()
    name = lambda g: labels.get(g) or item_name(g)
    out = {}
    for who in WHO:
        i = rows.inventory_index(save, who)
        main = rows.rows_of(save, i, 1)
        hair_now = next(("%08x" % r["item"] for r in main if r["slot"] == rows.SLOT_HAIR), "")
        tattoos = unlock.tattoo_choices(who)
        ink = {h: v[1] for h, v in tattoos}
        act = outfits.active(save, who)
        saved = [{"number": n, "worn": slot == act, "garments": [name(g) for g, _ in outfits.kits(r)]}
                 for n, slot, r in outfits.saved(save, who) if not outfits.is_empty(r) and slot != outfits.HIDDEN]
        left = _clothes_left(save, who)
        out[who] = {
            "owned": len(unlock.owned(save, who) & set(gamedata.garment_labels())),
            "missing": left["one"], "all": left["all"], "wait": left["wait"],
            "leftOut": " ".join(x for x in (_later_text([left["later"]]), WATCHES if left["all"] and left["watches"] else "") if x),
            "watches": left["watches"],
            "wearing": [name(g) for g, _ in outfits.kits(outfits.records(save, who)[act])],
            "outfits": saved, "outfitRoom": outfits.LIMIT - len(saved),
            "hair": hair_now, "hairs": [{"id": e["id"], "name": catalog.get().item(int(e["id"], 16))} for e in unlock.hair_choices(who)],
            "tattoosOn": [ink.get(r["item"]) or "Unnamed (%08x)" % r["item"] for r in main if r["slot"] == rows.SLOT_TATTOO],
            "tattoos": [{"id": "%08x" % h, "name": v[1]} for h, v in tattoos if h not in {r["item"] for r in main}],
        }
    return {"who": out, "status": {a: actions.status(a) for a in (
        "clothes_all", "garment_add", "outfit_save", "outfit_build", "outfit_clear", "hair", "tattoo")}}


def garments(save: Jsav, who: str, want: str) -> dict:
    """For the pickers: the garments a character owns and can wear in an outfit, or the ones that can still be added."""
    labels, db = gamedata.garment_labels(), gamedata.item_db()
    if want == "missing":
        ids = unlock.missing_garments(save, who, True, True)
    else:
        ids = [g for g in outfits._wardrobe_slots(save, who) if (db.get(g) or {}).get("k") in ("clothing", "piercing")
               and who[0].upper() in (db.get(g) or {}).get("c", "LJ")]
    out = [{"id": "%08x" % g, "name": labels.get(g) or "Unnamed (%08x)" % g, "group": (db.get(g) or {}).get("cat") or "Other"}
           for g in ids]
    return {"options": sorted(out, key=lambda x: (x["name"].startswith("Unnamed"), x["name"]))}


# ------------------------------------------------------------------------------------------------ advanced
def advanced(save: Jsav) -> dict:
    out = {"status": {a: actions.status(a) for a in ("clock", "position", "recipe", "stat")}}
    try:
        from ..paths import get_value, resolve
        _, p, k = resolve(save, "code/SimpleVariables/GameClockHour")
        _, q, m = resolve(save, "code/SimpleVariables/GameClockMinute")
        out["clock"] = "%02d:%02d" % (int(get_value(p, k)), int(get_value(q, m)))
        out["position"] = [round(v, 1) for v in world.position(save)]
    except (KeyError, ValueError, TypeError):
        pass
    return out


def items(save: Jsav, find: str) -> dict:
    rows_ = [{"who": w, "name": item_name(h), "id": "%08x" % h, "have": q} for (w, h), q in inventory.totals(save).items()]
    if find:
        rows_ = [r for r in rows_ if find.lower() in r["name"].lower() or find.lower() in r["id"]]
    rows_.sort(key=lambda r: (r["who"], not _known(r["name"]), r["name"].lower()))
    return {"total": len(rows_), "rows": rows_[:400]}


def stat_rows(save: Jsav, find: str) -> dict:
    found = stats.all_stats(save)
    if find:
        found = [r for r in found if find.lower() in r.label.lower()]
    found = sorted(found, key=lambda r: ("0x" in r.label, r.label.lower()))
    return {"total": len(found), "rows": [{"id": "%s/%d" % (r.table, r.row), "name": r.label, "value": r.value}
                                          for r in found[:400]]}


def findings(save: Jsav) -> list[dict]:
    return [{"severity": f.severity, "area": f.area, "text": f.text} for f in health.check(save) if f.area != "summary"]


def blocks(save: Jsav) -> dict:
    from ..cli import ROLES
    return {"rows": [{"kind": b.kind, "key": key_of(b.hash), "name": names.name_of(b.hash) or ROLES.get(b.hash, ""),
                      "bytes": len(b.raw)} for b in save.blocks]}


def compare(old: Jsav, new: Jsav) -> dict:
    """What differs between two saves, in the game's terms: money, items and stats, and which blocks changed."""
    nb = {(x.kind, x.hash): x for x in new.blocks}
    changed = [names.name_of(x.hash) or key_of(x.hash) for x in old.blocks if (x.kind, x.hash) in nb and nb[(x.kind, x.hash)].raw != x.raw]
    mo, mn = money.mirrors(old), money.mirrors(new)
    io, in_ = inventory.totals(old), inventory.totals(new)
    so = {(r.base, r.qualifier, r.owner): r.value for r in stats.all_stats(old)}
    st = [{"name": r.label, "old": so.get(k), "new": r.value}
          for r in stats.all_stats(new) for k in [(r.base, r.qualifier, r.owner)] if so.get(k) != r.value]
    it = [{"who": k[0], "name": item_name(k[1]), "old": io.get(k, 0), "new": in_.get(k, 0)}
          for k in set(io) | set(in_) if io.get(k, 0) != in_.get(k, 0)]
    return {"blocks": changed,
            "money": [{"name": "%s, %s" % k, "old": mo.get(k), "new": mn.get(k)} for k in sorted(set(mo) | set(mn)) if mo.get(k) != mn.get(k)],
            "items": sorted(it, key=lambda x: (x["who"], x["name"].lower()))[:400], "itemsTotal": len(it),
            "stats": sorted(st, key=lambda x: ("0x" in x["name"], x["name"].lower()))[:400], "statsTotal": len(st)}


SECTIONS = {"quick": quick, "money": money_items, "cars": garage, "guns": guns, "clothes": clothes, "advanced": advanced}
