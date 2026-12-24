"""Money, read two ways: the currency items themselves, and the stats the game mirrors them into.

Model (Save Garage's engine/money.py documents it; checked again on "The End of the Road"):
  Money is the item currency_cash; its quantity is the amount. Each money row sits in a money box, and the box
  hangs under an account item: bank_checking (BuckMe), bank_savings (Family Savings), wallet (cash),
  property_storage (stashes), or 0x72151ac3 (pending deposits). Parents are found through ParentGuidIndices ->
  ParentGuids -> the parent row's Guid.
  Bank (checking) and savings are one account each, SHARED by Lucia and Jason; their items sit in one inventory
  (Lucia's, 0xc0000002, in saves seen so far). Each character's mirror stat holds the balance as of the last time
  that character used it, so the two can differ.
  The game spends only the FIRST money row of each box, so extra rows (stacks) show in BuckMe but may not be money
  the game will spend. The stats moneyownednowbank / pocket / savings / stash are the game's own figures.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field as dfield

from . import catalog
from .inventory import INVENTORY_BLOCK, owner_name
from .jsav import Jsav
from .joaat import joaat
from .stats import all_stats
from .tables import column, field

M32 = 0xFFFFFFFF
CASH = joaat("currency_cash")
ACCOUNTS = {joaat("bank_checking"): "bank (BuckMe)", joaat("bank_savings"): "savings", joaat("wallet"): "cash",
            joaat("property_storage"): "stash", 0x72151AC3: "pending deposits"}
MIRRORS = {"moneyownednowpocket": "cash", "moneyownednowbank": "bank (BuckMe)", "moneyownednowsavings": "savings",
           "moneyownednowstash": "stash", "moneyownednow": "cash + bank"}


@dataclass
class Box:
    box: int
    rows: list[int] = dfield(default_factory=list)   # quantities, in save order

    @property
    def spendable(self) -> int:
        return self.rows[0] if self.rows else 0      # the game spends only the first row

    @property
    def total(self) -> int:
        return sum(self.rows)


@dataclass
class Account:
    owner: str
    kind: str
    boxes: dict[int, Box] = dfield(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(b.total for b in self.boxes.values())

    @property
    def spendable(self) -> int:
        return sum(b.spendable for b in self.boxes.values())

    @property
    def stacks(self) -> int:
        return sum(1 for b in self.boxes.values() for q in b.rows[1:] if q)


def accounts(save: Jsav) -> list[Account]:
    out: dict[tuple[str, str], Account] = {}
    for inv in field(save.block(INVENTORY_BLOCK).payload, "Inventories") or []:
        iid = field(inv, "InventoryId")
        owner = owner_name(int(iid)) if iid is not None else "?"
        main = inv.get("$0xfc8f2620")
        if main is None:
            continue
        guids, parents = column(main, "Guids"), column(main, "ParentGuidIndices")
        ids, qty = [x & M32 for x in column(main, "ItemIds")], column(main, "Quantities")
        pguids = column(inv, "ParentGuids")
        row_of = {g: i for i, g in enumerate(guids)}

        def parent(i):
            p = parents[i] if i < len(parents) else -1
            return row_of.get(pguids[p]) if 0 <= p < len(pguids) else None

        for i, item in enumerate(ids):
            if item != CASH:
                continue
            box_row = parent(i)
            acct_row, kind, j = None, None, box_row
            for _ in range(4):                              # climb to the account
                if j is None:
                    break
                if ids[j] in ACCOUNTS:
                    acct_row, kind = j, ACCOUNTS[ids[j]]
                    break
                j = parent(j)
            if kind is None and box_row is not None and ids[box_row] in ACCOUNTS:
                kind = ACCOUNTS[ids[box_row]]
            kind = kind or "other"
            box_id = ids[box_row] if box_row is not None and box_row != acct_row else 0
            acct = out.setdefault((owner, kind), Account(owner, kind))
            acct.boxes.setdefault(box_id, Box(box_id)).rows.append(int(qty[i]))
    return sorted(out.values(), key=lambda a: (a.owner, a.kind))


def mirrors(save: Jsav) -> dict[tuple[str, str], int]:
    """(owner, what) -> the game's own money stat."""
    names = {joaat(n): label for n, label in MIRRORS.items()}
    owners = catalog.OWNER_SCOPES
    out = {}
    for r in all_stats(save):
        if r.base in names and r.qualifier == 0:
            out[(owners.get(r.owner, "0x%08x" % r.owner), names[r.base])] = int(r.value)
    return out
