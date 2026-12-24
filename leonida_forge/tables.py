"""Helpers for the save's column tables: {"$content":"int_array","$data":[...]} and plain lists."""

from __future__ import annotations

from .joaat import joaat, key_of
from .rawjson import Obj, RawNumber

DATA = "$data"


def field(obj: Obj, name: str):
    """obj's field by name (hashed for you) or raw "$0x..." key; None when missing."""
    key = name if name.startswith("$") else key_of(joaat(name))
    return obj.get(key) if isinstance(obj, Obj) else None


def column(obj: Obj, name: str) -> list:
    """A column as Python values (ints/floats/bools/str). Empty list when missing."""
    col = field(obj, name)
    if isinstance(col, Obj):
        col = col.get(DATA, [])
    return [v.value() if isinstance(v, RawNumber) else v for v in col or ()]


def raw_column(obj: Obj, name: str) -> list | None:
    """The column's own list (edit it in place, then touch() the block)."""
    col = field(obj, name)
    if isinstance(col, Obj):
        col = col.get(DATA)
    return col if isinstance(col, list) else None
