"""Option D check for cars: run the same adds through Leonida Forge and Save Garage on one save and compare.

python tools/check_cars.py SAVE [DONOR_SAVE ...] -- "Model" "Model" ...
Needs LEONIDA_SAVEGARAGE pointing at Save Garage's engine folder. Save Garage is only run here, as a reference; Leonida
Forge never imports it. Prints, per car: where each tool put it, every vehicle-row column that differs (fresh ids and
the chosen garage excepted), the child rows, the build, and what Save Garage reads back from Leonida Forge's output.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(1, os.environ["LEONIDA_SAVEGARAGE"])
import garage as sg                                           # noqa: E402  (reference only)
from leonida_forge import cars, health, rows, vehicles       # noqa: E402
from leonida_forge.jsav import Jsav, load                     # noqa: E402
from leonida_forge.tables import column                       # noqa: E402

COLS = ["guid", "parent", "item", "slot", "qty", "eq", "impound", "park", "serial", "b3", "a5", "key", "bits", "owner",
        "property", "repair", "preset", "x95", "radio"]
FRESH = {"guid", "parent", "serial", "key"}
PLACE = {"slot", "park", "property"}


def veh_rows(s, old=()):
    """The vehicle rows not in old (by GUID), by item."""
    i = cars._cars_inv(s)
    lst = rows._list(s, i, 2)
    ks = lst.keys()
    c = {k: column(lst, k) for k in ks}
    out = {}
    for j in range(len(c[ks[0]])):
        r = dict(zip(COLS, (c[k][j] for k in ks)))
        if r["guid"] not in old:
            out[r["item"] & 0xFFFFFFFF] = r
    return out


def main(argv):
    cut = argv.index("--")
    paths, names = argv[:cut], argv[cut + 1:]
    base = open(paths[0], "rb").read()
    donors = [load(p) for p in paths[1:]]
    ms = [cars.find_model(n) for n in names]
    s = Jsav.parse(base)
    lf_log = []
    for m in ms:
        try:
            lf_log.append(cars.add_car(s, m, donors=donors))
        except cars.CarError as e:
            print("LF refused %s: %s" % (m.label, e))
    lf = s.build()
    try:
        sgo, _ = sg.apply(base, {"add": [{"model": "%08x" % m.model} for m in ms]})
    except Exception as e:                                    # experimental models: rerun as experimental
        print("SG (normal) refused:", e, "- running SG with experimental")
        sgo, _ = sg.apply(base, {"add": [{"model": "%08x" % m.model} for m in ms], "experimental": True})
    old = {r["guid"] for r in veh_rows(Jsav.parse(base)).values()} | {
        g for g in column(rows._list(Jsav.parse(base), cars._cars_inv(Jsav.parse(base)), 2), "Guids")}
    a, b = veh_rows(Jsav.parse(lf), old), veh_rows(Jsav.parse(sgo), old)
    problems = 0
    for log in lf_log:
        item = [m.item for m in ms if m.label == log["model"]][0]
        ra, rb = a.get(item), b.get(item)
        if rb is None:
            print("%-14s LF %s:%d  build: %s -- SG added none (it skips a model the save owns already)" % (
                log["model"], log["property"], log["spot"], log["build"]))
            continue
        diff = [c for c in COLS if c not in FRESH | PLACE and ra[c] != rb[c]]
        same_place = all(ra[c] == rb[c] for c in PLACE)
        print("%-14s LF %s:%d  build: %s (%d words)  children: %s" % (log["model"], log["property"], log["spot"],
              log["build"], log["words"], ", ".join(log["children"]) or "none"))
        print("%14s same garage as SG: %s   other columns differing from SG: %s" % ("", bool(same_place), diff or "none"))
        problems += bool(diff)
    r = sg.read(lf)
    print("SG reading LF's file: problem=%s, %d vehicles" % (r["problem"], len(r["vehicles"])))
    for v in r["vehicles"]:
        if v["plate"] == "LEO  FRG":
            bad = v["trackerKind"] or v["tagged"] or not v["modEdit"] or not v["plateEdit"]
            problems += bool(bad)
            print("   %-14s %-18s tracker=%s tagged=%s mod shop ok=%s plate edit ok=%s%s" % (v["label"], v["spotId"],
                  v["trackerKind"], v["tagged"], v["modEdit"], v["plateEdit"], "   <-- CHECK" if bad else ""))
    h = [f.text for f in health.check(Jsav.parse(lf)) if f.severity != "info"]
    print("LF health check:", h or "clean")
    print("RESULT:", "OK" if not problems and not h and r["problem"] is None else "%d problem(s)" % (problems + len(h)))
    return lf


if __name__ == "__main__":
    out = main(sys.argv[1:])
