"""JSON that writes back byte for byte.

Numbers keep the exact text the game wrote (930.047974 stays 930.047974, never 930.0479736328125),
and output is compact with no spaces, the way the save stores it.
"""

import json


class RawNumber(str):
    """A JSON number kept as its original text."""

    def value(self) -> int | float:
        return float(self) if "." in self or "e" in self or "E" in self else int(self)


class Obj(list):
    """A JSON object as its (key, value) pairs, in order.

    The game repeats keys inside one object (a map stored as {"$0x063fa3f2":...,"$0x063fa3f2":...}),
    which a dict would silently merge, so objects stay lists of pairs. Lookups use the first match."""

    def keys(self):
        return [k for k, _ in self]

    def has(self, key) -> bool:
        return any(k == key for k, _ in self)

    def index_of(self, key) -> int:
        for i, (k, _) in enumerate(self):
            if k == key:
                return i
        raise KeyError(key)

    def get(self, key, default=None):
        for k, v in self:
            if k == key:
                return v
        return default

    def first(self, key):
        return self[self.index_of(key)][1]


def loads(data: bytes | str):
    return json.loads(data, parse_int=RawNumber, parse_float=RawNumber, object_pairs_hook=Obj)


def number(v: int | float) -> RawNumber:
    """A RawNumber for a new value. Floats use 6 decimals, like the game's own floats."""
    if isinstance(v, bool):
        raise TypeError("use True/False, not a number")
    if isinstance(v, int):
        return RawNumber(str(v))
    return RawNumber("%.6f" % v)


def dumps(obj) -> bytes:
    out: list[str] = []
    _write(obj, out)
    return "".join(out).encode("utf-8")


def _write(o, out: list[str]) -> None:
    if isinstance(o, RawNumber):
        out.append(str(o))
    elif isinstance(o, str):
        out.append(json.dumps(o, ensure_ascii=False))
    elif o is True:
        out.append("true")
    elif o is False:
        out.append("false")
    elif o is None:
        out.append("null")
    elif isinstance(o, (Obj, dict)):
        out.append("{")
        for i, (k, v) in enumerate(o if isinstance(o, Obj) else o.items()):
            if i:
                out.append(",")
            out.append(json.dumps(k, ensure_ascii=False))
            out.append(":")
            _write(v, out)
        out.append("}")
    elif isinstance(o, list):  # a JSON array (Obj, also a list, is handled above)
        out.append("[")
        for i, v in enumerate(o):
            if i:
                out.append(",")
            _write(v, out)
        out.append("]")
    elif isinstance(o, (int, float)):
        _write(number(o), out)
    else:
        raise TypeError("can't write %r to a save" % type(o).__name__)
