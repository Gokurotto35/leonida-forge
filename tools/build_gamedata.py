"""Turn a Save Garage engine folder into leonida_forge/data/game/*.json, the tables the app ships with.

    python tools/build_gamedata.py PATH/TO/save-garage/engine [--commit d0eb3fd]

Run it to move to a newer Save Garage. Only the tables Leonida Forge uses are kept (leonida_forge/sgtables.py lists them);
each becomes a plain JSON file with one entry per line, so a change shows up as a readable diff. The licence and the
credit that go with these files are in third_party/save-garage and NOTICE: keep them.
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from leonida_forge import gamedata, sgtables  # noqa: E402

OUT = ROOT / "leonida_forge" / "data" / "game"


def dump(tables: dict) -> str:
    """{"TABLE": ...} with one entry of each table per line."""
    enc = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    parts = []
    for name, value in tables.items():
        if isinstance(value, dict):
            body = ",\n".join("%s:%s" % (enc(k if isinstance(k, str) else "%08x" % k), enc(v)) for k, v in value.items())
            parts.append('"%s":{\n%s\n}' % (name, body))
        elif isinstance(value, (list, tuple)):
            parts.append('"%s":[\n%s\n]' % (name, ",\n".join(enc(v) for v in value)))
        else:
            parts.append('"%s":%s' % (name, enc(value)))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("engine", help="Save Garage's engine folder")
    p.add_argument("--commit", default="", help="the commit it is from, for the record")
    a = p.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    total = 0
    for module in sgtables.TABLES:
        tables = sgtables.read(a.engine, module)
        empty = [n for n, v in tables.items() if not v]
        if empty:
            print("error: %s.py gave nothing for %s; Save Garage may have changed its layout" % (module, ", ".join(empty)))
            return 1
        text = dump(tables)
        (OUT / (module + ".json")).write_text(text, encoding="utf-8", newline="\n")
        total += len(text)
        # what is read back must be what was read out
        gamedata.tables.cache_clear()
        if json.dumps(gamedata.tables(module), sort_keys=True) != json.dumps(tables, sort_keys=True, default=list):
            print("error: %s.json doesn't read back the same" % module)
            return 1
    source = {
        "from": "Save Garage by NotHGM, https://github.com/NotHGM/save-garage",
        "version": sgtables.version(a.engine), "commit": a.commit,
        "license": "GPL-3.0 with the additional terms in third_party/save-garage/NOTICE",
        "changed": "Selected tables only, trimmed to the fields Leonida Forge uses and converted from Python to JSON by "
                   "tools/build_gamedata.py on %s." % datetime.date.today().isoformat()}
    (OUT / "SOURCE.json").write_text(json.dumps(source, indent=1) + "\n", encoding="utf-8", newline="\n")
    print("%d files, %.1f MB, from Save Garage %s" % (len(sgtables.TABLES), total / 1e6, source["version"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
