"""The stats block ($0x0635cbd9): the game's counters (money spent, kills, items taken, ...).

Layout (confirmed): typed tables IntData, UInt8/16/32/64Data, Int64Data, FloatData, BoolData, StringData.
Each row is (baseIds[i], itemIds[i], scopes[i]) -> DataValues[i], where the three are indices into
UniqueBaseIds / UniqueItemIds / UniqueScopes, which hold the joaat hashes. A stat is named by
(base, qualifier, owner) hashes, e.g. ("spent", Zombix, Total) = "SPENT ON ZOMBIX".
"""

from __future__ import annotations

from dataclasses import dataclass

from . import catalog
from .jsav import Jsav
from .tables import column, field, raw_column

STATS_BLOCK = 0x0635CBD9
TABLES = ("IntData", "UInt8Data", "UInt16Data", "UInt32Data", "Int64Data", "UInt64Data", "FloatData", "BoolData", "StringData")
M32 = 0xFFFFFFFF


@dataclass
class Stat:
    table: str
    row: int
    base: int
    qualifier: int
    owner: int
    value: object

    @property
    def label(self) -> str:
        return catalog.get().stat_label(self.base, self.qualifier, self.owner)


def all_stats(save: Jsav) -> list[Stat]:
    p = save.block(STATS_BLOCK).payload
    ub, uq, uo = column(p, "UniqueBaseIds"), column(p, "UniqueItemIds"), column(p, "UniqueScopes")
    out = []
    for name in TABLES:
        t = field(p, name)
        if t is None:
            continue
        b, q, o, v = column(t, "baseIds"), column(t, "itemIds"), column(t, "scopes"), column(t, "DataValues")
        for i in range(min(len(b), len(q), len(o), len(v))):
            out.append(Stat(name, i, ub[b[i]] & M32, uq[q[i]] & M32, uo[o[i]] & M32, v[i]))
    return out


def set_value(save: Jsav, stat: Stat, value) -> None:
    """Change one stat's value in place (same table, same row)."""
    from . import rawjson
    blk = save.block(STATS_BLOCK)
    col = raw_column(field(blk.payload, stat.table), "DataValues")
    if col is None:
        raise ValueError("stat table %s has no values" % stat.table)
    old = col[stat.row]
    col[stat.row] = (value if isinstance(value, bool) else rawjson.number(value)) if isinstance(old, (rawjson.RawNumber, bool)) else value
    blk.touch()
