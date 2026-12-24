"""Option D check for outfits: the same outfit written by Leonida Forge and by Save Garage's outfit editor, compared.

python tools/check_outfits.py SAVE WHO [N]   (N: how many owned, never-worn garments to add to what WHO wears; default 3)
Needs LEONIDA_SAVEGARAGE (Save Garage's engine folder), run only here as a reference.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(1, os.environ["LEONIDA_SAVEGARAGE"])
import outfiteditor as sg                                       # noqa: E402  (reference only)
from leonida_forge import gamedata, health, outfits, rawjson     # noqa: E402
from leonida_forge.jsav import Jsav                             # noqa: E402


def main(path, who, n=3):
    base = open(path, "rb").read()
    s = Jsav.parse(base)
    worn = outfits.kits(outfits.records(s, who)[outfits.active(s, who)])
    slots = outfits._wardrobe_slots(s, who)
    used = {outfits.slot_of(slots, g) for g, _ in worn}
    extra = []
    for g in sorted(slots):                                     # owned, never worn, a free wardrobe slot, a known state
        if len(extra) >= n:
            break
        if slots[g] in used or g in outfits._states_seen(s, who) or g in outfits.refused():
            continue
        if outfits.state_for(s, who, g) is not None and (gamedata.item_db().get(g) or {}).get("k") == "clothing" \
                and not outfits.check(s, who, [(g, outfits.state_for(s, who, g))]):
            extra.append(g)
            used.add(slots[g])
    garments = [g for g, _ in worn] + extra
    log = outfits.build(s, who, garments)
    lf = s.build()
    rec = outfits.records(Jsav.parse(lf), who)[log["slot"]]
    target = {"kits": [["%08x" % g, "%08x" % st] for g, st in outfits.kits(rec)], "label": "%08x" % outfits.OUTFIT, "flag": 0}
    edit = {who: {"slots": {"%08x" % log["slot"]: target}}}
    probs = sg.check(base, edit)[who]
    print("LF wrote outfit %d (%08x): %d garments (%d worn now + %d owned, never worn)" % (
        log["number"], log["slot"], len(garments), len(worn), len(extra)))
    for g, st in outfits.kits(rec):
        print("    %-48s state %08x" % ((gamedata.garment_labels().get(g) or "0x%08x" % g)[:48], st))
    print("SG's checks on this outfit:", probs or "none")
    sgo, _ = sg.apply(base, edit)
    A, B = Jsav.parse(lf), Jsav.parse(sgo)
    ra, rb = rawjson.dumps(outfits.records(A, who)[log["slot"]]), rawjson.dumps(outfits.records(B, who)[log["slot"]])
    blk_same = A.block(outfits.APPEARANCE).encoded() == B.block(outfits.APPEARANCE).encoded()
    print("record byte-identical:", ra == rb, "| whole appearance block identical:", blk_same)
    h = [f.text for f in health.check(A) if f.severity != "info"]
    print("LF health:", h or "clean")
    ok = ra == rb and blk_same and not h and not [p for v in probs.values() for p in v]
    print("RESULT:", "OK" if ok else "DIFFERENCES")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 3)
