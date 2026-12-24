"""Paths into a save, e.g. code/vehicles/3/id  or  code/$0x6ac593ca/$0x3521b964."""

from __future__ import annotations

from .jsav import Block, Jsav
from .joaat import hash_of_key, joaat
from .names import match_key
from .rawjson import Obj


class PathError(Exception):
    pass


def _block(save: Jsav, kind: str, seg: str) -> Block:
    h = hash_of_key(seg)
    if h is None:
        h = joaat(seg)
    try:
        return save.block(h, kind)
    except KeyError:
        raise PathError("no %s block named %r" % (kind, seg)) from None


def resolve(save: Jsav, path: str):
    """Return (block, parent, key) for a path.

    For an object, key is the index of the (name, value) pair; for an array, the item's index.
    Use get_value / set_value rather than indexing parent yourself."""
    parts = [p for p in path.strip("/").split("/") if p]
    if len(parts) < 2 or parts[0] not in ("code", "script"):
        raise PathError("a path starts with code/<block> or script/<block>")
    blk = _block(save, parts[0], parts[1])
    node = blk.payload if parts[0] == "code" else blk.tree
    parent, key = None, None
    for seg in parts[2:]:
        parent = node
        if isinstance(node, Obj):
            name = match_key(seg, node.keys())
            if name is None:
                raise PathError("no field %r here" % seg)
            key = node.index_of(name)
            node = node[key][1]
            continue
        elif isinstance(node, list):
            try:
                key = int(seg)
                node[key]
            except (ValueError, IndexError):
                raise PathError("%r is not an index in a list of %d" % (seg, len(node))) from None
        else:
            raise PathError("%r goes inside a plain value" % seg)
        node = parent[key]
    return blk, parent, key


def get_value(parent, key):
    if parent is None:
        raise PathError("point at a field inside the block, not the block itself")
    return parent[key][1] if isinstance(parent, Obj) else parent[key]


def set_value(parent, key, value) -> None:
    if parent is None:
        raise PathError("point at a field inside the block, not the block itself")
    if isinstance(parent, Obj):
        parent[key] = (parent[key][0], value)
    else:
        parent[key] = value
