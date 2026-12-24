"""Option D check for guns: the same adds through Leonida Forge and Save Garage on one save, compared.

python tools/check_guns.py SAVE [DONOR_SAVE ...] -- jason:"Girardi Super400" lucia:"Schlamm DW-9" ...
Needs LEONIDA_SAVEGARAGE (Save Garage's engine folder), run only here as a reference.
"""
import os, sys
from collections import Counter
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(1, os.environ["LEONIDA_SAVEGARAGE"])
import guns as sg                                                     # noqa: E402  (reference only)
from leonida_forge import armory, health, rows, stats                 # noqa: E402
from leonida_forge.jsav import Jsav, load                             # noqa: E402
from leonida_forge.tables import column, field                        # noqa: E402


def shape(s, who, gun):
    """The gun's weapons row (without GUID/parent) and every row under it, by item/slot/qty/eq and parent item."""
    i = rows.inventory_index(s, who)
    inv = field(s.block(0xD3F59A5E).payload, "Inventories")[i]
    pg = column(inv, "ParentGuids")
    lst = rows._list(s, i, 3)
    ks = lst.keys()
    cols = {k: column(lst, k) for k in ks}
    slots = cols[ks[ks.index(rows.field_key("SlotIds"))]]
    r = [j for j, x in enumerate(cols[ks[2]]) if x & 0xFFFFFFFF == gun
         and slots[j] & 0xFFFFFFFF in (armory.S_OWNED, armory.S_UNOWNED)]           # not a mission's loaned copy
    if not r:
        return None
    wrow = tuple(cols[k][r[0]] for k in ks[2:])
    main = rows.rows_of(s, i, 1)
    g = cols[ks[0]][r[0]] & rows.M64
    under, todo = [], [(g, gun)]
    while todo:
        pgid, pitem = todo.pop()
        for m in main:
            if m["parent"] >= 0 and pg[m["parent"]] & rows.M64 == pgid:
                under.append((pitem, m["item"], m["slot"], m["qty"], m["eq"]))
                todo.append((m["guid"], m["item"]))
    hist = [int(e.get("$data"), 16) for e in inv.get(armory.K_HISTORY)]
    return wrow, sorted(under), gun in hist, hist == sorted(hist)


def comp(s):
    lst = field(s.block(armory.COMPENDIUM).payload, armory.K_DISC)
    e = [e for e in lst if int(e[0][1]) == 5][0]
    return [int(x) & 0xFFFFFFFF for x in e[1][1].get("$data")]


def counters(s):
    want = {(armory.STUDIED, armory.WEAPONS_QUAL): "studied.weapons", (armory.STUDIED, armory.STD_QUAL): "studied.standard",
            (armory.PROGRESS, armory.DISCOVERED_QUAL): "weaponsdiscovered"}
    return {want[(x.base, x.qualifier)]: x.value for x in stats.all_stats(s) if (x.base, x.qualifier) in want}


def main(argv):
    cut = argv.index("--")
    paths, picks = argv[:cut], [a.split(":", 1) for a in argv[cut + 1:]]
    base = open(paths[0], "rb").read()
    donors = [load(p) for p in paths[1:]]
    s = Jsav.parse(base)
    req, todo = {}, []
    for who, name in picks:
        g = armory.find_gun(name)
        print("LF:", armory.add_gun(s, who, g, donors))
        offered = {sg.J(n) for n in sg.OFFERED[who]}
        if g in offered:
            req.setdefault(who, []).append("%08x" % g)
        else:                                    # Save Garage's experimental list
            req.setdefault("experimental", {}).setdefault(who, []).append("%08x" % g)
        todo.append((who, g))
    lf = s.build()
    sgo, _ = sg.apply(base, req)
    A, B = Jsav.parse(lf), Jsav.parse(sgo)
    bad = 0
    for who, g in todo:
        a, b = shape(A, who, g), shape(B, who, g)
        print("%-6s %-22s weapons row same: %s | kit+parts same: %s | in history: %s/%s | history sorted: %s" % (
            who, armory.label(g), a[0] == b[0], a[1] == b[1], a[2], b[2], a[3]))
        if a[0] != b[0]:
            print("        LF", a[0], "\n        SG", b[0])
        if a[1] != b[1]:
            print("        only LF", list((Counter(a[1]) - Counter(b[1])).items())[:4])
            print("        only SG", list((Counter(b[1]) - Counter(a[1])).items())[:4])
        bad += (a[0] != b[0]) + (a[1] != b[1]) + (a[2] != b[2]) + (not a[3])
    ca, cb, c0 = comp(A), comp(B), comp(Jsav.parse(base))
    print("compendium added  LF:", [armory.label(h) for h in ca[len(c0):]], " SG:", [armory.label(h) for h in cb[len(c0):]])
    print("counters  before:", counters(Jsav.parse(base)), "\n          LF:    ", counters(A), "\n          SG:    ", counters(B))
    bad += set(ca) != set(cb)
    bad += counters(A) != counters(B)
    r = sg.read(lf)
    for c in r["characters"]:
        mine = [x["label"] for x in c["owned"] + c.get("experimentalOwned", [])
                if int(x["id"], 16) in {g for w, g in todo if w == c["key"]}]
        print("SG reads LF's file, %s: problem=%s, owns the added: %s" % (c["key"], c["problem"], mine))
        bad += c["problem"] is not None
    h = [f.text for f in health.check(A) if f.severity != "info"]
    print("LF health:", h or "clean")
    print("RESULT:", "OK" if not bad and not h else "%d difference(s)" % (bad + len(h)))


if __name__ == "__main__":
    main(sys.argv[1:])
