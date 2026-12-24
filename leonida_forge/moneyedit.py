"""Set the BuckMe (checking) balance the game will actually spend.

How the game keeps it (Save Garage's engine/money.py found this on PS5s; our saves agree, see money.py):
  bank_checking -> its own money boxes -> currency_cash rows. Checking's own boxes, in the order the game fills them
  (box item, capacity): 0x26457c8e 15,000 / 0x33894998 85,000 / 0x00fc0216 400,000 / 0xdb44180c 1,500,000, one box per
  BuckMe tier the story has reached. The game spends only the FIRST money row of each box, so the most a bank can hold
  is the capacity of the boxes the save has. Rows after the first ("stacks") show in BuckMe but aren't spent.

What changes (and nothing else):
  1. the first money row of each own box, filled in the game's order up to the amount;
  2. optionally the stacks: with clear_stacks every extra row under an own box is set to 0, so BuckMe shows the real
     balance again (Save Garage leaves emptied rows in place at 0 the same way);
  3. moneyownednowbank and moneyownednow (the game's own figures) of each character whose bank figure is the current
     spendable balance; a character whose figure is stale (from the last time they used the bank) is left alone;
  4. the newest checking-ledger entry (ScriptBankLedger), whose balance is what BuckMe shows (spendable + stacks):
     its balance becomes the new total and its amount moves by the same difference, so the history still adds up.

Not yet tested on a PS5. The item edit that was (itemedit.py) changes one Quantities value the same way step 1 does.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dfield

from . import rawjson, stats
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav
from .joaat import joaat
from .money import CASH
from .tables import column, field, raw_column

M32 = 0xFFFFFFFF
CHECKING = joaat("bank_checking")
OWN_BOXES = ((0x26457C8E, 15000), (0x33894998, 85000), (0x00FC0216, 400000), (0xDB44180C, 1500000))
LEDGER_BLOCK = 0x6296C122
K_ENTRY, K_OWNER, K_DELTA, K_BALANCE = "$0x9d8e7980", "$0x6d0bd92f", "$0xa662d8be", "$0x818f6f6d"
LEDGER_CHECKING = "$0x1e1e8a08"
PROTAGONISTS = (0xC0000002, 0xC0000003)
STAT_BANK, STAT_COMBINED = joaat("moneyownednowbank"), joaat("moneyownednow")


class MoneyEditError(Exception):
    pass


@dataclass
class OwnBox:
    box: int
    capacity: int
    rows: list[int]                    # row indices of its money rows, in save order (rows[0] is spent)


@dataclass
class Bank:
    inventory: int
    boxes: list[OwnBox]                # own boxes present, in fill order
    qty: list                          # the main list's Quantities column (edited in place)

    def amount(self, row: int) -> int:
        v = self.qty[row]
        return int(v.value()) if isinstance(v, rawjson.RawNumber) else int(v)

    @property
    def spendable(self) -> int:
        return sum(self.amount(b.rows[0]) for b in self.boxes if b.rows)

    @property
    def stacks(self) -> int:
        return sum(self.amount(r) for b in self.boxes for r in b.rows[1:])

    @property
    def most(self) -> int:
        return sum(b.capacity for b in self.boxes if b.rows)


@dataclass
class Report:
    old_spendable: int
    new_spendable: int
    old_shown: int
    new_shown: int
    lines: list[str] = dfield(default_factory=list)


def find_bank(save: Jsav) -> Bank:
    invs = field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []
    for n, inv in enumerate(invs):
        main = inv.get("$0xfc8f2620")
        if main is None:
            continue
        ids = [x & M32 for x in column(main, "ItemIds")]
        if CHECKING not in ids:
            continue
        guids, parents, pguids = column(main, "Guids"), column(main, "ParentGuidIndices"), column(inv, "ParentGuids")
        row_of = {g: i for i, g in enumerate(guids)}

        def parent(i):
            p = parents[i] if i < len(parents) else -1
            return row_of.get(pguids[p]) if 0 <= p < len(pguids) else None

        acct = ids.index(CHECKING)
        boxes = []
        for box_item, cap in OWN_BOXES:
            box_rows = [i for i, it in enumerate(ids) if it == box_item and parent(i) == acct]
            if len(box_rows) > 1:
                raise MoneyEditError("checking has two 0x%08x boxes; not a layout the game writes" % box_item)
            if box_rows:
                money = [i for i, it in enumerate(ids) if it == CASH and parent(i) == box_rows[0]]
                boxes.append(OwnBox(box_item, cap, money))
        qty = raw_column(main, "Quantities")
        if qty is None:
            raise MoneyEditError("the inventory has no Quantities column")
        if not any(b.rows for b in boxes):
            raise MoneyEditError("checking has no money rows in its own boxes")
        return Bank(n, boxes, qty)
    raise MoneyEditError("no bank_checking account in this save")


def _ledger_newest(save: Jsav):
    try:
        blk = save.block(LEDGER_BLOCK, "script")
    except KeyError:
        return None, None
    node = blk.tree
    for k in ("$0x24d043f2", "$0x6296c122", "$0x45a134ec", LEDGER_CHECKING):
        node = node.get(k) if isinstance(node, rawjson.Obj) else None
        if node is None:
            return blk, None
    own = [e for e in node if isinstance(e, rawjson.Obj) and e.get(K_OWNER) is not None
           and int(e.get(K_OWNER)) in PROTAGONISTS]
    if not own:
        return blk, None
    return blk, max(own, key=lambda e: int(e.get(K_ENTRY)))


def _set_field(obj: rawjson.Obj, key: str, value: int) -> None:
    i = obj.index_of(key)
    obj[i] = (key, rawjson.number(int(value)))


def set_bank(save: Jsav, amount: int, clear_stacks: bool = False) -> Report:
    bank = find_bank(save)
    if amount < 0:
        raise MoneyEditError("the balance can't be negative")
    if amount > bank.most:
        raise MoneyEditError("this save's BuckMe tier holds at most ${:,} that the game will spend (its own boxes); "
                             "the game cuts anything more back when it loads".format(bank.most))
    old_sp, old_stacks = bank.spendable, bank.stacks
    rep = Report(old_sp, amount, old_sp + old_stacks, 0)

    left = amount
    for b in bank.boxes:
        if not b.rows:
            continue
        put = min(b.capacity, left)
        left -= put
        if bank.amount(b.rows[0]) != put:
            rep.lines.append("box 0x%08x first row: %d -> %d" % (b.box, bank.amount(b.rows[0]), put))
            bank.qty[b.rows[0]] = rawjson.number(put)
        if clear_stacks:
            cleared = 0
            for r in b.rows[1:]:
                if bank.amount(r):
                    bank.qty[r] = rawjson.number(0)
                    cleared += 1
            if cleared:
                rep.lines.append("box 0x%08x: %d extra stacks set to 0" % (b.box, cleared))
    save.block(INVENTORY_BLOCK).touch()
    rep.new_shown = amount + bank.stacks

    delta = amount - old_sp
    by_owner: dict[int, dict[int, stats.Stat]] = {}
    for s in stats.all_stats(save):
        if s.qualifier == 0 and s.base in (STAT_BANK, STAT_COMBINED):
            by_owner.setdefault(s.owner, {})[s.base] = s
    for owner, st in sorted(by_owner.items()):
        b = st.get(STAT_BANK)
        if b is None or int(b.value) != old_sp:
            continue                                    # a stale figure: the game left it, so do we
        stats.set_value(save, b, amount)
        rep.lines.append("stat moneyownednowbank (owner 0x%08x): %d -> %d" % (owner, old_sp, amount))
        c = st.get(STAT_COMBINED)
        if c is not None:
            stats.set_value(save, c, int(c.value) + delta)
            rep.lines.append("stat moneyownednow (owner 0x%08x): %d -> %d" % (owner, int(c.value), int(c.value) + delta))

    blk, newest = _ledger_newest(save)
    if newest is not None:
        bal, d = int(newest.get(K_BALANCE)), int(newest.get(K_DELTA))
        if bal != rep.old_shown:
            rep.lines.append("ledger: newest balance %d didn't match BuckMe's %d; set to the new figure anyway" % (bal, rep.old_shown))
        _set_field(newest, K_DELTA, d + rep.new_shown - bal)
        _set_field(newest, K_BALANCE, rep.new_shown)
        blk.touch()
        rep.lines.append("ledger entry %s: balance %d -> %d" % (newest.get(K_ENTRY), bal, rep.new_shown))
    else:
        rep.lines.append("ledger: no checking entry found (left alone)")
    return rep
