"""Option D check for properties: give the same properties with Leonida Forge and Save Garage, compare.

python tools/check_properties.py SAVE [PROPERTY_ID ...]   (default: every property sold by Vice City Real Estate)
"""
import os, sys
from collections import Counter
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(1, os.environ["LEONIDA_SAVEGARAGE"])
import garage as sg                                                   # noqa: E402  (reference only)
from leonida_forge import health, properties, rows, rawjson, stats    # noqa: E402
from leonida_forge.cars import _cars_inv                              # noqa: E402
from leonida_forge.jsav import Jsav                                   # noqa: E402
from leonida_forge.tables import column, field                        # noqa: E402


def shape(s):
    i = _cars_inv(s)
    pg = column(field(s.block(0xD3F59A5E).payload, "Inventories")[i], "ParentGuids")
    main = rows.rows_of(s, i, 1)
    by = {r["guid"]: r for r in main}
    par = lambda r: (by.get(pg[r["parent"]] & rows.M64) or {}).get("item")
    return Counter((r["item"], r["slot"], r["qty"], r["eq"], par(r)) for r in main), len(pg), \
        len(column(field(s.block(0xD3F59A5E).payload, "Inventories")[i], "Items"))


def ledger(s):
    node = s.block(0x6296C122, "script").tree
    for k in ("$0x24d043f2", "$0x6296c122", "$0x45a134ec", "$0x1e1e8a08"):
        node = node.get(k)
    return [rawjson.dumps(e) for e in node]


def owned_stat(s):
    return [x.value for x in stats.all_stats(s) if x.base == properties.OWNED_STAT and x.qualifier == 0]


def main(path, ids):
    base = open(path, "rb").read()
    s = Jsav.parse(base)
    ids = ids or [c["id"] for c in properties.choices(s) if c["sold"] and not c["experimental"]]
    for pid in ids:
        print("LF:", properties.give(s, pid))
    lf = s.build()
    sgo, _ = sg.apply(base, {"properties": {"give": ["%08x" % p for p in ids], "ledger": True}})
    A, B, O = Jsav.parse(lf), Jsav.parse(sgo), Jsav.parse(base)
    (ra, pa, ia), (rb, pb, ib) = shape(A), shape(B)
    print("main-list rows same:", ra == rb, "| ParentGuids", pa, pb, "| Items", ia, ib)
    if ra != rb:
        print("  only LF", list((ra - rb).items())[:4]); print("  only SG", list((rb - ra).items())[:4])
    la, lb = ledger(A), ledger(B)
    print("ledger same:", la == lb, "| entries added:", len(la) - len(ledger(O)) + (len(ledger(O)) >= 100) * len(ids))
    print("propertiesowned:", owned_stat(O), "->", owned_stat(A), "SG", owned_stat(B))
    def unlocks(S):
        return {p: properties._unlock_state.__module__ and _state(S, p) for p in ids}
    ua = {p: _state(A, p) for p in ids}; ub = {p: _state(B, p) for p in ids}
    print("unlock states LF", ua, "SG", ub)
    r = sg.read(lf)
    print("SG reads LF's file: problem=%s, properties owned %s" % (r["problem"], r["propertiesOwned"]))
    h = [f.text for f in health.check(A) if f.severity != "info"]
    print("LF health:", h or "clean")
    ok = ra == rb and pa == pb and ia == ib and la == lb and owned_stat(A) == owned_stat(B) and ua == ub and not h \
        and r["problem"] is None
    print("RESULT:", "OK" if ok else "DIFFERENCES")


def _state(S, item):
    for blk in S.code:
        p = blk.payload
        k = rows.field_key("UnlockItemHashArray")
        if isinstance(p, rawjson.Obj) and p.has(k):
            ids = [int(x) & 0xFFFFFFFF for x in column(p, "UnlockItemHashArray")]
            if item in ids:
                return int(column(p, "UnlockItemPackedDataArray")[ids.index(item)])
    return None


if __name__ == "__main__":
    main(sys.argv[1], [int(x, 16) for x in sys.argv[2:]])
