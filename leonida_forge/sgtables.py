"""Read the tables Leonida Forge uses out of a Save Garage engine folder, as data.

Save Garage by NotHGM (https://github.com/NotHGM/save-garage, GPL-3.0 with the additional terms in its NOTICE) keeps what
it learned about the game's items, cars, guns and clothes in Python files that hold nothing but literals. They are parsed
with ast.literal_eval, never imported, so none of its code runs.

Two callers: tools/build_gamedata.py, which writes the result to leonida_forge/data/game/*.json (what the app reads), and
gamedata.py when LEONIDA_SAVEGARAGE names an engine folder, to try another version's tables without converting them.
Both get exactly the shapes TABLES describes, so nothing else in the project knows where a table came from.
"""

from __future__ import annotations

import ast
import os
import re

from .joaat import joaat

M32 = 0xFFFFFFFF


def _literals(path: str) -> dict:
    """Every top-level NAME = <literal> of a file; frozenset/set/tuple((...)) gives what is inside the call."""
    out: dict = {}
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and hasattr(node.targets[0], "id")):
            continue
        value = node.value
        if isinstance(value, ast.Call) and getattr(value.func, "id", None) in ("frozenset", "set", "tuple") and value.args:
            value = value.args[0]
        try:
            out[node.targets[0].id] = ast.literal_eval(value)
        except ValueError:
            pass
    return out


def _dropped(path: str) -> list[str]:
    """garmentdrops.DROPPED is a frozenset built from one long string of 8-digit hashes."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        m = re.search(r'DROPPED = frozenset\(int\(h, 16\) for h in """(.*?)"""', f.read(), re.S)
    return re.findall(r"[0-9a-fA-F]{8}", m.group(1)) if m else []


def _names(*tables) -> list[str]:
    """The names of {hash: name} tables, kept only when the name really hashes to its key."""
    out = set()
    for t in tables:
        for h, name in (t or {}).items():
            if isinstance(name, str) and joaat(name) == h & M32:
                out.add(name)
    return sorted(out)


def _texts(x) -> list[str]:
    return [s for s in x or () if isinstance(s, str)]


def _pick(d: dict, keys: tuple) -> dict:
    return {k: d[k] for k in keys if k in d}


def _hexkeys(d: dict) -> dict:
    return {(k if isinstance(k, str) else "%08x" % (k & M32)): v for k, v in (d or {}).items()}


def _intkeys(d: dict) -> dict:
    return {k & M32: v for k, v in (d or {}).items() if isinstance(k, int)}


# module -> (tables it gives, built from the file's literals)
TABLES = {
    # the save's own key names
    "savekeys": lambda t, d: {"NAMES": _names(t.get("SECTION_NAMES"), t.get("KEY_NAMES"))},
    # cars: (name, model, spec item, label, class, game class, tag, seen, trunk, edition); builds; properties
    "garagedata": lambda t, d: {
        "MODELS": [list(m[:10]) for m in t.get("MODELS", ())],
        "DONORS": {k & M32: _pick(v, ("hex", "crc", "upgrades")) for k, v in (t.get("DONORS") or {}).items()},
        "PROPERTIES": t.get("PROPERTIES", ())},
    "garagestock": lambda t, d: {"ROWS": list(t.get("_ROWS", ())) + list(t.get("_PS5_ROWS", ()))},
    "garagemods": lambda t, d: {
        "SLOTS": t.get("SLOTS", ()), "LISTS": t.get("LISTS", {}), "NAMES": t.get("NAMES", {}), "ITEMS": t.get("ITEMS", ""),
        "MODS": {m & M32: {s: list(v[:2]) for s, v in slots.items()} for m, slots in (t.get("MODS") or {}).items()}},
    "garageplates": lambda t, d: {"PLATE_TEXT_WORDS": t.get("PLATE_TEXT_WORDS", ())},
    # items, guns, clothes
    "itemcatalog": lambda t, d: {
        # sn: the mission a story garment comes from; gs: the slot a part takes on one gun, where that differs
        "ITEMS": [_pick(e, ("id", "k", "l", "c", "s", "gs", "cat", "tg", "sn", "n", "t", "g", "b")) for e in t.get("ITEMS", ())],
        "GUNS": _hexkeys(t.get("GUNS"))},
    "itemnames": lambda t, d: {"NAMES": sorted(set(_texts(t.get("ITEM_NAMES")) + _texts(t.get("SLOT_NAMES")))),
                               "LABELS": _intkeys(t.get("ITEM_LABELS"))},
    "gamenames": lambda t, d: {"ITEMS": _hexkeys(t.get("ITEMS"))},
    "garmentnames": lambda t, d: {"LABELS": {k: v[0] for k, v in (t.get("LABELS") or {}).items()
                                             if isinstance(v, (list, tuple)) and v and isinstance(v[0], str)}},
    "garmentdrops": lambda t, d: {"DROPPED": d},
    "tattoodata": lambda t, d: {"TATTOOS": _hexkeys(t.get("TATTOOS"))},
    "equip": lambda t, d: {"HIDES": {who: _hexkeys(v) for who, v in (t.get("HIDES") or {}).items()}},
    "gundata": lambda t, d: {k: t.get(k, {}) for k in ("RECIPES", "EXPERIMENTAL_RECIPES", "THROWN_COLUMNS")},
    "gamekits": lambda t, d: {"RECIPES": t.get("RECIPES", {})},
    "gunvariants": lambda t, d: {"RECIPES": t.get("RECIPES", {})},
    "weaponawards": lambda t, d: {"AWARDS": _intkeys(t.get("AWARDS"))},
    # stats
    "statnames": lambda t, d: {k: _texts(t.get(k)) for k in ("BASE_NAMES", "QUALIFIER_NAMES", "OWNER_NAMES")},
    "gamelabels": lambda t, d: {
        "GAME_LABELS": [[*(x & M32 for x in k), v] for k, v in (t.get("GAME_LABELS") or {}).items() if len(k) == 3],
        "QUALIFIER_LABELS": _intkeys(t.get("QUALIFIER_LABELS")), "OWNER_LABELS": _intkeys(t.get("OWNER_LABELS"))},
}


def read(engine: str, module: str) -> dict:
    path = os.path.join(engine, module + ".py")
    return TABLES[module](_literals(path), _dropped(path) if module == "garmentdrops" else None)


def version(engine: str) -> str:
    try:
        with open(os.path.join(engine, "app.py"), encoding="utf-8") as f:
            m = re.search(r"^VERSION\s*=\s*'([^']+)'", f.read(), re.M)
        return m.group(1) if m else "unknown version"
    except OSError:
        return "unknown version"
