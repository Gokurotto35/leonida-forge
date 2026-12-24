"""One edit engine for recipes, the command line's `apply` and the web UI.

A recipe is a text file, one edit per line, written like the commands without the save:

    # my usual setup
    bank max
    fill
    item Jason Zombix 5
    gun-kit Jason "Girardi ES9" "Duval Signature ES9"
    gun-fit Jason "Girardi ES9" "sight:Standard"
    plate Tempesta "ARE LYN"
    car-part Tempesta rims "Hippo Rims"
    set code/MasterVersion/saveVersion 16

All lines are applied to one copy of the save in order; if any line fails, nothing is written. Blank lines and lines
starting with # are skipped.
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass

from .jsav import Jsav

EDITS = ("item", "fill", "bank", "gun-fit", "gun-kit", "plate", "car-part", "set", "clock", "position")


class EditError(Exception):
    def __init__(self, line_no: int, line: str, why: str):
        super().__init__("line %d (%s): %s" % (line_no, line, why))
        self.line_no, self.line, self.why = line_no, line, why


@dataclass
class Done:
    line_no: int
    line: str
    result: str


def _flag(words: list[str], name: str) -> bool:
    if name in words:
        words.remove(name)
        return True
    return False


def _opt(words: list[str], name: str) -> str | None:
    if name in words:
        i = words.index(name)
        if i + 1 >= len(words):
            raise ValueError("%s needs a value" % name)
        v = words[i + 1]
        del words[i:i + 2]
        return v
    return None


def _need(words: list[str], n: int, usage: str) -> None:
    if len(words) != n:
        raise ValueError("usage: " + usage)


def apply_line(save: Jsav, line: str) -> str:
    """Apply one edit to save (in memory). Returns what changed; raises ValueError (and the modules' errors)."""
    words = shlex.split(line, posix=True)
    cmd, args = words[0].lower(), words[1:]
    if cmd == "item":
        from . import catalog, itemedit
        force = _flag(args, "--force")
        row = _opt(args, "--row")
        _need(args, 3, "item WHO ITEM QTY [--row N] [--force]")
        found = itemedit.find_item(args[1])
        if not found:
            raise ValueError("no item called %r" % args[1])
        r = itemedit.pick_row(itemedit.candidates(save, args[0], found), int(row) if row else None)
        ch = itemedit.set_quantity(save, r, int(args[2]), force)
        return "%s %s: %d -> %d" % (r.owner, catalog.get().item(r.item), ch.old, ch.new)
    if cmd == "fill":
        from . import catalog, itemedit
        who, kinds = _opt(args, "--who"), _opt(args, "--kinds") or "all"
        _need(args, 0, "fill [--who WHO] [--kinds all|consumables|ammo]")
        ch = itemedit.fill(save, who, kinds)
        return "%d row(s) topped up%s" % (len(ch), (": " + ", ".join(
            "%s %s %d->%d" % (c.row.owner, catalog.get().item(c.row.item), c.old, c.new) for c in ch)) if ch else "")
    if cmd == "bank":
        from . import moneyedit
        clear = _flag(args, "--clear-stacks")
        _need(args, 1, "bank AMOUNT|max [--clear-stacks]")
        bank = moneyedit.find_bank(save)
        amount = bank.most if args[0].lower() == "max" else int(args[0].replace(",", "").replace("$", ""))
        rep = moneyedit.set_bank(save, amount, clear)
        return "BuckMe ${:,} -> ${:,} (shown ${:,})".format(rep.old_spendable, rep.new_spendable, rep.new_shown)
    if cmd == "gun-fit":
        from . import weapons
        _need(args, 3, "gun-fit WHO GUN PART")
        g, part, off = weapons.fit_part(save, *args)
        return "%s's %s: %s fitted%s" % (args[0], g.name, part.name, " (was %s)" % ", ".join(p.name for p in off) if off else "")
    if cmd == "gun-kit":
        from . import weapons
        _need(args, 3, "gun-kit WHO GUN KIT")
        g, new, old = weapons.switch_kit(save, *args)
        return "%s's %s: kit %s -> %s" % (args[0], g.name, old.name, new.name)
    if cmd == "plate":
        from . import vehicles
        _need(args, 2, "plate CAR TEXT")
        car = vehicles._find_car(save, args[0])
        old, new, dropped = vehicles.set_plate(save, car.key, args[1])
        return "%s plate %s -> %s" % (car.model_label, old, new)
    if cmd == "car-part":
        from . import vehicles
        _need(args, 3, "car-part CAR SLOT OPTION")
        car, label, old, new, row = vehicles.set_part(save, *args)
        return "%s %s: %s -> %s (experimental)" % (car.model_label, label, old, new)
    if cmd == "set":
        from .cli import _parse_value
        from .paths import get_value, resolve, set_value
        _need(args, 2, "set PATH VALUE")
        blk, parent, key = resolve(save, args[0])
        old = get_value(parent, key)
        set_value(parent, key, _parse_value(args[1], old))
        blk.touch()
        return "%s: %s -> %s" % (args[0], old, args[1])
    if cmd == "clock":
        from . import world
        _need(args, 1, "clock HH:MM")
        return world.set_clock(save, args[0])
    if cmd == "position":
        from . import world
        _need(args, 3, "position X Y Z")
        return world.set_position(save, *(float(x) for x in args))
    raise ValueError("unknown edit %r (one of: %s)" % (cmd, ", ".join(EDITS)))


def apply(save: Jsav, text: str) -> list[Done]:
    """Apply every line of a recipe to save. Raises EditError at the first line that fails (save is then dirty:
    callers apply to a fresh copy and drop it)."""
    done = []
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        try:
            done.append(Done(n, line, apply_line(save, line)))
        except Exception as e:                  # every module's own error, shown against its line
            raise EditError(n, line, str(e)) from e
    return done
