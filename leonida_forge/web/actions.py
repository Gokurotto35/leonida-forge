"""Every edit the page can make. Each one changes the save it is given and says what it did, in words for a player.

They call the same functions as the command line, with the same checks. `status` says how far each edit has been tried:
    yes     a PS5 loaded it and it showed in the game (docs/PS5-TESTS.md)
    same    not tried by us, but it writes what Save Garage's PS5-tested edit writes (tools/check_*.py compare the two)
    no      not tried on a PS5
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .. import (armory, cars, catalog, edits, gamedata, itemedit, limits, moneyedit, outfits, properties, repair, rows, stats, story, unlock,
                vehicles, weapons, world)
from ..jsav import Jsav

WHO = ("lucia", "jason")


class ActionError(Exception):
    pass


ERRORS = (ActionError, edits.EditError, properties.PropertyError, cars.CarError, armory.ArmoryError, outfits.OutfitError,
          vehicles.VehicleEditError, weapons.WeaponEditError, itemedit.ItemEditError, moneyedit.MoneyEditError,
          unlock.UnlockError, rows.RowError, KeyError, ValueError)

STATUS = {
    "bank": "yes", "bank_extra": "no", "fill": "yes", "item": "yes",
    "plate": "yes", "car_part": "yes", "tracker_remove": "same", "car_add": "yes", "property_give": "yes",
    "gun_add": "same", "gun_parts": "yes", "gun_finish": "yes", "gun_kit": "yes", "gun_fit": "yes",
    "clothes_all": "yes", "garment_add": "yes", "hair": "yes", "tattoo": "yes",
    "outfit_save": "same", "outfit_build": "same", "outfit_clear": "no",
    "clock": "no", "position": "no", "stat": "no", "recipe": "", "fix_guns": "no", "fix_clothes": "no", "fix_longarms": "no",
}
NOTE = {"car_part": "Rims, a spoiler and brake calipers are tested on a PS5. The other parts work the same way."}


def status(action: str) -> dict:
    return {"tested": STATUS[action], **({"note": NOTE[action]} if action in NOTE else {})}


@dataclass
class Done:
    what: str                                               # one line for the list of changes
    lines: list[str] = field(default_factory=list)          # details


def _hash(x) -> int:
    return int(str(x).lower().removeprefix("0x"), 16)


def _who(x) -> str:
    w = str(x or "").lower()
    if w not in WHO:
        raise ActionError("Pick Lucia or Jason.")
    return w


def _both(x) -> tuple[str, ...]:
    return WHO if x == "both" else (_who(x),)


def _count(n: int, one: str) -> str:
    return "{:,} {}{}".format(n, one, "" if n == 1 else "s")


def _garment(h: int) -> str:
    return gamedata.garment_labels().get(h) or catalog.get().item(h)


def donors(save: Jsav) -> list[Jsav]:
    """Saves whose game-written rows give builds and recipes: this one, and the decrypted saves in the folder
    LEONIDA_BUILDS names."""
    folder = os.environ.get("LEONIDA_BUILDS")
    return [save] + (cars.own_saves(folder) if folder and os.path.isdir(folder) else [])


def confirmed_guns(save: Jsav, who: str) -> list[int]:
    """The guns a character doesn't hold that a game-written recipe is known for (no thrown weapons, and none a mission
    still has to sell)."""
    skip = armory.held_guns(save, who) | set(story.held_back(save, who))
    return [g for g, r in armory.recipes(donors(save)).items() if g not in skip and r.trusted and not r.thrown]


# ------------------------------------------------------------------------------------------------ money and items
def bank(save: Jsav, a: dict) -> Done:
    now = moneyedit.find_bank(save)
    text = str(a.get("amount", "")).strip().lower().replace(",", "").replace("$", "")
    if text != "max" and not text.isdigit():
        raise ActionError("Type an amount in dollars, without cents.")
    amount = now.most if text == "max" else int(text)
    if amount > now.most:
        raise ActionError("This account holds ${:,} at most.".format(now.most))
    if amount == now.spendable:
        return Done("")
    r = moneyedit.set_bank(save, amount)
    return Done("Bank: ${:,} to ${:,}".format(r.old_spendable, r.new_spendable))


def bank_extra(save: Jsav, a: dict) -> Done:
    b = moneyedit.find_bank(save)
    if not b.stacks:
        return Done("")
    moneyedit.set_bank(save, b.spendable, clear_stacks=True)
    return Done("Removed ${:,} that the game showed but couldn't spend".format(b.stacks))


def _item_line(c: itemedit.Change) -> str:
    from .views import item_name
    return "%s: %s %d to %d" % (c.row.owner, item_name(c.row.item), c.old, c.new)


def fill(save: Jsav, a: dict) -> Done:
    ch = itemedit.fill(save)
    return Done("Filled %s to the limit" % _count(len(ch), "item"), [_item_line(c) for c in ch]) if ch else Done("")


def item(save: Jsav, a: dict) -> Done:
    row = [r for r in itemedit.carried(save, _who(a.get("who"))) if r.row == int(a["row"]) and r.item == _hash(a["item"])]
    if not row:
        raise ActionError("That item isn't there any more. Reload the page.")
    have, most = int(a["have"]), limits.for_item(row[0].item).most
    if not 1 <= have <= most:
        raise ActionError("Between 1 and %d: the game cuts anything higher when it loads the save." % most)
    if have == int(row[0].quantity):
        return Done("")
    return Done(_item_line(itemedit.set_quantity(save, row[0], have)))


# ------------------------------------------------------------------------------------------------ cars
def plate(save: Jsav, a: dict) -> Done:
    key = int(a["key"])
    name = next((c.model_label for c in vehicles.cars(save) if c.key == key), "Car")
    old, new, _ = vehicles.set_plate(save, key, str(a.get("text", "")))
    return Done("%s: plate %s to %s" % (name, " ".join(old.split()) if "(" not in old else "none", " ".join(new.split()))) \
        if old != new else Done("")


def car_part(save: Jsav, a: dict) -> Done:
    car, slot, old, new, _ = vehicles.set_part(save, str(int(a["key"])), str(a["slot"]), "0x%08x" % _hash(a["part"]))
    return Done("%s: %s %s to %s" % (car.model_label, slot.lower(), old, new)) if old != new else Done("")


def tracker_remove(save: Jsav, a: dict) -> Done:
    want = a.get("guids")
    done = []
    for t in cars.trackers(save):
        if not t["why"] and (want == "all" or "%016x" % t["guid"] in (want or [])):
            log = cars.remove_tracker(save, t["guid"])
            done.append("%s (%s)" % (log["car"], ", ".join(t["kinds"])))
    if len(done) == 1:
        return Done("Removed the tracker from the " + done[0])
    return Done("Removed the trackers from %s" % _count(len(done), "car"), done) if done else Done("")


def car_add(save: Jsav, a: dict) -> Done:
    model = cars.models().get(_hash(a["model"]))
    if model is None:
        raise ActionError("Pick a car from the list.")
    where = [g for g in cars.garages(save) if "%016x" % g.guid == str(a.get("garage"))]
    if not where:
        raise ActionError("That garage isn't there any more. Reload the page.")
    cars.add_car(save, model, where[0], None, a.get("plate") or cars.DEFAULT_PLATE, donors(save))
    p = properties.table().get(where[0].prop)
    return Done("Added a %s to %s" % (model.label, properties.label(p) if p else "the garage"),
                [cars.CALL_NOTE] if model.model in cars.CRASH_WHEN_CALLED else [])


def property_give(save: Jsav, a: dict) -> Done:
    if _hash(a["id"]) not in {c["id"] for c in properties.choices(save) if not c["experimental"]}:
        raise ActionError("Pick a garage from the list.")
    log = properties.give(save, _hash(a["id"]))
    return Done("Got %s" % properties.label(properties.table()[_hash(a["id"])]),
                ["Recorded as a $0 purchase"] if isinstance(log["ledger"], dict) else [])


# ------------------------------------------------------------------------------------------------ guns
def gun_add(save: Jsav, a: dict) -> Done:
    done, total = [], 0
    ds = donors(save)
    for who in _both(a.get("who")):
        want = confirmed_guns(save, who) if a.get("guns") == "all" else [_hash(g) for g in a.get("guns") or []]
        names = [armory.add_gun(save, who, g, ds, bool(a.get("anyway")))["gun"] for g in want]
        total += len(names)
        if names:
            done.append("%s: %s" % (who.title(), ", ".join(names)))
    if total == 1:
        return Done("Added a gun for " + done[0])
    return Done("Added %s" % _count(total, "gun"), done) if total else Done("")


def gun_parts(save: Jsav, a: dict) -> Done:
    n = {who: len(unlock.unlock_gun_parts(save, who)) for who in _both(a.get("who"))}
    return Done("Added %s" % _count(sum(n.values()), "attachment"), ["%s: %d" % (w.title(), x) for w, x in n.items() if x]) \
        if sum(n.values()) else Done("")


def gun_finish(save: Jsav, a: dict) -> Done:
    """Put on a finish the character owns, or add it first."""
    who, gun, kit = _who(a.get("who")), _hash(a["gun"]), _hash(a["kit"])
    mine = [g for g in weapons.guns(save, who) if g.node.item == gun]
    if mine and kit in {k.item for k in mine[0].kits}:
        g, new, old = weapons.switch_kit(save, who.title(), "0x%08x" % gun, "0x%08x" % kit)
        return Done("%s's %s: %s on" % (who.title(), armory.label(gun), _finish(gun, kit))) if new is not old else Done("")
    armory.add_kit(save, who, gun, kit, donors(save), True)
    return Done("%s's %s: added and put on %s" % (who.title(), armory.label(gun), _finish(gun, kit)))


def _finish(gun: int, kit: int) -> str:
    return "Standard" if next((e.get("b") for h, e in armory.kits_of(gun) if h == kit), False) else armory.label(kit)


def gun_fit(save: Jsav, a: dict) -> Done:
    who = _who(a.get("who"))
    g, part, off = weapons.fit_part(save, who.title(), "0x%08x" % _hash(a["gun"]), str(a["part"]))
    return Done("%s's %s: fitted %s" % (who.title(), armory.label(g.node.item), part.name),
                ["Took off %s" % ", ".join(p.name for p in off)] if off else []) if off or part.equipped else Done("")


def fix_guns(save: Jsav, a: dict) -> Done:
    n = {who: repair.thin_out_guns(save, who) for who in WHO if repair.overloaded(save, who)}
    if not n:
        return Done("")
    took = lambda finishes, off: " and ".join(x for x in (off and _count(off, "attachment"),
                                                         finishes and "%d finish%s" % (finishes, "" if finishes == 1 else "es")) if x)
    finishes, off, fit = (sum(x[k] for x in n.values()) for k in range(3))
    return Done("Took %s off their guns" % took(finishes, off) if off or finishes else "Fitted %s" % _count(fit, "loose attachment"),
                ["%s: %s" % (w.title(), ", ".join(x for x in (took(a, b) and took(a, b) + " taken off", c and "%d fitted" % c) if x))
                 for w, (a, b, c) in n.items()])


def fix_longarms(save: Jsav, a: dict) -> Done:
    gone = repair.take_back_longarms(save)
    return Done("Took back %s from Jason" % _count(len(gone), "gun"), [armory.label(g) for g in gone]) if gone else Done("")


# ------------------------------------------------------------------------------------------------ clothes
def fix_clothes(save: Jsav, a: dict) -> Done:
    gone = {who: repair.take_back_clothes(save, who) for who in WHO}
    lines = ["%s: %s (from %s)" % (w.title(), _garment(h), t) for w, g in gone.items() for h, t in g.items() if t != repair.STORES]
    lines += ["%s: %s from the stores" % (w.title(), _count(n, "garment")) for w, g in gone.items()
              if (n := list(g.values()).count(repair.STORES))]
    return Done("Took back %s" % _count(sum(map(len, gone.values())), "garment"), lines) if lines else Done("")


def clothes_all(save: Jsav, a: dict) -> Done:
    n = {who: len(unlock.unlock_all_garments(save, who, True, True)) for who in _both(a.get("who"))}
    return Done("Added %s" % _count(sum(n.values()), "garment"), ["%s: %s" % (w.title(), "{:,}".format(x)) for w, x in n.items() if x]) \
        if sum(n.values()) else Done("")


def garment_add(save: Jsav, a: dict) -> Done:
    who = _who(a.get("who"))
    got = unlock.give_garments(save, who, [_hash(a["id"])])
    return Done("%s: added %s" % (who.title(), _garment(got[0]))) if got else Done("")


def hair(save: Jsav, a: dict) -> Done:
    who, h = _who(a.get("who")), _hash(a["id"])
    if "%08x" % h not in {e["id"] for e in unlock.hair_choices(who)}:
        raise ActionError("Pick a hairstyle from the list.")
    old = rows.set_hair(save, who, h, rows.GuidCounter(save))
    return Done("%s's hair: %s to %s" % (who.title(), catalog.get().item(old), catalog.get().item(h))) if old is not None else Done("")


def tattoo(save: Jsav, a: dict) -> Done:
    who, h = _who(a.get("who")), _hash(a["id"])
    name = dict(unlock.tattoo_choices(who)).get(h)
    if not name:
        raise ActionError("Pick a tattoo from the list.")
    return Done("%s: added the tattoo %s" % (who.title(), name[1])) if rows.give_tattoo(save, who, h, rows.GuidCounter(save)) else Done("")


def outfit_save(save: Jsav, a: dict) -> Done:
    who = _who(a.get("who"))
    log = outfits.save_worn(save, who, wear=False)
    return Done("%s: saved what's worn as outfit %d" % (who.title(), log["number"]))


def outfit_build(save: Jsav, a: dict) -> Done:
    who = _who(a.get("who"))
    want = [_hash(g) for g in a.get("garments") or []]
    if not want:
        raise ActionError("Pick at least one garment.")
    log = outfits.build(save, who, want)
    return Done("%s: made outfit %d" % (who.title(), log["number"]), [", ".join(_garment(g) for g in want)])


def outfit_clear(save: Jsav, a: dict) -> Done:
    who = _who(a.get("who"))
    outfits.clear(save, who, outfits.slot_by_number(int(a["number"])))
    return Done("%s: cleared outfit %d" % (who.title(), int(a["number"])))


# ------------------------------------------------------------------------------------------------ advanced
def clock(save: Jsav, a: dict) -> Done:
    text = world.set_clock(save, str(a.get("time", "")))
    return Done("Clock: " + text.removeprefix("game clock ").replace(" -> ", " to "))


def position(save: Jsav, a: dict) -> Done:
    try:
        x, y, z = (float(a[k]) for k in "xyz")
    except (KeyError, ValueError, TypeError):
        raise ActionError("Type three numbers: x, y and z.") from None
    return Done(world.set_position(save, x, y, z).replace("position", "Position:").replace(" -> ", " to "))


def stat(save: Jsav, a: dict) -> Done:
    table, _, row = str(a.get("id", "")).rpartition("/")
    hit = [s for s in stats.all_stats(save) if s.table == table and s.row == int(row or -1)]
    if not hit:
        raise ActionError("That stat isn't there any more. Search again.")
    s, text = hit[0], str(a.get("value", "")).strip()
    if isinstance(s.value, bool):
        if text.lower() not in ("true", "false"):
            raise ActionError("This one is true or false.")
        new: object = text.lower() == "true"
    elif isinstance(s.value, str):
        new = text
    else:
        try:
            new = float(text) if s.table == "FloatData" else int(text)
        except ValueError:
            raise ActionError("Type a number.") from None
    if new == s.value:
        return Done("")
    old = s.value
    stats.set_value(save, s, new)
    return Done("%s: %s to %s" % (s.label, old, new))


def recipe(save: Jsav, a: dict) -> Done:
    done = edits.apply(save, str(a.get("text", "")))
    return Done("Ran %s" % _count(len(done), "edit"), [d.result for d in done]) if done else Done("")


ACTIONS = {name: globals()[name] for name in STATUS if name != "gun_kit"}        # gun_kit: a finish already owned


def run(save: Jsav, action: str, args: dict) -> Done:
    if action not in ACTIONS:
        raise ActionError("unknown edit %r" % action)
    return ACTIONS[action](save, args)
