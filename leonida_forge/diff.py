"""Compare two saves field by field: the main tool for finding out what a field means.

Make two saves that differ in one thing (buy a car, spend $100, finish a mission), diff them,
and the fields that changed are the ones that hold it."""

from __future__ import annotations

from dataclasses import dataclass

from .jsav import Jsav
from .joaat import key_of
from .names import readable, name_of
from .rawjson import Obj


@dataclass
class Change:
    path: str          # readable path, usable with get/set
    kind: str          # "changed", "added", "removed", "length"
    old: object
    new: object


def _leaf(v):
    return not isinstance(v, (Obj, list))


def _walk(a, b, path: str, out: list[Change]) -> None:
    if isinstance(a, Obj) and isinstance(b, Obj):
        if a.keys() == b.keys():                       # same shape (repeated keys included): pair by position
            for (k, va), (_, vb) in zip(a, b):
                _walk(va, vb, path + "/" + readable(k), out)
            return
        ka, kb = a.keys(), b.keys()
        for k in dict.fromkeys(ka + kb):
            seg = path + "/" + readable(k)
            if k not in kb:
                out.append(Change(seg, "removed", a.first(k), None))
            elif k not in ka:
                out.append(Change(seg, "added", None, b.first(k)))
            else:
                _walk(a.first(k), b.first(k), seg, out)
    elif isinstance(a, list) and isinstance(b, list) and not isinstance(a, Obj) and not isinstance(b, Obj):
        if len(a) != len(b):
            out.append(Change(path, "length", len(a), len(b)))
        for i, (va, vb) in enumerate(zip(a, b)):
            _walk(va, vb, "%s/%d" % (path, i), out)
        for i in range(len(b), len(a)):
            out.append(Change("%s/%d" % (path, i), "removed", a[i], None))
        for i in range(len(a), len(b)):
            out.append(Change("%s/%d" % (path, i), "added", None, b[i]))
    elif _leaf(a) and _leaf(b):
        if a != b:
            out.append(Change(path, "changed", a, b))
    else:
        out.append(Change(path, "changed", a, b))


def diff(a: Jsav, b: Jsav) -> list[Change]:
    out: list[Change] = []
    bb = {(x.kind, x.hash): x for x in b.blocks}
    for x in a.blocks:
        y = bb.pop((x.kind, x.hash), None)
        label = "%s/%s" % (x.kind, name_of(x.hash) or key_of(x.hash))
        if y is None:
            out.append(Change(label, "removed", "(block)", None))
        elif x.raw != y.raw:                           # untouched blocks are skipped without parsing
            _walk(x.payload if x.kind == "code" else x.tree, y.payload if y.kind == "code" else y.tree, label, out)
    for (kind, h), y in bb.items():
        out.append(Change("%s/%s" % (kind, name_of(h) or key_of(h)), "added", None, "(block)"))
    return out
