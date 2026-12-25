"""Command line: python -m leonida_forge <command> ..."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys

from . import __version__, names, rawjson
from . import savegarage
from .jsav import Jsav
from .jsav import load as _load_file
from .joaat import hash_of_key, joaat, key_of
from .diff import diff
from .paths import PathError, get_value, resolve, set_value
from .rows import RowError
from .unlock import UnlockError


def _path(ref: str) -> str:
    """A file path, or a Save Garage reference like sg:latest/SARC0000."""
    return str(savegarage.resolve(ref)) if ref.startswith("sg:") else ref


def load(ref: str) -> Jsav:
    return _load_file(_path(ref))


def _plain(o):
    """A copy for people to read: names instead of hashes where known, real numbers."""
    if isinstance(o, rawjson.RawNumber):
        return o.value()
    if isinstance(o, rawjson.Obj):
        out = {}
        for k, v in o:
            name, n = names.readable(k), 2
            while name in out:                      # the game repeats keys; show them as name#2, name#3
                name, n = "%s#%d" % (names.readable(k), n), n + 1
            out[name] = _plain(v)
        return out
    if isinstance(o, list):
        return [_plain(v) for v in o]
    return o


ROLES = {0xD3F59A5E: "inventory", 0x0635CBD9: "stats"}   # what a block holds, when we know it but not its real name


def _label(h: int) -> str:
    n = names.name_of(h) or ("[%s]" % ROLES[h] if h in ROLES else None)
    return "%s (%s)" % (key_of(h), n) if n else key_of(h)


def cmd_info(a) -> int:
    s = load(a.save)
    print("JSAV version %d, %d bytes" % (s.version, s.original_size))
    print("%d code blocks, %d script blocks" % (len(s.code), len(s.script)))
    for b in s.blocks:
        print("  %-6s %-28s %9d bytes" % (b.kind, _label(b.hash), len(b.raw)))
    return 0


def cmd_verify(a) -> int:
    with open(_path(a.save), "rb") as f:
        data = f.read()
    s = Jsav.parse(data)
    for b in s.blocks:                       # parse and re-encode every block to prove the round trip
        b.tree
        b.touch()
    if s.build() == data:
        print("OK: every block parses and the file rebuilds byte for byte (%d bytes)" % len(data))
        return 0
    print("MISMATCH: the rebuilt file differs from the original")
    return 1


def cmd_dump(a) -> int:
    s = load(a.save)
    out = {"code": {}, "script": {}}
    for b in s.blocks:
        label = names.name_of(b.hash) or key_of(b.hash)
        out[b.kind][label] = _plain(b.payload if b.kind == "code" else b.tree)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print("Wrote %s (for reading; edit the save with 'set')" % a.out)
    return 0


def cmd_get(a) -> int:
    s = load(a.save)
    try:
        blk, parent, key = resolve(s, a.path)
        if parent is None:                        # the whole block
            value = blk.payload if blk.kind == "code" else blk.tree
        else:
            value = get_value(parent, key)
    except PathError as e:
        print("error:", e)
        return 1
    print(json.dumps(_plain(value), indent=1, ensure_ascii=False))
    return 0


def _parse_value(text: str, old):
    if isinstance(old, bool) or text in ("true", "false"):
        return text == "true"
    if isinstance(old, rawjson.RawNumber):
        v = float(text) if any(c in text for c in ".eE") or "." in old else int(text)
        return rawjson.number(v)
    if isinstance(old, str):
        return text
    raise PathError("can only set a number, true/false or text, not a whole %s" % type(old).__name__)


def cmd_set(a) -> int:
    s = load(a.save)
    try:
        blk, parent, key = resolve(s, a.path)
        old = get_value(parent, key)
        set_value(parent, key, _parse_value(a.value, old))
    except (PathError, ValueError) as e:
        print("error:", e)
        return 1
    blk.touch()
    if not a.out and a.save.startswith("sg:"):
        print("error: Save Garage's downloads are read-only here; give -o OUT for the edited copy")
        return 1
    print("%s: %s -> %s" % (a.path, _plain(old), _plain(get_value(parent, key))))
    return _write_out(s, a)


def cmd_crack(a) -> int:
    """Try words (and simple joins of them) against every hash in the save."""
    with open(_path(a.save), "rb") as f:
        data = f.read()
    hashes = {int(m, 16) for m in re.findall(rb"\$0x([0-9a-f]{8})", data)}
    s = Jsav.parse(data)
    hashes |= {b.hash for b in s.blocks}
    with open(a.wordlist, encoding="utf-8") as f:
        words = [w.strip() for w in f if w.strip() and not w.startswith("#")]
    def cases(w):  # the save's hashes are case-sensitive: try the usual spellings
        return {w, w.lower(), w[:1].upper() + w[1:], w.upper()}

    tries = set()
    for w in words:
        tries |= cases(w)
    if a.pairs:
        for x in words:
            for y in words:
                cap = x[:1].upper() + x[1:] + y[:1].upper() + y[1:]
                tries.update((x + y, x + "_" + y, cap, x.lower() + y[:1].upper() + y[1:], "m_" + x + y[:1].upper() + y[1:]))
    unknown = {h for h in hashes if not names.name_of(h)}
    found = sorted({w for w in tries if joaat(w) in unknown}, key=str.lower)
    known = len(hashes) - len(unknown)
    chance = len(tries) * len(unknown) / 2.0 ** 32
    print("%d hashes in the save, %d named before; %d candidates tried" % (len(hashes), known, len(tries)))
    print("expected hits by pure chance: %.2f%s" % (chance, "  <- too many guesses: treat hits as suspects, check each one"
                                                     if chance > 0.5 else ""))
    for w in found:
        print("  %s = %s" % (key_of(joaat(w)), w))
    if found and a.save_names:
        if chance > 0.5:
            print("not saved: with %.1f chance hits expected, check them by hand and add the real ones to data/names.txt" % chance)
        else:
            print("added %d new names" % len(names.add(found)))
    return 0


def _short(v, n=60) -> str:
    t = json.dumps(_plain(v), ensure_ascii=False) if v is not None else "-"
    return t if len(t) <= n else t[: n - 3] + "..."


def cmd_diff(a) -> int:
    changes = diff(load(a.old), load(a.new))
    if a.filter:
        changes = [c for c in changes if a.filter.lower() in c.path.lower()]
    print("%d differences" % len(changes))
    for c in changes[: a.max]:
        print("  %-8s %s\n           %s  ->  %s" % (c.kind, c.path, _short(c.old), _short(c.new)))
    if len(changes) > a.max:
        print("  ... %d more (use --max or --filter)" % (len(changes) - a.max))
    return 0


def cmd_inventory(a) -> int:
    from . import catalog, inventory, limits
    s = load(a.save)
    cat = catalog.get()
    tot = inventory.totals(s, a.who, a.type)
    rows = sorted(tot.items(), key=lambda kv: (kv[0][0], cat.item(kv[0][1]).lower()))
    if a.find:
        rows = [r for r in rows if a.find.lower() in cat.item(r[0][1]).lower()]
    last = None
    for (owner, item), q in rows:
        if owner != last:
            print("\n%s" % owner)
            last = owner
        lim = limits.for_item(item)
        print("  %6s  %-40s 0x%08x%s" % (q, cat.item(item)[:40], item, "  (max %d)" % lim.most if lim else ""))
    print("\n%d different items" % len(rows))
    return 0


def _money(n) -> str:
    return "${:,}".format(n)


def cmd_money(a) -> int:
    from . import money
    s = load(a.save)
    accts = money.accounts(s)
    mirror = money.mirrors(s)
    print("Money items (bank and savings are shared accounts; 'kept by' is whose inventory holds them):")
    print("  %-17s %-8s %16s %18s" % ("Account", "Kept by", "Spendable", "Shown in BuckMe"))
    for ac in accts:
        note = "  +%d extra stacks the game may not spend" % ac.stacks if ac.stacks else ""
        print("  %-17s %-8s %16s %18s%s" % (ac.kind, ac.owner, _money(ac.spendable), _money(ac.total), note))
    print("\nGame's own figures per character (each updates when that character last used the money):")
    for who in sorted({k[0] for k in mirror}):
        parts = ["%s %s" % (k[1], _money(v)) for k, v in sorted(mirror.items()) if k[0] == who]
        print("  %-6s %s" % (who, " | ".join(parts)))
    return 0


def cmd_stats(a) -> int:
    from . import catalog, stats
    s = load(a.save)
    rows = stats.all_stats(s)
    if a.find:
        rows = [r for r in rows if a.find.lower() in r.label.lower()]
    for r in rows[: a.max]:
        print("  %-60s %s" % (r.label[:60], _short(r.value, 20)))
    if len(rows) > a.max:
        print("  ... %d more (use --find or --max)" % (len(rows) - a.max))
    print("%d stats" % len(rows))
    return 0


def cmd_changes(a) -> int:
    """What changed in game terms: items gained/lost, stats that moved, and which blocks changed at all."""
    from . import catalog, inventory, stats
    old, new = load(a.old), load(a.new)
    cat = catalog.get()
    print("Blocks that changed:")
    nb = {(b.kind, b.hash): b for b in new.blocks}
    for b in old.blocks:
        o = nb.get((b.kind, b.hash))
        if o is not None and o.raw != b.raw:
            print("  %-6s %-28s %+d bytes" % (b.kind, _label(b.hash), len(o.raw) - len(b.raw)))
    from . import money
    mo, mn = money.mirrors(old), money.mirrors(new)
    mchanged = [(k, mo.get(k), mn.get(k)) for k in sorted(set(mo) | set(mn)) if mo.get(k) != mn.get(k)]
    print("\nMoney (game's figures, %d changed):" % len(mchanged))
    for (who, what), x, y in mchanged:
        print("  %-6s %-14s %14s -> %-14s (%+d)" % (who, what, _money(x or 0), _money(y or 0), (y or 0) - (x or 0)))
    ti, tn = inventory.totals(old), inventory.totals(new)
    inv = [(k, ti.get(k, 0), tn.get(k, 0)) for k in sorted(set(ti) | set(tn)) if ti.get(k, 0) != tn.get(k, 0)]
    print("\nItems (%d changed):" % len(inv))
    for (owner, item), x, y in inv:
        print("  %-6s %-40s %6s -> %-6s (%+d)" % (owner, cat.item(item)[:40], x, y, y - x))
    so = {(r.base, r.qualifier, r.owner): r.value for r in stats.all_stats(old)}
    sn = {(r.base, r.qualifier, r.owner): r for r in stats.all_stats(new)}
    moved = [(k, so.get(k), r) for k, r in sn.items() if so.get(k) != r.value]
    gone = [k for k in so if k not in sn]
    print("\nStats (%d changed, %d removed):" % (len(moved), len(gone)))
    for k, x, r in sorted(moved, key=lambda t: t[2].label.lower())[: a.max]:
        delta = ""
        if isinstance(x, (int, float)) and isinstance(r.value, (int, float)) and not isinstance(r.value, bool):
            delta = "(%+g)" % (r.value - x)
        print("  %-58s %s -> %s %s" % (r.label[:58], _short(x, 18), _short(r.value, 18), delta))
    if len(moved) > a.max:
        print("  ... %d more" % (len(moved) - a.max))
    return 0


def cmd_example(a) -> int:
    from . import demo
    with open(a.out, "xb") as f:
        f.write(demo.build().build())
    print("wrote %s: a made-up save to try commands on (it can't go to a PS5)" % a.out)
    return 0


def cmd_ui(a) -> int:
    from .web.server import serve
    return serve(a.port, not a.no_open)


def cmd_sg_list(a) -> int:
    root = savegarage.data_dir()
    found = savegarage.sessions(root)
    if not found:
        print("No decrypted Save Garage downloads found%s." % (" in %s" % root if root else ""))
        print("Download a save in Save Garage and let it finish decrypting.")
        return 1
    print("Save Garage downloads in %s (newest last):" % root)
    for i, (console, name, path) in enumerate(found):
        tag = "latest" if i == len(found) - 1 else "latest-%d" % (len(found) - 1 - i)
        print("\n  %s  (%s)  console %s" % (name, tag, console))
        for s in savegarage.slots(path, console):
            state = "ok" if s.jsav else "not decrypted"
            print("    %-30s %-38s %s" % ("sg:%s/%s" % (tag, s.short), s.title[:38], state))
    return 0


def cmd_names(a) -> int:
    s = load(a.save) if a.save else None
    print("names from:", ", ".join(names.SOURCES))
    if s:
        with open(_path(a.save), "rb") as f:
            data = f.read()
        hashes = {int(m, 16) for m in re.findall(rb"\$0x([0-9a-f]{8})", data)} | {b.hash for b in s.blocks}
        known = sum(1 for h in hashes if names.name_of(h))
        print("%d of %d hashes in this save have a name (%.0f%%)" % (known, len(hashes), 100.0 * known / len(hashes)))
    return 0



def _write_out(s, a) -> int:
    if not a.out and a.save.startswith("sg:"):
        print("error: Save Garage's downloads are read-only here; give -o OUT for the edited copy")
        return 1
    from . import health, history
    out = a.out or a.save
    try:
        before = {(f.area, f.text) for f in health.check(load(a.save)) if f.severity == "error"}
    except Exception:
        before = set()
    new = [f for f in health.check(s) if f.severity == "error" and (f.area, f.text) not in before]
    if new:
        for f in new:
            print("error: the edit would break a rule the game keeps: %s: %s" % (f.area, f.text))
        print("nothing written")
        return 1
    what = " ".join(str(x) for x in getattr(a, "argv_words", []) if x) or a.fn.__name__.replace("cmd_", "")
    try:
        snap = history.write(out, s.build(), what)
    except ValueError as e:
        print("error:", e)
        return 1
    print("written to %s%s" % (out, "  (previous version kept: leonida_forge undo %s)" % out if snap else ""))
    return 0


def cmd_check(a) -> int:
    from . import health
    with open(_path(a.save), "rb") as f:
        raw = f.read()
    found = health.check(Jsav.parse(raw), raw)
    order = {"error": 0, "warn": 1, "info": 2}
    for f in sorted(found, key=lambda f: order[f.severity]):
        print("%-5s  %-9s %s" % (f.severity.upper(), f.area, f.text))
    errors = sum(f.severity == "error" for f in found)
    print("\n%d error(s), %d warning(s)" % (errors, sum(f.severity == "warn" for f in found)))
    return 1 if errors else 0


def cmd_apply(a) -> int:
    from . import edits
    with open(a.recipe, encoding="utf-8") as f:
        text = f.read()
    s = load(a.save)
    try:
        done = edits.apply(s, text)
    except edits.EditError as e:
        print("error:", e)
        print("nothing written")
        return 1
    for d in done:
        print("  line %-3d %s" % (d.line_no, d.result))
    if a.dry_run:
        print("dry run: nothing written")
        return 0
    a.argv_words = ["apply", os.path.basename(a.recipe)]
    return _write_out(s, a)


NEXT = "next: encrypt it in GarlicTransfer (Encrypt / Decrypt, Save & encrypt). The README has the rest of the way to the PS5"


def cmd_prepare(a) -> int:
    """Decrypted zip + recipe -> a zip ready to encrypt, in one go."""
    import tempfile
    from . import edits, health, package
    try:
        sarc, raw = package.read_save(a.decrypted)
    except package.PackageError as e:
        print("error:", e)
        return 1
    with open(a.recipe, encoding="utf-8") as f:
        text = f.read()
    original, s = Jsav.parse(raw), Jsav.parse(raw)
    print("%s from %s" % (sarc, a.decrypted))
    try:
        done = edits.apply(s, text)
    except edits.EditError as e:
        print("error:", e)
        print("nothing written")
        return 1
    for d in done:
        print("  line %-3d %s" % (d.line_no, d.result))
    before = {(f.area, f.text) for f in health.check(original) if f.severity == "error"}
    found = health.check(s)
    new = [f for f in found if f.severity == "error" and (f.area, f.text) not in before]
    for f in found:
        if f.severity != "info":
            print("  %-5s %s: %s" % (f.severity, f.area, f.text))
    if new:
        print("error: the edits break a rule the game keeps; nothing written")
        return 1
    with tempfile.TemporaryDirectory() as d:
        edited = os.path.join(d, sarc)
        with open(edited, "wb") as f:
            f.write(s.build())
        try:
            r = package.pack(a.decrypted, edited, a.out, room=not a.no_room, slot=a.slot)
        except package.PackageError as e:
            print("error:", e)
            return 1
    print("ready to encrypt: %s (%s%s)" % (r["out"], r["slot"], ", moved from %s" % r["moved"][0] if r["moved"] else ""))
    print(NEXT)
    return 0


def cmd_clock(a) -> int:
    from . import world
    s = load(a.save)
    try:
        print(world.set_clock(s, a.time) + "   (EXPERIMENTAL, not tested on a PS5)")
    except ValueError as e:
        print("error:", e)
        return 1
    return _write_out(s, a)


def cmd_position(a) -> int:
    from . import world
    s = load(a.save)
    try:
        if a.copy_from:
            x, y, z = world.position(load(a.copy_from))
        elif len(a.xyz) == 3:
            x, y, z = (float(v) for v in a.xyz)
        else:
            print("%.3f %.3f %.3f" % world.position(s))
            return 0
        print(world.set_position(s, x, y, z) + "   (EXPERIMENTAL, not tested on a PS5)")
    except ValueError as e:
        print("error:", e)
        return 1
    return _write_out(s, a)


def cmd_history(a) -> int:
    from . import history
    snaps = history.snapshots(_path(a.save))
    if not snaps:
        print("no history for %s (it's kept when a command overwrites the file)" % a.save)
        return 0
    for n, sn in enumerate(reversed(snaps), 1):
        print("%3d  %s  before: %-40s %d bytes" % (n, sn.when, sn.what, sn.size))
    print("\nleonida_forge undo %s   puts back #1 (the newest)" % a.save)
    return 0


def cmd_undo(a) -> int:
    from . import history
    if a.save.startswith("sg:"):
        print("error: Save Garage's downloads are never written, so there is nothing to undo")
        return 1
    try:
        sn = history.undo(a.save)
    except FileNotFoundError as e:
        print("error:", e)
        return 1
    print("put back the version from %s (before: %s)" % (sn.when, sn.what))
    return 0


def cmd_item(a) -> int:
    from . import catalog, itemedit
    s = load(a.save)
    found = itemedit.find_item(a.item)
    if not found:
        print("error: no item called %r (try 'inventory --find' for names, or give the 0x hash)" % a.item)
        return 1
    try:
        r = itemedit.pick_row(itemedit.candidates(s, a.who, found), a.row)
        ch = itemedit.set_quantity(s, r, a.qty, a.force)
    except itemedit.ItemEditError as e:
        print("error:", e)
        return 1
    name = catalog.get().item(r.item)
    if ch.old == ch.new:
        print("%s %s is already %d; nothing written" % (r.owner, name, ch.new))
        return 0
    lim = " (the game carries at most %d)" % ch.limit.most if ch.limit else ""
    print("%s %s: %d -> %d%s  [inventory %d, %s row %d]" % (r.owner, name, ch.old, ch.new, lim, r.inventory, r.collection, r.row))
    if ch.limit and ch.new > ch.limit.most:
        print("warning: above the limit; the game will cut it back to %d when it loads" % ch.limit.most)
    return _write_out(s, a)


def cmd_fill(a) -> int:
    from . import catalog, itemedit
    s = load(a.save)
    changes = itemedit.fill(s, a.who, a.kinds)
    if not changes:
        print("everything carried is already at its limit; nothing written")
        return 0
    cat = catalog.get()
    for ch in changes:
        print("%-6s %-26s %5d -> %d" % (ch.row.owner, cat.item(ch.row.item)[:26], ch.old, ch.new))
    return _write_out(s, a)


def cmd_limits(a) -> int:
    from . import limits
    print("%-24s %6s  %-7s %s" % ("Item", "Most", "Tested", "Source"))
    for l in limits.all_limits():
        print("%-24s %6d  %-7s %s" % (l.label, l.most, "yes" if l.tested else "seen", l.source))
    return 0


def cmd_bank(a) -> int:
    from . import moneyedit
    s = load(a.save)
    try:
        bank = moneyedit.find_bank(s)
        amount = bank.most if a.amount.lower() == "max" else int(a.amount.replace(",", "").replace("$", ""))
        rep = moneyedit.set_bank(s, amount, a.clear_stacks)
    except (moneyedit.MoneyEditError, ValueError) as e:
        print("error:", e)
        return 1
    print("BuckMe spendable: ${:,} -> ${:,}   (shown in BuckMe: ${:,} -> ${:,})".format(
        rep.old_spendable, rep.new_spendable, rep.old_shown, rep.new_shown))
    for line in rep.lines:
        print("  " + line)
    return _write_out(s, a)


def cmd_pack(a) -> int:
    from . import package
    try:
        r = package.pack(a.decrypted, a.edited, a.out, room=not a.no_room, slot=a.slot)
    except package.PackageError as e:
        print("error:", e)
        return 1
    print("packed %s (%d files, save %d bytes) -> %s" % (r["folder"], r["files"], r["save_bytes"], r["out"]))
    if r["moved"]:
        print("moved %s -> %s (folder, file, chives.json, param.sfo, container header)   (EXPERIMENTAL)" % r["moved"])
    if r["room"]:
        print("chives.dat: container file %d -> %d bytes (room for the edited save; the game reads only to its end)" % r["room"])
    print(NEXT)
    return 0


def cmd_unpack(a) -> int:
    import glob
    from . import package
    zips = []
    for z in a.encrypted:                       # Windows shells don't expand *: do it here
        zips.extend(sorted(glob.glob(z)) if any(c in z for c in "*?[") else [z])
    if not zips:
        print("error: no file matches %s" % " ".join(a.encrypted))
        return 1
    if len(zips) == 1 and not a.to:
        out_of = lambda z: a.out or os.path.splitext(z)[0] + "_raw"
    else:
        target = a.to or a.out or "raw"
        out_of = lambda z: target
    seen: dict[str, str] = {}
    status = 0
    for z in zips:
        try:
            names = package.image_names(z)
            clash = [n for n in names if n in seen]
            if clash:
                print("error: %s holds %s, which %s already gave; unpack them to different folders" % (z, clash[0], seen[clash[0]]))
                status = 1
                continue
            for p in package.unpack(z, out_of(z)):
                seen[os.path.basename(p)] = z
                print("raw image: %s (%d bytes)  <- %s" % (p, os.path.getsize(p), os.path.basename(z)))
        except package.PackageError as e:
            print("error: %s: %s" % (z, e))
            status = 1
    print("next: delete every GTA VI save on the PS5 (keep your backup), then send these files as they are")
    return status



def cmd_guns(a) -> int:
    from . import weapons
    s = load(a.save)
    for g in weapons.guns(s, a.who):
        if a.find and a.find.lower() not in g.name.lower():
            continue
        kit = g.active_kit
        others = [k.name for k in g.kits if k is not kit]
        print("%-6s %s%s" % (g.owner, g.name, "   [kit: %s]" % kit.name if kit and (others or a.find) else ""))
        if others:
            print("         other kits owned: %s" % ", ".join(others))
        for slot, parts in g.slots().items():
            shown = ["*" + p.name if p.equipped else p.name for p in parts]
            if len(parts) > 1 or a.find:
                print("         %-12s %s" % (weapons.slot_label(slot, parts), "  |  ".join(shown)))
    print("\n* = fitted. Slots with only one part owned are shown with --find <gun>.")
    return 0


def cmd_gun_fit(a) -> int:
    from . import weapons
    s = load(a.save)
    try:
        g, part, off = weapons.fit_part(s, a.who, a.gun, a.part)
    except weapons.WeaponEditError as e:
        print("error:", e)
        return 1
    if not off:
        print("%s's %s already has %s fitted; nothing written" % (a.who, g.name, part.name))
        return 0
    print("%s's %s: %s fitted (was: %s)" % (a.who, g.name, part.name, ", ".join(p.name for p in off)))
    return _write_out(s, a)


def cmd_gun_kit(a) -> int:
    from . import weapons
    s = load(a.save)
    try:
        g, new, old = weapons.switch_kit(s, a.who, a.gun, a.kit)
    except weapons.WeaponEditError as e:
        print("error:", e)
        return 1
    if new is old:
        print("already the active kit; nothing written")
        return 0
    print("%s's %s: kit %s -> %s" % (a.who, g.name, old.name, new.name))
    return _write_out(s, a)


def cmd_vehicles(a) -> int:
    from . import vehicles
    s = load(a.save)
    for c in vehicles.cars(s):
        r = c.record
        form = (r.plate() or ("?",))[0] if r else "-"
        print("%-20s plate %-12s record %-10s %-6s %s" % (c.model_label[:20], r.plate_text() if r else "-",
                                                          c.key or "-", form, c.place[:70]))
        if a.parts and r:
            for slot, names, stock in vehicles.fitted(r):
                print("      %-20s %s%s" % (slot, ", ".join(names), "" if not stock else "  (stock)"))
    print("\nPlates can be changed on 'garage' records (cars parked in a garage spot): leonida_forge plate SAVE <record> TEXT")
    return 0


def cmd_plate(a) -> int:
    from . import vehicles
    s = load(a.save)
    target = a.car
    if not target.isdigit():
        hits = [c for c in vehicles.cars(s) if c.record and target.lower() in c.model_label.lower()]
        if len(hits) != 1:
            print("error: %s; give the record number from 'vehicles'" % ("no car called %r" % target if not hits else
                  "several cars match: " + ", ".join("%s (%d)" % (c.model_label, c.key) for c in hits)))
            return 1
        target = str(hits[0].key)
    try:
        old, new, dropped = vehicles.set_plate(s, int(target), a.text)
    except vehicles.VehicleEditError as e:
        print("error:", e)
        return 1
    print("plate %s -> %s%s" % (old, new, "  (%d plate word(s) taken out of the build)" % dropped if dropped else ""))
    return _write_out(s, a)


def cmd_car_part(a) -> int:
    from . import vehicles
    s = load(a.save)
    try:
        if not a.option:
            car, slots = vehicles.part_options(s, a.car, a.slot)
            print("%s (record %d)" % (car.model_label, car.key))
            for suffix, label, opts in slots:
                print("  %s:" % label)
                for w, name, fitted, stock in opts:
                    print("     %s %-40s 0x%08x%s" % ("*" if fitted else " ", name[:40], w, "  stock" if stock else ""))
            return 0
        car, label, old, new, row = vehicles.set_part(s, a.car, a.slot, a.option)
    except vehicles.VehicleEditError as e:
        print("error:", e)
        return 1
    if old == new:
        print("%s already has %s; nothing written" % (car.model_label, new))
        return 0
    print("%s %s: %s -> %s%s   (EXPERIMENTAL, not tested on a PS5)" % (car.model_label, label, old, new,
                                                                     " (and its shop row)" if row else ""))
    return _write_out(s, a)


def cmd_gun_add(a) -> int:
    from . import armory, story
    s = load(a.save)
    donors = cars_saves(a.builds)
    have = armory.owned_guns(s, a.who)
    if a.all:
        rec, later = armory.recipes(donors), story.held_back(s, a.who)
        picks = sorted((g for g in rec if g not in have and g not in later and (rec[g].trusted or a.experimental)),
                       key=armory.label)
        wait = [g for g in rec if g in later and g not in have]
        if wait:
            print("%d longarms left out: Gear Up still has to sell Jason one" % len(wait))
    elif a.gun:
        try:
            picks = [armory.find_gun(n) for n in a.gun]
        except armory.ArmoryError as e:
            print("error:", e)
            return 1
    else:
        rec = armory.recipes(donors)
        print("%s has %d guns. Can be added:" % (a.who.title(), len(have)))
        for g in sorted((g for g in rec if g not in have), key=lambda g: (not rec[g].trusted, armory.label(g))):
            r = rec[g]
            print("   %-28s %2d parts   %s%s" % (armory.label(g), len(r.parts), r.source, "  (thrown: weapon wheel)" if r.thrown else ""))
        return 0
    for g in picks:
        try:
            log = armory.add_gun(s, a.who, g, donors, a.experimental)
        except armory.ArmoryError as e:
            print("skipped:", e)
            continue
        print("%s: %s%s%s%s -> %s" % (a.who.title(), log["gun"],
              " with %s and %d parts" % (log["kit"], log["parts"]) if log["kit"] != "-" else "",
              ", %d ammo" % log["ammo"] if log.get("ammo") else "",
              ", new in the compendium" if log["compendium"] else "", log["where"]))
    return _write_out(s, a)


def cmd_gun_finish(a) -> int:
    from . import armory
    s = load(a.save)
    try:
        g = armory.find_gun(a.gun)
    except armory.ArmoryError as e:
        print("error:", e)
        return 1
    have = armory.owned_guns(s, a.who)
    if g not in have:
        print("error: %s doesn't have the %s (gun-add first)" % (a.who.title(), armory.label(g)))
        return 1
    i, inv, weap, main, pg = armory._ctx(s, a.who)
    owned = {r["item"]: r["eq"] for r in armory._children(main, pg, have[g]["guid"])}
    kits = armory.kits_of(g)
    if not a.kit:
        print("%s's %s:" % (a.who.title(), armory.label(g)))
        for h, e in kits:
            print("   %s %-30s %s%s" % ("*" if owned.get(h) else ("+" if h in owned else " "), armory.label(h),
                  "standard" if e.get("b") else "finish", "  (owned)" if h in owned else ""))
        print("* equipped, + owned. Add: gun-finish SAVE --who %s \"%s\" \"<finish>\" (or --all)" % (a.who, armory.label(g)))
        return 0
    picks = [h for h, e in kits if h not in owned] if a.kit == ["all"] else []
    if not picks:
        for name in a.kit:
            hit = [h for h, e in kits if name.lower() in (armory.label(h).lower(), (e.get("n") or "").lower())]
            hit = hit or [h for h, e in kits if name.lower() in armory.label(h).lower()]
            if len(hit) != 1:
                print("error: %r matches %d kits of this gun" % (name, len(hit)))
                return 1
            picks.append(hit[0])
    for n, h in enumerate(picks):
        equip = not a.no_equip and n == len(picks) - 1          # the last one picked is the one in use
        try:
            log = armory.add_kit(s, a.who, g, h, cars_saves(a.builds), equip)
        except armory.ArmoryError as e:
            print("skipped:", e)
            continue
        print("%s: %s%s%s%s%s" % (log["gun"], log["kit"], " (equipped)" if log["equipped"] else "",
              ", %d parts" % log["parts"] if log["parts"] else "", ", unlock state 15" if log["unlock_15"] else "",
              (" (reward kit with its award%s)" % ("; PS5-tested" if log.get("ps5_tested") else "; experimental"))
              if log.get("reward") else ""))
    return _write_out(s, a)


def cars_saves(folder):
    from . import cars
    return cars.own_saves(folder) if folder else []


def _garment(text: str, who: str, save=None) -> int:
    """A garment by hash or name: an exact name first, then a part of one; owned ones first when a save is given."""
    from . import gamedata, outfits
    t = text.strip().lower().replace("0x", "")
    if re.fullmatch(r"[0-9a-f]{8}", t):
        return int(t, 16)
    db, names = gamedata.item_db(), gamedata.garment_labels()
    name = lambda h: (names.get(h) or db[h].get("t") or db[h].get("n") or "").lower()
    pool = [h for h, e in db.items() if e.get("k") in ("clothing", "piercing") and who[0].upper() in e.get("c", "LJ")]
    owned = set(outfits._wardrobe_slots(save, who)) if save is not None else set()
    for test in (lambda h: name(h) == t, lambda h: t in name(h)):
        for group in ([h for h in pool if h in owned], pool):
            hits = [h for h in group if test(h)]
            if len(hits) == 1:
                return hits[0]
            if len(hits) > 1:
                raise outfits.OutfitError("%r matches %d garments%s: %s" % (text, len(hits),
                                          " you own" if group is not pool else "",
                                          ", ".join(sorted(name(h) for h in hits)[:8])))
    raise outfits.OutfitError("no %s garment called %r" % (who.title(), text))


def cmd_outfits(a) -> int:
    from . import gamedata, outfits
    s = load(a.save)
    for who in ([a.who] if a.who else ["lucia", "jason"]):
        act = outfits.active(s, who)
        print("%s (wearing %s):" % (who.title(), "saved outfit %d" % (outfits.OUTFIT_SLOTS.index(act) + 1)
                                    if act in outfits.OUTFIT_SLOTS else "her/his own clothes"))
        for n, slot, rec in outfits.saved(s, who):
            k = outfits.kits(rec)
            name = "Outfit" if outfits.label(rec) == outfits.OUTFIT else ("0x%08x" % outfits.label(rec) if outfits.label(rec) else "")
            state = "hidden by the game" if slot == outfits.HIDDEN else ("empty" if outfits.is_empty(rec) else name)
            print("  %2d  %-18s %2d garments%s" % (n, state, len(k), "  <- worn" if slot == act else ""))
            if a.full and k:
                for g, st in k:
                    print("          %s" % (gamedata.garment_labels().get(g) or "0x%08x" % g))
    return 0


def cmd_outfit_save(a) -> int:
    from . import outfits
    s = load(a.save)
    try:
        if a.garment:
            log = outfits.build(s, a.who, [_garment(g, a.who, s) for g in a.garment])
        else:
            log = outfits.save_worn(s, a.who, not a.keep_wearing)
    except outfits.OutfitError as e:
        print("error:", e)
        return 1
    print("%s: saved outfit %d, %d garments%s" % (a.who.title(), log["number"], log["garments"],
          " (now worn, as the game does)" if log.get("worn") else ""))
    return _write_out(s, a)


def cmd_outfit_clear(a) -> int:
    from . import outfits
    s = load(a.save)
    try:
        log = outfits.clear(s, a.who, outfits.slot_by_number(a.number))
    except outfits.OutfitError as e:
        print("error:", e)
        return 1
    print("%s: outfit %d cleared (%d garments)" % (a.who.title(), log["number"], log["garments"]))
    return _write_out(s, a)


def cmd_outfit_copy(a) -> int:
    from . import outfits
    s = load(a.save)
    try:
        log = outfits.copy_outfit(load(a.source), a.who, outfits.slot_by_number(a.number), s, a.who)
    except outfits.OutfitError as e:
        print("error:", e)
        return 1
    print("%s: outfit %d of %s -> outfit %d (%d garments)" % (a.who.title(), a.number, a.source, log["number"], log["garments"]))
    return _write_out(s, a)


def cmd_trackers(a) -> int:
    from . import cars
    s = load(a.save)
    ts = cars.trackers(s)
    if not ts:
        print("no car has a tracker")
        return 0
    todo = []
    for t in ts:
        kinds = ", ".join(t["kinds"]) or "tracker row"
        print("%-18s %-22s %s" % (t["label"][:18], kinds, t["why"] or "can be removed"))
        if not t["why"] and (a.remove == ["all"] or any(x.lower() in t["label"].lower() for x in a.remove or [])):
            todo.append(t)
    if not a.remove:
        print("\nremove: trackers SAVE --remove all   (or --remove <model>)")
        return 0
    for t in todo:
        log = cars.remove_tracker(s, t["guid"])
        print("removed from the %s: %s%s" % (log["car"], ", ".join(log["removed"]) or "-",
              " and %d row(s)" % log["rows"] if log["rows"] else ""))
    if not todo:
        print("nothing removed")
        return 0
    return _write_out(s, a)


def cmd_properties(a) -> int:
    from . import properties
    s = load(a.save)
    cs = properties.choices(s)
    if not a.give:
        print("%d properties owned. Not owned:" % len(properties.owned(s)))
        for c in cs:
            print("  %08x  %-34s %-11s %s" % (c["id"], c["label"][:34], c["kind"],
                  "only with --experimental: " + c["why"] if c["experimental"] else "sold by Vice City Real Estate"))
        print("\ngive: properties SAVE --give <id|all> (EXPERIMENTAL: not tested on a PS5 by anyone yet)")
        return 0
    ids = [c["id"] for c in cs if not c["experimental"]] if a.give == ["all"] else [int(x, 16) for x in a.give]
    for pid in ids:
        try:
            log = properties.give(s, pid, a.experimental)
        except properties.PropertyError as e:
            print("skipped:", e)
            continue
        print("%s given (%d rows%s%s)" % (log["property"], log["rows"], ", counted" if log["counted"] else "",
              ", $0 purchase in the ledger" if isinstance(log["ledger"], dict) else ""))
    return _write_out(s, a)


def cmd_unlock_fix(a) -> int:
    from . import unlock
    s = load(a.save)
    n = unlock.fix_unlock_states(s)
    print("%d owned garments and %d weapon variants were at an unlock state the game hides" % (n["garments"], n["variants"]))
    return _write_out(s, a) if n["garments"] or n["variants"] else 0


def cmd_garages(a) -> int:
    from . import cars
    s = load(a.save)
    for g in cars.garages(s):
        free = g.free()
        note = "" if not g.ambient and g.kind in cars.KIND_ORDER else "  (experimental only)"
        print("0x%08x %-11s %s spots %d  taken %-7s free %s%s" % (g.prop, g.kind, "ambient" if g.ambient else "garage ",
              g.capacity, ",".join(map(str, sorted(g.taken))) or "-", ",".join(map(str, free)) or "-", note))
    return 0


def cmd_car_models(a) -> int:
    from . import cars
    donors = cars.own_saves(a.builds) if a.builds else []
    word = (a.find or "").lower()
    for m in sorted(cars.models().values(), key=lambda m: (m.cls, m.label)):
        if m.tag != "garage_seen" or (word and word not in m.label.lower() and word not in m.name.lower()):
            continue
        bs = cars.builds(m.model, donors)
        print("%-22s %-18s %-12s %s" % (m.label[:22], m.cls[:18], m.name, bs[0].source if bs else "-- no build --"))
    return 0


def cmd_car_add(a) -> int:
    from . import cars
    s = load(a.save)
    donors = cars.own_saves(a.builds) if a.builds else []
    garage = None
    if a.garage:
        hits = [g for g in cars.garages(s) if "%08x" % g.prop == a.garage.lower().replace("0x", "") and g.ambient == a.ambient]
        if not hits:
            print("error: no garage %s%s in this save (see: garages)" % (a.garage, " (ambient)" if a.ambient else ""))
            return 1
        garage = hits[0]
    for name in a.model:
        try:
            m = cars.find_model(name)
            log = cars.add_car(s, m, garage, a.spot, a.plate, donors, a.experimental)
        except (cars.CarError, ValueError) as e:
            print("error:", e)
            return 1
        print("%s -> property %s spot %d, plate %s, build: %s (%d parts)%s" % (log["model"], log["property"], log["spot"],
              log["plate"], log["build"], log["words"], ", " + ", ".join(log["children"]) if log["children"] else ""))
        if m.model in cars.CRASH_WHEN_CALLED:
            print("note:", cars.CALL_NOTE)
    return _write_out(s, a)


def cmd_wardrobe(a) -> int:
    from . import wardrobe
    s = load(a.save)
    for w in wardrobe.read(s, a.who):
        print("%s: %d garments owned, wearing %d" % (w.owner, len(w.garments), len(w.worn)))
        for g in w.worn:
            print("   wearing  %-22s %s" % (wardrobe.slot_kind(g.slot), wardrobe.garment_name(g.item)))
        if a.all or a.find:
            for g in sorted(w.garments, key=lambda n: (wardrobe.slot_kind(n.slot), wardrobe.garment_name(n.item))):
                nm = wardrobe.garment_name(g.item)
                if a.find and a.find.lower() not in nm.lower():
                    continue
                print("   %s %-22s %s  0x%08x" % ("*" if g.equipped else " ", wardrobe.slot_kind(g.slot), nm, g.item))
        saved = [o for o in w.outfits if o.saved and (o.kits or o.label)]
        print("   saved outfits: %d of 11 slots in use" % len(saved))
        for o in saved:
            print("      slot 0x%08x: %d garments%s" % (o.slot, len(o.kits), "  (wearing)" if o.worn else ""))
        print()
    return 0


def unlock_clothes(who: str) -> set[int]:
    from . import unlock
    return {int(e["id"], 16) for e in unlock.garment_choices(who, True, True)}


def cmd_clothes(a) -> int:
    from . import story, unlock
    s = load(a.save)
    if a.list is not None:
        from . import catalog
        have = unlock.owned(s, a.who)
        for e in unlock.garment_choices(a.who, a.story, a.every_color):
            name = catalog.get().item(int(e["id"], 16)) or e.get("n") or "?"
            if a.list and a.list.lower() not in name.lower() and a.list.lower() != (e.get("cat") or ""):
                continue
            print("%s %-9s %s  %s" % ("*" if int(e["id"], 16) in have else " ", e.get("cat") or "", e["id"], name))
        return 0
    try:
        if a.all:
            done = unlock.unlock_all_garments(s, a.who, a.story, a.every_color, a.anyway)
        else:
            done = unlock.give_garments(s, a.who, [int(x, 16) for x in a.items], anyway=a.anyway)
    except unlock.UnlockError as e:
        print("error: %s (--anyway writes it all the same)" % e)
        return 1
    print("%d garments added for %s" % (len(done), a.who))
    later = {} if a.anyway else {h: t for h, t in story.held_back(s, a.who).items() if h in unlock_clothes(a.who)}
    if a.all and later:
        print("%d left out: %s still to come" % (len(later), ", ".join(sorted(set(later.values())))))
    return _write_out(s, a) if done else 0


def cmd_hair(a) -> int:
    from . import rows, unlock, catalog
    s = load(a.save)
    choices = unlock.hair_choices(a.who)
    if not a.style:
        for e in choices:
            print("  %s  %s" % (e["id"], catalog.get().item(int(e["id"], 16))))
        return 0
    hits = [e for e in choices if a.style.lower() in (catalog.get().item(int(e["id"], 16)) or "").lower() or a.style.lower() == e["id"]]
    if len(hits) != 1:
        print("error: %d styles match %r (leave the style out to list them)" % (len(hits), a.style)); return 1
    old = rows.set_hair(s, a.who, int(hits[0]["id"], 16), rows.GuidCounter(s))
    if old is None:
        print("already that style"); return 0
    print("hair: %s -> %s" % (catalog.get().item(old), catalog.get().item(int(hits[0]["id"], 16))))
    return _write_out(s, a)


def cmd_tattoo(a) -> int:
    from . import rows, unlock
    s = load(a.save)
    if not a.name:
        for h, v in unlock.tattoo_choices(a.who):
            print("  %08x  %s" % (h, v[1]))
        return 0
    h = unlock.find_tattoo(a.who, a.name)
    if not rows.give_tattoo(s, a.who, h, rows.GuidCounter(s)):
        print("already has it"); return 0
    print("tattoo added and applied:", a.name)
    return _write_out(s, a)


def cmd_gun_parts(a) -> int:
    from . import unlock
    s = load(a.save)
    done = unlock.unlock_gun_parts(s, a.who)
    print("%d attachments added for %s's guns, as many as the game keeps on one" % (len(done), a.who))
    return _write_out(s, a) if done else 0


def cmd_repair(a) -> int:
    from . import armory, repair
    s = load(a.save)
    guns = repair.take_back_longarms(s)
    if guns:
        print("Jason: took back %d longarms, because Gear Up still has to sell him one" % len(guns))
    n = len(guns)
    for who in repair.WHO:
        todo = repair.overloaded(s, who)
        for g in todo:
            print("%s's %s: %s" % (who.title(), armory.label(g["gun"]), ", ".join(
                "%d %s" % (len(g[k]), what) for k, what in (("finishes", "finishes off"), ("off", "attachments off"), ("fit", "fitted")) if g[k])))
        if todo:
            repair.thin_out_guns(s, who)
        gone = list(repair.take_back_clothes(s, who).values())
        for title in sorted(set(gone)):
            print("%s: took back %d garments from %s" % (who.title(), gone.count(title), title))
        n += len(todo) + len(gone)
    if not n:
        print("nothing to repair")
        return 0
    return _write_out(s, a)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="leonida_forge", description="Leonida Forge %s, a GTA VI save editor for PS5 story saves. "
                                "Without a command it opens in your browser." % __version__)
    p.add_argument("--version", action="version", version="Leonida Forge " + __version__)
    p.set_defaults(fn=cmd_ui, port=None, no_open=False)
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")
    c = sub.add_parser("info", help="list the blocks in a decrypted save"); c.add_argument("save"); c.set_defaults(fn=cmd_info)
    c = sub.add_parser("verify", help="check the save rebuilds byte for byte"); c.add_argument("save"); c.set_defaults(fn=cmd_verify)
    c = sub.add_parser("dump", help="write the save as readable JSON"); c.add_argument("save"); c.add_argument("out"); c.set_defaults(fn=cmd_dump)
    c = sub.add_parser("get", help="show one value, e.g. code/vehicles"); c.add_argument("save"); c.add_argument("path"); c.set_defaults(fn=cmd_get)
    c = sub.add_parser("set", help="change one value"); c.add_argument("save"); c.add_argument("path"); c.add_argument("value")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_set)
    c = sub.add_parser("crack", help="find field names with a word list"); c.add_argument("save"); c.add_argument("wordlist")
    c.add_argument("--pairs", action="store_true", help="also try every two words joined")
    c.add_argument("--save-names", action="store_true", help="remember the hits in data/names.txt"); c.set_defaults(fn=cmd_crack)
    c = sub.add_parser("diff", help="list every field that differs between two saves"); c.add_argument("old"); c.add_argument("new")
    c.add_argument("--filter", help="only paths containing this text"); c.add_argument("--max", type=int, default=200); c.set_defaults(fn=cmd_diff)
    c = sub.add_parser("names", help="where names come from and how much of a save is named"); c.add_argument("save", nargs="?"); c.set_defaults(fn=cmd_names)
    from .ps5 import commands as ps5_commands
    ps5_commands.add(sub)
    c = sub.add_parser("inventory", help="items per character"); c.add_argument("save")
    c.add_argument("--who", help="Lucia, Jason or a 0x... inventory id"); c.add_argument("--type", choices=["items", "vehicles", "weapons", "clothes", "named"])
    c.add_argument("--find", help="only items whose name contains this"); c.set_defaults(fn=cmd_inventory)
    c = sub.add_parser("money", help="cash, bank and savings per character (spendable vs shown)"); c.add_argument("save")
    c.set_defaults(fn=cmd_money)
    c = sub.add_parser("stats", help="the game's counters (money spent, kills, ...)"); c.add_argument("save")
    c.add_argument("--find"); c.add_argument("--max", type=int, default=100); c.set_defaults(fn=cmd_stats)
    c = sub.add_parser("changes", help="what changed between two saves, in game terms"); c.add_argument("old"); c.add_argument("new")
    c.add_argument("--max", type=int, default=80); c.set_defaults(fn=cmd_changes)
    c = sub.add_parser("item", help="set how many of an item a character has (an existing row)")
    c.add_argument("save"); c.add_argument("who", help="Jason or Lucia"); c.add_argument("item", help="name, item id name or 0x hash")
    c.add_argument("qty", type=int); c.add_argument("--row", type=int, help="which row, when there are several")
    c.add_argument("--force", action="store_true", help="write a number above the game's limit anyway")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_item)
    c = sub.add_parser("fill", help="top up carried consumables and ammo to the game's limits (existing rows)")
    c.add_argument("save"); c.add_argument("--who", help="Jason or Lucia (default both)")
    c.add_argument("--kinds", choices=("all", "consumables", "ammo"), default="all")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_fill)
    c = sub.add_parser("limits", help="the most of each item the game lets a character carry"); c.set_defaults(fn=cmd_limits)
    c = sub.add_parser("bank", help="set the BuckMe balance the game will spend (or 'max')")
    c.add_argument("save"); c.add_argument("amount", help="dollars, or max")
    c.add_argument("--clear-stacks", action="store_true", help="also empty the extra stacks the game never spends")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_bank)
    c = sub.add_parser("pack", help="decrypted zip + edited save -> zip ready to encrypt")
    c.add_argument("decrypted", help="the decrypted zip or sdimg_ folder"); c.add_argument("edited"); c.add_argument("out")
    c.add_argument("--no-room", action="store_true", help="leave chives.dat exactly as decrypted")
    c.add_argument("--slot", type=int, help="pack it as another manual slot, 0-14 (experimental)")
    c.set_defaults(fn=cmd_pack)
    c = sub.add_parser("unpack", help="encrypted zip(s) -> the raw sdimg image(s) GarlicTransfer uploads")
    c.add_argument("encrypted", nargs="+"); c.add_argument("--to", help="one folder for all of them (default for several: raw)")
    c.set_defaults(out=None)
    c.set_defaults(fn=cmd_unpack)
    c = sub.add_parser("guns", help="guns, their kits and attachments (* = fitted)")
    c.add_argument("save"); c.add_argument("--who"); c.add_argument("--find", help="only guns whose name contains this")
    c.set_defaults(fn=cmd_guns)
    c = sub.add_parser("gun-fit", help="fit an attachment the character owns (moves the fitted mark)")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("gun"); c.add_argument("part")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_gun_fit)
    c = sub.add_parser("gun-kit", help="switch a gun to another kit (finish) it owns")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("gun"); c.add_argument("kit")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_gun_kit)
    c = sub.add_parser("vehicles", help="cars: model, plate, where they're parked (--parts: what's fitted)")
    c.add_argument("save"); c.add_argument("--parts", action="store_true"); c.set_defaults(fn=cmd_vehicles)
    c = sub.add_parser("plate", help="change a parked car's plate")
    c.add_argument("save"); c.add_argument("car", help="record number, or part of the model name"); c.add_argument("text")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_plate)
    c = sub.add_parser("car-part", help="list a car's part options, or fit one (experimental)")
    c.add_argument("save"); c.add_argument("car", help="record number or model name"); c.add_argument("slot", nargs="?")
    c.add_argument("option", nargs="?"); c.add_argument("-o", "--out", help="write here instead of over the save")
    c.set_defaults(fn=cmd_car_part)
    c = sub.add_parser("gun-add", help="give a character guns they don't have (found in the car's trunk); no gun: list")
    c.add_argument("save"); c.add_argument("gun", nargs="*"); c.add_argument("--who", required=True, choices=["lucia", "jason"])
    c.add_argument("--all", action="store_true", help="every gun with a game-written recipe the character lacks")
    c.add_argument("--experimental", action="store_true", help="also recipes seen only in editor-made saves")
    c.add_argument("--builds", help="a folder of your decrypted saves (the game's own recipes first)")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_gun_add)
    c = sub.add_parser("gun-finish", help="list a gun's kits and finishes, or add some (all: every one missing)")
    c.add_argument("save"); c.add_argument("gun"); c.add_argument("kit", nargs="*")
    c.add_argument("--who", required=True, choices=["lucia", "jason"])
    c.add_argument("--no-equip", action="store_true", help="keep the kit in use as it is")
    c.add_argument("--builds"); c.add_argument("-o", "--out", help="write here instead of over the save")
    c.set_defaults(fn=cmd_gun_finish)
    c = sub.add_parser("outfits", help="each character's 11 saved-outfit slots (--full: the garments)")
    c.add_argument("save"); c.add_argument("--who", choices=["lucia", "jason"]); c.add_argument("--full", action="store_true")
    c.set_defaults(fn=cmd_outfits)
    c = sub.add_parser("outfit-save", help="save what a character wears as an outfit (the game's own action), or one of "
                                           "named garments the character owns")
    c.add_argument("save"); c.add_argument("garment", nargs="*", help="garment names or hashes (none: what's worn now)")
    c.add_argument("--who", required=True, choices=["lucia", "jason"])
    c.add_argument("--keep-wearing", action="store_true", help="don't switch to the new outfit (the game does)")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_outfit_save)
    c = sub.add_parser("outfit-clear", help="empty a saved-outfit slot (by its number in 'outfits')")
    c.add_argument("save"); c.add_argument("number", type=int); c.add_argument("--who", required=True, choices=["lucia", "jason"])
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_outfit_clear)
    c = sub.add_parser("outfit-copy", help="copy a saved outfit from another save of yours (same character)")
    c.add_argument("save"); c.add_argument("source"); c.add_argument("number", type=int)
    c.add_argument("--who", required=True, choices=["lucia", "jason"])
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_outfit_copy)
    c = sub.add_parser("trackers", help="cars with a tracker; --remove all|<model> takes it out of parked cars")
    c.add_argument("save"); c.add_argument("--remove", nargs="+"); c.add_argument("-o", "--out", help="write here instead of over the save")
    c.set_defaults(fn=cmd_trackers)
    c = sub.add_parser("properties", help="properties not owned; --give <id|all> (experimental)")
    c.add_argument("save"); c.add_argument("--give", nargs="+"); c.add_argument("--experimental", action="store_true")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_properties)
    c = sub.add_parser("unlock-fix", help="show owned garments and weapon variants the game would hide (unlock state 0)")
    c.add_argument("save"); c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_unlock_fix)
    c = sub.add_parser("garages", help="the garages a save owns, their spots and which are free")
    c.add_argument("save"); c.set_defaults(fn=cmd_garages)
    c = sub.add_parser("car-models", help="the cars that can be added, and where each one's build comes from")
    c.add_argument("--find"); c.add_argument("--builds", help="a folder of your decrypted saves to take builds from")
    c.set_defaults(fn=cmd_car_models)
    c = sub.add_parser("car-add", help="park new cars in free garage spots (no money spent)")
    c.add_argument("save"); c.add_argument("model", nargs="+", help="model names, e.g. \"Asterope GZ\" Banshee")
    c.add_argument("--garage", help="a property id from 'garages' (default: the first free spot, as Save Garage picks)")
    c.add_argument("--ambient", action="store_true", help="the property's ambient garage (experimental)")
    c.add_argument("--spot", type=int); c.add_argument("--plate", default="LEO  FRG")
    c.add_argument("--builds", help="a folder of your decrypted saves: a car the game built there is copied exactly")
    c.add_argument("--experimental", action="store_true", help="allow ambient garages and impound lots")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_car_add)
    c = sub.add_parser("wardrobe", help="what each character wears, owns (--all) and has saved")
    c.add_argument("save"); c.add_argument("--who"); c.add_argument("--all", action="store_true"); c.add_argument("--find")
    c.set_defaults(fn=cmd_wardrobe)
    c = sub.add_parser("clothes", help="give garments, or every garment (--all); --list [word] shows the choices")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("items", nargs="*", help="item hashes")
    c.add_argument("--all", action="store_true"); c.add_argument("--list", nargs="?", const="")
    c.add_argument("--no-story", dest="story", action="store_false", help="leave out story-only garments (included by default)")
    c.add_argument("--every-color", action="store_true", help="also the colors only seen in edited saves (PS5-tested)")
    c.add_argument("--anyway", action="store_true", help="also what an unfinished mission still has to give or sell (it can get stuck)")
    c.add_argument("-o", "--out"); c.set_defaults(fn=cmd_clothes)
    c = sub.add_parser("hair", help="change a character's hairstyle (no style: list them)")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("style", nargs="?"); c.add_argument("-o", "--out")
    c.set_defaults(fn=cmd_hair)
    c = sub.add_parser("tattoo", help="add and apply a tattoo (no name: list them)")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("name", nargs="?"); c.add_argument("-o", "--out")
    c.set_defaults(fn=cmd_tattoo)
    c = sub.add_parser("repair", help="take back what a bulk edit added that the game never writes: extra attachments, and "
                                      "clothes an unfinished mission still has to give")
    c.add_argument("save"); c.add_argument("-o", "--out"); c.set_defaults(fn=cmd_repair)
    c = sub.add_parser("gun-parts", help="attachments for each gun the character owns, as many as the game keeps on one")
    c.add_argument("save"); c.add_argument("who"); c.add_argument("-o", "--out"); c.set_defaults(fn=cmd_gun_parts)
    c = sub.add_parser("apply", help="apply a recipe file of edits in one go (all or nothing)")
    c.add_argument("save"); c.add_argument("recipe"); c.add_argument("--dry-run", action="store_true", help="show, don't write")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_apply)
    c = sub.add_parser("prepare", help="decrypted zip + recipe -> zip ready to encrypt (edits, check and pack in one go)")
    c.add_argument("decrypted"); c.add_argument("recipe"); c.add_argument("out")
    c.add_argument("--slot", type=int, help="as another manual slot, 0-14 (experimental)")
    c.add_argument("--no-room", action="store_true"); c.set_defaults(fn=cmd_prepare)
    c = sub.add_parser("clock", help="the game clock when the save loads (experimental)")
    c.add_argument("save"); c.add_argument("time", help="HH:MM or HH:MM:SS")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_clock)
    c = sub.add_parser("position", help="show, set (X Y Z) or copy (--from SAVE) where the character stands (experimental)")
    c.add_argument("save"); c.add_argument("xyz", nargs="*"); c.add_argument("--from", dest="copy_from")
    c.add_argument("-o", "--out", help="write here instead of over the save"); c.set_defaults(fn=cmd_position)
    c = sub.add_parser("check", help="health check: the rules the game keeps when it writes a save")
    c.add_argument("save"); c.set_defaults(fn=cmd_check)
    c = sub.add_parser("history", help="earlier versions kept when a command overwrote the save")
    c.add_argument("save"); c.set_defaults(fn=cmd_history)
    c = sub.add_parser("undo", help="put back the version before the last overwrite")
    c.add_argument("save"); c.set_defaults(fn=cmd_undo)
    c = sub.add_parser("example", help="write the made-up example save to a file, to try commands on")
    c.add_argument("out"); c.set_defaults(fn=cmd_example)
    c = sub.add_parser("ui", help="open the editor in your browser (the same as no command)")
    c.add_argument("--port", type=int, help="use this port (default: 7290, or the next free one)")
    c.add_argument("--no-open", action="store_true", help="don't open the browser"); c.set_defaults(fn=cmd_ui)
    c = sub.add_parser("sg", help="saves Save Garage downloaded (use sg:latest/SARC0000 as a save anywhere)")
    sgs = c.add_subparsers(dest="sgcmd", required=True)
    c2 = sgs.add_parser("list", help="list Save Garage's decrypted downloads"); c2.set_defaults(fn=cmd_sg_list)
    a = p.parse_args(argv)
    a.argv_words = list(argv if argv is not None else sys.argv[1:])[:1] + [x for x in (argv if argv is not None else sys.argv[1:])[2:] if not x.startswith("-")][:4]
    try:
        return a.fn(a)
    except BrokenPipeError:                  # output cut short by a pager or head
        return 0
    except FileNotFoundError as e:
        print("error:", e.strerror and "%s: %s" % (e.strerror, e.filename) or e)
        return 1
    except (RowError, UnlockError) as e:     # an edit this save can't take; nothing was written
        print("error:", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
