"""A save's health check: the rules the game keeps when it writes a save, checked one by one.

Severity:
  error  the game never writes this; a save like it may not load, or may lose items (fix before sending to a PS5)
  warn   unusual, or something the game will change on load (a quantity above its limit is cut back)
  info   worth knowing, harmless

What is checked (each rule says where it comes from):
  file       the save rebuilds byte for byte (our parser)
  columns    every column of a list has the same length (game-written saves, all of them)
  guids      no Guid is used twice in an inventory (Save Garage: "inventory_damaged")
  parents    every ParentGuidIndices value is -1 or points into ParentGuids, and every ParentGuids entry is the Guid
             of a row (Save Garage)
  items      Items lists every row exactly once as (row << 4) | list number, and nothing else; its size stays under
             5,492 (the most known in a save the game wrote and nobody edited, Save Garage's money.py)
  limits     carried consumables and ammo at or under their limits (our PS5 test: the game cuts higher values)
  guns       at most one fitted part per attachment slot, one active kit per gun (game-written saves: 242 of 242), and no
             more attachments than the game keeps on one gun (repair.py)
  story      no clothes that a mission still has to give (repair.py, story.py)
  wardrobe   at most one worn garment per wardrobe slot
  vehicles   every record's layout and CRC-32; every car's SaveKey names an existing record
  money      the BuckMe balance agrees with the newest ledger entry (BuckMe shows the ledger's figure)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from . import limits
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .tables import column, field
from .tree import LISTS, inventories

ITEMS_MOST = 5492
LIST_NUMBER = {key: n for n, key in enumerate(LISTS, 1)}          # main 1, vehicles 2, weapons 3, wardrobe 4, character 5


@dataclass
class Finding:
    severity: str
    area: str
    text: str


def new_errors(before: Jsav, after: Jsav) -> list[Finding]:
    """The errors `after` has that `before` didn't: what an edit broke, not what was there already."""
    old = {(f.area, f.text) for f in check(before) if f.severity == "error"}
    return [f for f in check(after) if f.severity == "error" and (f.area, f.text) not in old]


def check(save: Jsav, original: bytes | None = None) -> list[Finding]:
    out: list[Finding] = []
    add = lambda sev, area, text: out.append(Finding(sev, area, text))

    data = save.build()
    if original is not None and data != original:
        add("error", "file", "the save doesn't rebuild byte for byte")
    elif Jsav.parse(data).build() != data:
        add("error", "file", "the save doesn't rebuild byte for byte")

    invs = field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []
    trees = inventories(save)
    for inv, tree in zip(invs, trees):
        who = "%s (inventory %d)" % (tree.owner, tree.index)
        for key, name in LISTS.items():
            c = inv.get(key)
            if c is None:
                continue
            lengths = {k: len(column(c, k)) for k, _ in c}
            if len(set(lengths.values())) > 1:
                add("error", "columns", "%s %s list: columns of different lengths %s" % (who, name, sorted(set(lengths.values()))))
        dup = [g for g, n in Counter(n.guid for n in tree.nodes).items() if n > 1]
        if dup:
            add("error", "guids", "%s: %d Guid(s) used twice" % (who, len(dup)))
        pg = column(inv, "ParentGuids")
        bad_idx = 0
        for key in LISTS:
            c = inv.get(key)
            if c is not None:
                bad_idx += sum(1 for p in column(c, "ParentGuidIndices") if not (p == -1 or 0 <= p < len(pg)))
        if bad_idx:
            add("error", "parents", "%s: %d row(s) point past the end of ParentGuids" % (who, bad_idx))
        guids = {n.guid for n in tree.nodes}
        dangling = sum(1 for g in pg if (g & 0xFFFFFFFFFFFFFFFF) not in guids)
        if dangling:
            add("error", "parents", "%s: %d ParentGuids entr(y/ies) name no row" % (who, dangling))
        used = {n.parent for n in tree.nodes if n.parent is not None}
        idle = sum(1 for g in pg if (g & 0xFFFFFFFFFFFFFFFF) not in used)
        if idle:
            add("warn", "parents", "%s: %d ParentGuids entr(y/ies) with no row under them" % (who, idle))
        items = column(inv, "Items")
        want = Counter(((n.index << 4) | LIST_NUMBER[n.list_key]) for n in tree.nodes)
        have = Counter(items)
        missing, extra = want - have, have - want
        if missing:
            add("error", "items", "%s: %d row(s) not listed in Items (the game ignores them)" % (who, sum(missing.values())))
        if extra:
            add("error", "items", "%s: %d Items entr(y/ies) for no row, or listed twice" % (who, sum(extra.values())))
        if len(items) > ITEMS_MOST:
            add("warn", "items", "{} holds {:,} things. {:,} is the most we know a PS5 has loaded.".format(
                tree.owner, len(items), ITEMS_MOST))
        for n in tree.nodes:
            lim = limits.for_item(n.item)
            if lim and n.list == "main" and n.quantity > lim.most and tree.owner in ("Lucia", "Jason"):
                add("warn", "limits", "%s: %s %d, above the %d the game keeps (cut back on load)" % (who, lim.label, n.quantity, lim.most))
            if n.quantity < 0:
                add("warn", "items", "%s: %s holds %d" % (who, n.name, n.quantity))

    from . import weapons
    for g in weapons.guns(save):
        on = sum(k.equipped for k in g.kits)
        if g.kits and on != 1:
            add("warn", "guns", "%s's %s: %d active kits" % (g.owner, g.name, on))
        for slot, parts in g.slots().items():
            if sum(p.equipped for p in parts) > 1:
                add("error", "guns", "%s's %s: %d parts fitted in one slot (%s)" % (
                    g.owner, g.name, sum(p.equipped for p in parts), weapons.slot_label(slot, parts)))

    from . import repair, story
    some = lambda n, what: "{:,} {}{}".format(n, what, "" if n == 1 else "s")
    full = [g for who in repair.WHO for g in repair.crowded_guns(save, who) if g["off"] or g["finishes"]]
    if full:
        what = " or ".join(x for x, k in (("attachments", "off"), ("finishes", "finishes")) if any(g[k] for g in full))
        add("warn", "guns", "%s more %s than the game keeps on one. Games have crashed over that. Quick edits can take them off."
            % ("1 gun has" if len(full) == 1 else "%d guns have" % len(full), what))
    back = [title for who in repair.WHO for title in repair.clothes_back(save, who).values()]
    early = [title for title in back if title != repair.STORES]
    if early:
        add("warn", "story", "The wardrobes already hold %s from %s. Players got stuck there. Quick edits can take them back."
            % (some(len(early), "garment"), " and ".join(sorted(set(early)))))
    if len(back) > len(early):
        ahead = story.shopping_ahead(save)
        add("warn", "story", "The wardrobes hold %s from the stores, and %s still to come. Players who owned them all got stuck "
            "there. Quick edits can take them back." % (some(len(back) - len(early), "garment"),
                                                        " and ".join(ahead) + (" are" if len(ahead) > 1 else " is")))
    guns = repair.longarms(save)
    if guns:
        add("warn", "story", "Jason owns %d shotguns, rifles and launchers, and Gear Up is still to come. A player who owned "
            "them all got stuck there. Quick edits can take them back." % len(guns))

    from . import wardrobe
    for w in wardrobe.read(save):
        per = Counter(g.slot for g in w.worn)
        for slot, n in per.items():
            if n > 1:
                add("warn", "wardrobe", "%s wears %d garments at %s" % (w.owner, n, wardrobe.slot_kind(slot)))

    from . import vehicles
    try:
        recs = vehicles.records(save)
    except KeyError:
        recs = {}
    for r in recs.values():
        if not r.crc_ok:
            add("error", "vehicles", "record %d: CRC-32 doesn't match its bytes" % r.id)
        elif r.tlvs() is None:
            add("warn", "vehicles", "record %d: not laid out the known way" % r.id)
    for c in vehicles.cars(save):
        if c.key and c.key not in recs:
            add("error", "vehicles", "%s: SaveKey %d names no record" % (c.model_label, c.key))

    from . import moneyedit
    try:
        bank = moneyedit.find_bank(save)
        _, newest = moneyedit._ledger_newest(save)
        shown = bank.spendable + bank.stacks
        if newest is not None and int(newest.get(moneyedit.K_BALANCE)) != shown:
            add("warn", "money", "BuckMe holds ${:,} but the newest ledger entry says ${:,}".format(
                shown, int(newest.get(moneyedit.K_BALANCE))))
        if bank.stacks:
            add("info", "money", "BuckMe shows ${:,} more than the game lets anyone spend, from an earlier edit.".format(bank.stacks))
    except moneyedit.MoneyEditError as e:
        add("info", "money", str(e))

    if not any(f.severity in ("error", "warn") for f in out):
        add("info", "summary", "nothing out of the ordinary")
    return out
