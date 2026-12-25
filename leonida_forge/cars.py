"""Add a car to a free spot of a garage the save owns.

WHAT THE GAME WRITES FOR A PARKED CAR (the owner's saves 10 and 11, 11 Dec 2026, and every parked car in them):
  * One vehicles-list row (list 2 of Lucia's inventory, which holds every car of both characters) under the garage's
    garage_0N row: SlotIds = slotid_vehicle_<spot>, EquippedFlags false, and in the 13 more columns: the park column =
    the same spot slot, VehicleBitSets 32, Owners 0 (shared), the property's item id, the column $0x953769aa true, a
    serial and a record id (SaveKeys) of its own, the rest 0. The game moved the owner's Zorrusso from personal car
    (slotid_vehicle_2, bits 2080, owner Jason) into a garage spot and wrote exactly this.
  * Child rows only once the car has been changed: 9 of the 13 garage cars in save 11 have none at all. A trunk row
    (vehicle_trunk_storage_<n> at slotid_trunk) is what a model with a trunk carries; the Asterope GZ the game
    registered got vehicle_trunk_storage_4.
  * The record in the garage form: the street record's header and part words as they were, then only the plate TLV
    and the end marker. Converting the Zorrusso's slot-10 street record this way gives the game's slot-11 record byte for
    byte, except the end marker's middle word, which the game rewrote and which is no checksum (it takes values like
    3, 7 and 0xffffffff); a value borrowed from another record of the save works (Save Garage, tested on PS5s).
  * The stat ("ownednow", "<model>_base_spec") goes true: the game set it for the Asterope GZ it registered.

WHERE A CAR'S BUILD COMES FROM, best first: a record the game wrote for that model in one of the owner's own saves
(given as donors); the stock builds Save Garage ships from the SaveRift native vehicle catalogue (Apache 2.0); Save
Garage's donor records. Save Garage's tables are read as data, never imported (gamedata.py).

CHECKED AGAINST SAVE GARAGE (docs/lab/CARS.md): same row values as its garage add, two deliberate differences: no wear
rows (game-written parked cars have none) and the trunk row where the game gives the model one.
"""

from __future__ import annotations

import copy
import glob
import struct
import zlib
from collections import Counter
from dataclasses import dataclass, field as dfield
from functools import lru_cache

from . import gamedata, rawjson, rows, stats, vehicles
from .inventory import INVENTORY_BLOCK
from .jsav import Jsav, load
from .joaat import joaat
from .tables import column, field, raw_column

M32 = 0xFFFFFFFF
VEH_LIST, MAIN_LIST = 2, 1
(V_IMPOUND, V_PARK, V_SERIAL, V_B3, V_A5, V_KEY, V_BITS, V_OWNER, V_PROP, V_REPAIR, V_PRESET, V_X95, V_RADIO) = (
    "$0x3ac987de", "$0xc63eb2eb", "$0x851442d9", "$0xb3d46c50", "$0xa5a2cfed", "$0xd65b1f97", "$0x28ce0fff",
    "$0xfb1eff6a", "$0xb4ca9f4d", "$0xa0481ea1", "$0xcba9e511", "$0x953769aa", "$0x6a775761")
PARKED_BITS = 32
SPOT = [joaat("slotid_vehicle_%d" % k) for k in range(3)]
S_GARAGE, S_AMBIENT, S_TRUNK = joaat("slotid_garage"), joaat("slotid_garage_container_ambient"), joaat("slotid_trunk")
GARAGES = {joaat("garage_01"): 1, joaat("garage_02"): 2, joaat("garage_03"): 3}
# the order the game fills a garage's spots in (Save Garage's SPOT_ORDER, from game-written garages)
SPOT_ORDER = {1: (0,), 2: (1, 0), 3: (0, 1, 2)}
TRUNK_ITEM = {n: joaat("vehicle_trunk_storage_%d" % n) for n in (2, 4, 6)}
PLATE_TAG, PLATE_LEN, END = 7, 8, M32
DEFAULT_PLATE = "LEO  FRG"
# tracker parts a build may carry: Save Garage found that a car with one is refused by the mod shops until Randy's
# Mamba mission, and that a car added without one is accepted (PS5-tested); the game never needs them on a parked car
# the game's four (owner: three kinds on cars -- the standard one Randy registers, the advanced one after his missions,
# and the military one that can never be registered, so the police always know where the car is; plus the aircraft one)
TRACKER_WORDS = frozenset({0x3A402C7E,          # integrated_tracker (the standard one, by its name; not confirmed)
                           0xBCD8A25F,          # advanced_tracker
                           0x6CFDDD3E,          # military_tracker
                           0x499DEBEC})         # aircraft_tracker
# which properties to fill first (Save Garage's order); an impound lot is never used, nor an "ambient" garage (one
# that sits outside the property's own garage) unless asked for: Save Garage keeps those experimental, and a car
# parked there can't go into a mod shop
KIND_ORDER = {"garage": 0, "unavailable": 0, "safehouse": 1, "story": 1, "edition": 2}
# "Ocean Beach garage" is in the game's item list, but there is no such garage in the game: players' cars parked there
# showed neither on the map nor in the phone's car app (Save Garage's engine/garage.py)
NOT_IN_GAME = frozenset({0x1D285CDB})
# Added cars that players say crashed the game when ScooterBrothers delivered them. The same models bought in the game are
# fine, and nobody knows why yet (the same file)
CRASH_WHEN_CALLED = frozenset(joaat(n) for n in ("sandking_4dr", "ganado", "coquette", "buffalo6", "buffalo", "akane"))
CALL_NOTE = "Players say the game can crash when ScooterBrothers delivers this one after it was added. Pick it up at its garage instead."


class CarError(Exception):
    pass


def _s32(v: int) -> int:
    v &= M32
    return v - (1 << 32) if v >= 1 << 31 else v


# ------------------------------------------------------------------------------------------------ models
@dataclass(frozen=True)
class Model:
    name: str
    model: int          # the hash in the record (offset 20)
    item: int           # the vehicles-list ItemId (the spec item)
    label: str
    cls: str
    tag: str
    trunk: int | None


@lru_cache(maxsize=None)
def models() -> dict[int, Model]:
    out = {}
    for m in gamedata.tables("garagedata").get("MODELS", ()):
        if len(m) >= 9 and isinstance(m[1], int):
            out[m[1]] = Model(m[0], m[1], m[2], m[3], m[4], m[6], m[8])
    return out


def find_model(text: str) -> Model:
    t = text.strip().lower()
    ms = list(models().values())
    for m in ms:
        if t in (m.name.lower(), m.label.lower(), "%08x" % m.model, "0x%08x" % m.model):
            return m
    hits = [m for m in ms if t in m.label.lower()]
    if len(hits) == 1:
        return hits[0]
    raise CarError("no single model matches %r%s" % (text, (": " + ", ".join(sorted(m.label for m in hits))) if hits else ""))


# ------------------------------------------------------------------------------------------------ garages
@dataclass
class Garage:
    prop: int           # the property's item id
    guid: int           # the garage_0N row's GUID
    capacity: int
    ambient: bool
    taken: set = dfield(default_factory=set)

    @property
    def kind(self) -> str:
        return property_kinds().get(self.prop, "?")

    def free(self) -> list[int]:
        return [k for k in SPOT_ORDER[self.capacity] if k not in self.taken]


@lru_cache(maxsize=None)
def property_kinds() -> dict[int, str]:
    return {p[0]: p[1] for p in gamedata.tables("garagedata").get("PROPERTIES", ())}


def _cars_inv(save: Jsav) -> int:
    invs = field(save.block(INVENTORY_BLOCK).payload, "Inventories")
    for i, inv in enumerate(invs):
        v = inv.get(rows.LIST_KEYS[VEH_LIST])
        if v is not None and len(column(v, "Guids")):
            return i
    raise CarError("no inventory holds cars")


def garages(save: Jsav) -> list[Garage]:
    i = _cars_inv(save)
    main = rows.rows_of(save, i, MAIN_LIST)
    pg = column(field(save.block(INVENTORY_BLOCK).payload, "Inventories")[i], "ParentGuids")
    by_guid = {r["guid"]: r for r in main}
    parent = lambda r: by_guid.get(pg[r["parent"]] & rows.M64) if r["parent"] >= 0 else None
    out, by_g = [], {}
    for r in main:
        if r["slot"] == S_GARAGE and r["item"] in GARAGES:
            cont = parent(r)
            prop = parent(cont) if cont else None
            if prop is None:
                continue
            g = Garage(prop["item"], r["guid"], GARAGES[r["item"]], cont["slot"] == S_AMBIENT)
            out.append(g)
            by_g[r["guid"]] = g
    veh = rows.rows_of(save, i, VEH_LIST)
    lst = rows._list(save, i, VEH_LIST)
    park, prop_c = column(lst, V_PARK), column(lst, V_PROP)
    for r in veh:
        g = by_g.get(pg[r["parent"]] & rows.M64) if r["parent"] >= 0 else None
        if g is not None and r["slot"] in SPOT:
            g.taken.add(SPOT.index(r["slot"]))
        elif prop_c[r["row"]] and (park[r["row"]] & M32) in SPOT:      # an edition car naming a property and spot
            for g2 in out:
                if g2.prop == prop_c[r["row"]] & M32:
                    g2.taken.add(SPOT.index(park[r["row"]] & M32))
    for g in out:                   # the game parks in spot 1 of some garage_01 (save 11: the Baller, then the Zorrusso
        if g.taken:                 # in spot 0), so such a garage holds what its cars show
            g.capacity = max(g.capacity, max(g.taken) + 1)
    return out


# ------------------------------------------------------------------------------------------------ builds
@dataclass
class Build:
    header: bytes       # bytes 0-25 of a record (length, 0, 10, 1, spec, model, number); length is rewritten
    words: tuple
    preset: int
    source: str


def _garage_record(b: Build, plate: bytes, footer: int) -> bytes:
    wc = len(b.words)
    out = bytearray(b.header[:26])
    out += struct.pack("<IIII", 1, 4 * wc + 4, 0, wc) + struct.pack("<%dI" % wc, *b.words)
    out += struct.pack("<III", PLATE_TAG, PLATE_LEN, 0) + plate + struct.pack("<III", END, footer & M32, 0)
    struct.pack_into("<I", out, 0, len(out))
    return bytes(out)


def _from_record(rec: vehicles.Record, source: str) -> Build | None:
    if rec.tlvs() is None or not rec.crc_ok:
        return None
    return Build(rec.raw[:26], tuple(rec.words()), 0, source)


def builds(model: int, donors=()) -> list[Build]:
    """Every build available for a model, best first (see the module notes)."""
    out = []
    for d in donors:
        for rec in vehicles.records(d).values():
            if rec.model == model:
                b = _from_record(rec, "a game-written record in your own save")
                if b:
                    out.append(b)
    for mh, spec, cfg, preset, src, ups, phex in gamedata.tables("garagestock").get("ROWS", ()):
        if mh == model and not ups:
            raw = bytes.fromhex(phex)
            hdr = struct.pack("<IIIIII", 0, 0, 10, 1, spec & M32, mh & M32) + b"\x00\x00"
            out.append(Build(hdr, struct.unpack("<%dI" % (len(raw) // 4), raw), preset, "stock build (%s)" % src))
    d = gamedata.tables("garagedata").get("DONORS", {}).get(model)
    late = []
    if d:
        raw = bytes.fromhex(d["hex"])
        fake = vehicles.Record(0, raw, zlib.crc32(raw) & M32 == d["crc"], None)
        b = _from_record(fake, "donor record (Save Garage)" + (" with upgrades" if d.get("upgrades") else ""))
        if b:
            (late if d.get("upgrades") else out).append(b)
    drop = gamedata.plate_words() | TRACKER_WORDS
    return [Build(b.header, tuple(w for w in b.words if w not in drop), b.preset, b.source) for b in out + late]


def own_saves(folder: str) -> list[Jsav]:
    """The decrypted saves under a folder (SARCnnnn files), to take builds from."""
    out = []
    for p in sorted(glob.glob(folder + "/**/SARC[0-9][0-9][0-9][0-9]", recursive=True)):
        try:
            out.append(load(p))
        except Exception:
            pass
    return out


# ------------------------------------------------------------------------------------------------ the edit
def _fresh(seed: str, taken: set) -> int:
    k = 0
    while True:
        x = joaat("leonida/%s/%d" % (seed, k))
        if x not in taken and x not in (0, M32):
            taken.add(x)
            return x
        k += 1


def _record_template(save: Jsav):
    recs = field(save.block(vehicles.VEHICLES_BLOCK).payload, vehicles.K_RECORDS)
    if not recs:
        raise CarError("the save has no vehicle record to copy the format from")
    return recs


def add_car(save: Jsav, model: Model, garage: Garage | None = None, spot: int | None = None,
            plate: str = DEFAULT_PLATE, donors=(), experimental: bool = False) -> dict:
    """Park a new car of the model in a free garage spot. Returns what was written."""
    if model.tag != "garage_seen":
        raise CarError("%s: no game-written save has this class parked in a garage (%s)" % (model.label, model.tag))
    bs = builds(model.model, donors)
    if not bs:
        raise CarError("%s: no build for this model (no record of it in your saves or in the tables)" % model.label)
    build = bs[0]
    gs = garages(save)
    if garage is not None and garage.prop in NOT_IN_GAME:
        raise CarError("The game has no such garage, so you couldn't get to the car. Pick another one.")
    gs = [g for g in gs if g.prop not in NOT_IN_GAME]
    usable = lambda g: experimental or (not g.ambient and g.kind in KIND_ORDER)
    if garage is None:
        gs = sorted((g for g in gs if g.free() and usable(g)), key=lambda g: (g.ambient, KIND_ORDER.get(g.kind, 3)))
        if not gs:
            raise CarError("no free garage spot" + ("" if experimental else " (ambient spots and impound lots need experimental)"))
        garage = gs[0]
    elif not usable(garage):
        raise CarError("that spot is an ambient garage or an impound lot: experimental only")
    free = garage.free()
    if spot is None:
        if not free:
            raise CarError("that garage is full")
        spot = free[0]
    elif spot not in free:
        raise CarError("spot %d is taken" % spot)
    i = _cars_inv(save)
    lst = rows._list(save, i, VEH_LIST)
    recs = vehicles.records(save)
    taken = {x & M32 for c in (V_SERIAL, V_KEY) for x in column(lst, c)} | set(recs)
    guids = rows.GuidCounter(save, step=1)
    guid = guids.next()
    serial = _fresh("serial/%08x/%x" % (model.model, guid), taken)
    key = _fresh("record/%08x/%x" % (model.model, guid), taken)
    pidx = rows.parent_index(save, i, garage.guid, add=True)
    extra = {V_IMPOUND: 0, V_PARK: _s32(SPOT[spot]), V_SERIAL: _s32(serial), V_B3: 0, V_A5: 0, V_KEY: _s32(key),
             V_BITS: PARKED_BITS, V_OWNER: 0, V_PROP: _s32(garage.prop), V_REPAIR: 0, V_PRESET: _s32(build.preset),
             V_X95: True, V_RADIO: 0}
    rows.insert_row(save, i, VEH_LIST, model.item, SPOT[spot], pidx, guid, 1, False, extra)
    child = []
    trunk = model.trunk or _trunk_from(donors, model)
    if trunk in TRUNK_ITEM:
        cg = guids.next()
        cidx = rows.parent_index(save, i, guid, add=True)
        rows.insert_row(save, i, MAIN_LIST, TRUNK_ITEM[trunk], S_TRUNK, cidx, cg)
        child.append("trunk (size %d)" % trunk)
    # the record
    plate_b = vehicles.plate_bytes(plate)
    tmpl = _record_template(save)
    footer = struct.unpack_from("<I", next(iter(recs.values())).raw, len(next(iter(recs.values())).raw) - 8)[0]
    raw = _garage_record(build, plate_b, footer)
    rec = vehicles.Record(key, raw, True, None)
    if rec.plate() is None or rec.plate()[0] != "garage" or tuple(rec.words()) != build.words:
        raise CarError("the record didn't come out in the garage form")
    new = copy.deepcopy(tmpl[-1])
    new[new.index_of(vehicles.K_ID)] = (vehicles.K_ID, rawjson.number(key))          # unsigned here (every record)
    new[new.index_of(vehicles.K_VER)] = (vehicles.K_VER, rawjson.number(1))
    crc = zlib.crc32(raw) & M32
    new[new.index_of(vehicles.K_CRC)] = (vehicles.K_CRC, rawjson.number(crc))
    data = new.first(vehicles.K_BYTES)
    data[data.index_of("$data")] = ("$data", [rawjson.number(x) for x in raw])
    tmpl.append(new)
    save.block(vehicles.VEHICLES_BLOCK).touch()
    owned = _set_owned(save, model)
    return {"model": model.label, "property": "0x%08x" % garage.prop, "spot": spot, "guid": "0x%016x" % guid,
            "serial": "0x%08x" % serial, "record": "0x%08x" % key, "plate": plate_b.decode(), "build": build.source,
            "words": len(build.words), "children": child, "owned_stat": owned}


def _trunk_from(donors, model: Model) -> int | None:
    """The trunk size the game gave this model in one of the owner's saves."""
    for d in donors:
        i = _cars_inv(d)
        veh = rows.rows_of(d, i, VEH_LIST)
        main = rows.rows_of(d, i, MAIN_LIST)
        pg = column(field(d.block(INVENTORY_BLOCK).payload, "Inventories")[i], "ParentGuids")
        for r in veh:
            if r["item"] != model.item:
                continue
            for m in main:
                if m["parent"] >= 0 and pg[m["parent"]] & rows.M64 == r["guid"] and m["slot"] == S_TRUNK:
                    for n, it in TRUNK_ITEM.items():
                        if it == m["item"]:
                            return n
    return None


def _set_owned(save: Jsav, model: Model) -> bool:
    base, qual = joaat("ownednow"), joaat("%s_base_spec" % model.name)
    for s in stats.all_stats(save):
        if s.base == base and s.qualifier == qual and s.table == "BoolData":
            if s.value is not True:
                stats.set_value(save, s, True)
            return True
    return False


# ------------------------------------------------------------------------------------------------ trackers on owned cars
TRACKER_ITEMS = {joaat(n) for n in ("vehiclemod_advanced_tracker", "vehiclemod_integrated_tracker",
                                    "vehiclemod_military_tracker", "vehiclemod_aircraft_tracker")}
TRACKER_NAME = {0x3A402C7E: "standard", 0xBCD8A25F: "advanced", 0x6CFDDD3E: "military", 0x499DEBEC: "aircraft"}
ROW_KIND = {joaat("vehiclemod_advanced_tracker"): "advanced", joaat("vehiclemod_integrated_tracker"): "standard",
            joaat("vehiclemod_military_tracker"): "military", joaat("vehiclemod_aircraft_tracker"): "aircraft"}


def _drop_words(raw: bytes, drop) -> bytes:
    """The record with those part words out: the word list shortened and its lengths, every other byte and TLV as it
    was, the record's length worked out again."""
    tag, n, flag, wc = struct.unpack_from("<IIII", raw, 26)
    words = struct.unpack_from("<%dI" % wc, raw, 42)
    keep = [w for w in words if w not in drop]
    rest = raw[42 + 4 * wc:]
    out = bytearray(raw[:26]) + struct.pack("<IIII", 1, 4 * len(keep) + 4, flag, len(keep)) + struct.pack("<%dI" % len(keep), *keep) + rest
    struct.pack_into("<I", out, 0, len(out))
    return bytes(out)


def trackers(save: Jsav) -> list[dict]:
    """Every car with a tracker: its words and rows, and whether it can be taken out (a car parked in a garage spot
    with a record of its own, as Save Garage requires)."""
    i = _cars_inv(save)
    pg = column(field(save.block(INVENTORY_BLOCK).payload, "Inventories")[i], "ParentGuids")
    main = rows.rows_of(save, i, MAIN_LIST)
    recs = vehicles.records(save)
    by_g = {g.guid: g for g in garages(save)}
    lst = rows._list(save, i, VEH_LIST)
    keys = column(lst, V_KEY)
    keycount = Counter(k & M32 for k in keys if k)
    out = []
    for r in rows.rows_of(save, i, VEH_LIST):
        key = keys[r["row"]] & M32
        rec = recs.get(key)
        words = [w for w in (rec.words() if rec else ()) if w in TRACKER_NAME]
        kids = [m for m in main if m["parent"] >= 0 and pg[m["parent"]] & rows.M64 == r["guid"] and m["item"] in TRACKER_ITEMS]
        if not words and not kids:
            continue
        parked = r["parent"] >= 0 and (pg[r["parent"]] & rows.M64) in by_g and r["slot"] in SPOT
        why = None if parked and rec and rec.tlvs() is not None and keycount[key] == 1 else (
            "not parked in a garage spot" if not parked else "no record of its own")
        model = models_by_item().get(r["item"])
        out.append({"guid": r["guid"], "item": r["item"], "label": model.label if model else "0x%08x" % r["item"],
                    "key": key, "kinds": sorted({TRACKER_NAME[w] for w in words} | {ROW_KIND[m["item"]] for m in kids}),
                    "rows": len(kids), "why": why})
    return out


@lru_cache(maxsize=None)
def models_by_item() -> dict[int, Model]:
    return {m.item: m for m in models().values()}


def remove_tracker(save: Jsav, guid: int) -> dict:
    t = [x for x in trackers(save) if x["guid"] == guid]
    if not t:
        raise CarError("that car has no tracker")
    t = t[0]
    if t["why"]:
        raise CarError("%s: %s (move it into a garage spot in the game first)" % (t["label"], t["why"]))
    rec = vehicles.records(save)[t["key"]]
    new = _drop_words(rec.raw, set(TRACKER_NAME))
    vehicles._store(rec, new)
    i = _cars_inv(save)
    pg = column(field(save.block(INVENTORY_BLOCK).payload, "Inventories")[i], "ParentGuids")
    gone = 0
    while True:
        kids = [m for m in rows.rows_of(save, i, MAIN_LIST)
                if m["parent"] >= 0 and pg[m["parent"]] & rows.M64 == guid and m["item"] in TRACKER_ITEMS]
        if not kids:
            break
        pidx = kids[0]["parent"]
        rows.remove_row(save, i, MAIN_LIST, kids[0]["row"])
        rows.drop_parent_if_unused(save, i, pidx)
        pg = column(field(save.block(INVENTORY_BLOCK).payload, "Inventories")[i], "ParentGuids")
        gone += 1
    save.block(vehicles.VEHICLES_BLOCK).touch()
    check = vehicles.records(save)[t["key"]]
    if not check.crc_ok or set(check.words()) & set(TRACKER_NAME) or check.tlvs() is None:
        raise CarError("the record didn't come out right")
    return {"car": t["label"], "record": "0x%08x" % t["key"], "removed": t["kinds"], "rows": gone}
