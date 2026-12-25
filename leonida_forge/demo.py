"""A made-up save: to look around the app without a PS5, and to test every edit without anyone's real save.

Nothing in it comes from a player. The rows are built from the game tables in data/game and laid out the way the game lays
a save out (docs/FORMAT.md), with invented amounts, plates and outfits. No PS5 has seen it and the app never exports it:
it has no container, no keystone and only the blocks Leonida Forge reads.
"""

from __future__ import annotations

import json
import zlib

from . import armory, cars, gamedata, limits, outfits, properties, story, unlock, vehicles
from .jsav import CODE_WRAPPER, SCRIPT_WRAPPER, Block, Jsav
from .joaat import joaat, key_of

LUCIA, JASON = 0xC0000002, 0xC0000003
PREFIX = 0x1E0F0A6E                                 # an invented console's GUID prefix
MAIN, VEHICLES, WEAPONS, WARDROBE, CHARACTER = 1, 2, 3, 4, 5
LIST_KEY = {MAIN: "$0xfc8f2620", VEHICLES: "$0x6ebbccb1", WEAPONS: "$0xc500ddf4", WARDROBE: "$0x9098d12e",
            CHARACTER: "$0x1085013f"}
CASH_BOXES = ((0x26457C8E, 0x006854CF, 15000), (0x33894998, 0x81CC2559, 85000), (0x00FC0216, 0x9E5F7B71, 22480))
VEHICLE_COLUMNS = (cars.V_IMPOUND, cars.V_PARK, cars.V_SERIAL, cars.V_B3, cars.V_A5, cars.V_KEY, cars.V_BITS, cars.V_OWNER,
                   cars.V_PROP, cars.V_REPAIR, cars.V_PRESET, cars.V_X95, cars.V_RADIO)
WEAPON_COLUMNS = (armory.DAMAGE, armory.ATTACH, armory.X73, armory.LOCATIONS, armory.SOURCES, armory.FAVOURITE,
                  armory.X08, armory.X59)
STANDARD_TRACKER, ADVANCED_TRACKER = 0x3A402C7E, 0xBCD8A25F

GUNS = {"lucia": ("Girardi ES9", "Wortham W-10", "Duke 1922"), "jason": ("Girardi ES9", "Wortham W-10")}
CARRIED = {"lucia": (("Zombix", 2), ("Adrenaline", 1), ("Pistol ammo", 64), ("SMG ammo", 180)),
           "jason": (("Zombix", 4), ("Cigarettes", 12), ("Pistol ammo", 100), ("SMG ammo", 45), ("Shotgun ammo", 20))}
OWNED_PROPERTIES = (0x72254FB4, 0x82398B06)         # Thompson Court Garage (2 spots), Shore Court Garage


def _s32(v: int) -> int:
    v &= 0xFFFFFFFF
    return v - (1 << 32) if v >= 1 << 31 else v


def _col(kind: str, values) -> dict:
    return {"$content": kind, "$data": list(values)}


def _data(h: int) -> dict:
    return {"$data": "0x%08x" % h}


class _Inventory:
    """Rows with real parents; the index tables (ParentGuids, Items) are worked out at the end, as the game stores them."""

    low = 0x80000000

    def __init__(self, inventory_id: int, top: int):
        self.id, self.rows = inventory_id, {n: [] for n in LIST_KEY}
        self.top = self.add(MAIN, joaat("sp_player"), joaat("slotid_none"), None, guid=top)

    def add(self, list_no: int, item: int, slot: int, parent: int | None, qty: int = 1, equipped: bool = False,
            guid: int | None = None, **more) -> int:
        if guid is None:
            _Inventory.low += 0x10
            guid = PREFIX << 32 | _Inventory.low
        self.rows[list_no].append(dict(guid=guid, parent=guid if parent is None else parent, item=item & 0xFFFFFFFF,
                                       slot=slot & 0xFFFFFFFF, qty=qty, eq=equipped, more=more))
        return guid

    def build(self, history: list[int], awards: list[int]) -> dict:
        order: list[int] = []                       # ParentGuids: every row that has a child, in the order met
        for rows in self.rows.values():
            for r in rows:
                if r["parent"] not in order:
                    order.append(r["parent"])
        index = {g: i for i, g in enumerate(order)}
        out: dict = {key_of(joaat("InventoryId")): _s32(self.id)}
        items = []
        for n, rows in self.rows.items():
            rows.sort(key=lambda r: index[r["parent"]])          # a parent's children sit together
            items += [(i << 4) | n for i in range(len(rows))]
            t = {"Guids": _col("int64_array", (r["guid"] for r in rows)),
                 "ParentGuidIndices": _col("int_array", (index[r["parent"]] for r in rows)),
                 "ItemIds": _col("int_array", (r["item"] for r in rows)),
                 "SlotIds": _col("int_array", (r["slot"] for r in rows)),
                 "Quantities": _col("int64_array", (r["qty"] for r in rows)),
                 "EquippedFlags": [r["eq"] for r in rows]}
            t = {key_of(joaat(k)): v for k, v in t.items()}
            extra = {VEHICLES: VEHICLE_COLUMNS, WEAPONS: WEAPON_COLUMNS}.get(n, ())
            for c in extra:
                values = [r["more"].get("columns", {}).get(c, 0) for r in rows]
                t[c] = [bool(v) for v in values] if c in (cars.V_X95, armory.FAVOURITE, armory.X08, armory.X59) else _col(
                    "char_array" if c == armory.X73 else "int_array", values)
            if n == WARDROBE:
                t[key_of(joaat("WearStatusHashes"))] = _col("int_array", (0 for _ in rows))
            if n == CHARACTER:
                t["$0x98874c72"] = [{"$data": "UNNAMED_CHARACTER"} for _ in rows]
            out[LIST_KEY[n]] = t
        out[key_of(joaat("Items"))] = _col("int_array", items)
        out[key_of(joaat("ParentGuids"))] = _col("int64_array", order)
        out[armory.K_AWARDS] = {armory.K_AWARD_IDS: _col("int_array", awards),
                                armory.K_AWARD_COUNTS: _col("int_array", (1 for _ in awards))}
        out[armory.K_HISTORY] = [_data(g) for g in sorted(history)]
        return out


# ------------------------------------------------------------------------------------------------ the pieces
def _garments(who: str) -> tuple[list[dict], list[dict]]:
    """(what the character owns, what they wear): one worn piece per kind of clothing, and a spread of the rest."""
    choices = [e for e in unlock.garment_choices(who, story=False) if e.get("s") and gamedata.garment_labels().get(int(e["id"], 16))]
    worn, used = [], set()
    for cat in ("tops", "bottoms", "shoes", "glasses"):
        for e in choices:
            if e.get("cat") == cat and e["s"] not in used:
                worn.append(e)
                used.add(e["s"])
                break
    owned = worn + [e for n, e in enumerate(choices) if n % 37 == 5 and e not in worn]
    return owned, worn


def _character(inv: _Inventory, who: str) -> dict:
    """One character's rows: clothes, hair, guns, ammo and pockets."""
    me = inv.add(CHARACTER, joaat("character"), joaat("slotid_character_%d" % (who == "jason")), inv.top)
    wardrobe = inv.add(MAIN, joaat("wardrobe"), joaat("slotid_wardrobe"), me)
    hair = int(unlock.hair_choices(who)[0]["id"], 16)
    inv.add(MAIN, hair, 0x68146FBF, wardrobe, equipped=True)
    owned, worn = _garments(who)
    for e in owned:
        inv.add(WARDROBE, int(e["id"], 16), int(e["s"], 16), wardrobe, equipped=e in worn)
    # guns: stored in the car's trunk, each with its standard kit and factory parts
    box = inv.add(MAIN, joaat("weapon_container"), joaat("slotid_weapon_container"), me)
    stored = {armory.ATTACH: 0xFFFFFFFF, armory.SOURCES: inv.id, armory.FAVOURITE: True, armory.X08: True}
    recipes, guns = armory.recipes(), []
    for text in GUNS[who]:
        gun = armory.find_gun(text)
        r = recipes[gun]
        row = inv.add(WEAPONS, gun, armory.S_OWNED, box, columns=stored)
        kit = inv.add(MAIN, r.kit, r.kit_slot, row, equipped=True)
        for item, slot in r.parts:
            inv.add(MAIN, item, slot, kit, equipped=True)
        # one bought part to switch to: another part at a slot the gun has, owned but not fitted
        slots = {slot for _, slot in r.parts}
        for h, e in sorted(gamedata.item_db().items()):
            if e.get("k") == "attachment" and "%08x" % gun in (e.get("g") or ()) and int(e["s"], 16) in slots \
                    and h not in {i for i, _ in r.parts} and e.get("t"):
                inv.add(MAIN, h, int(e["s"], 16), kit)
                break
        guns.append(gun)
    by_label = {lim.label: lim.item for lim in limits.all_limits()}
    for text, qty in CARRIED[who]:
        inv.add(MAIN, by_label[text], joaat("slotid_ammo" if "ammo" in text else "slotid_pocket"), me, qty)
    return {"hair": hair, "owned": [int(e["id"], 16) for e in owned], "worn": [int(e["id"], 16) for e in worn], "guns": guns}


def _bank(inv: _Inventory) -> int:
    account = inv.add(MAIN, joaat("bank_checking"), joaat("slotid_banks"), inv.top)
    for box, slot, amount in CASH_BOXES:
        b = inv.add(MAIN, box, joaat("slotid_currency_cash_container"), account)
        inv.add(MAIN, joaat("currency_cash"), slot, b, amount)
    savings = inv.add(MAIN, joaat("bank_savings"), joaat("slotid_banks"), inv.top)
    b = inv.add(MAIN, 0xCFEFDCF1, joaat("slotid_currency_cash_container"), savings)
    inv.add(MAIN, joaat("currency_cash"), joaat("slotid_currency_cash_5000"), b, 5000)
    return sum(a for _, _, a in CASH_BOXES)


def _properties(inv: _Inventory) -> dict[int, int]:
    """The owned garages; {property: the GUID of its own (not ambient) garage row}."""
    storage: dict[int, int] = {}
    garages = {}
    for p in properties.table().values():
        if p["kind"] == "impound":
            continue
        if p["storage"] not in storage:
            storage[p["storage"]] = inv.add(MAIN, p["storage"], joaat("slotid_property_storage"), inv.top)
    for pid in OWNED_PROPERTIES:
        p = properties.table()[pid]
        row = inv.add(MAIN, pid, joaat("slotid_property"), storage[p["storage"]])
        for container, slot, _, garage, _ in p["containers"]:
            c = inv.add(MAIN, container, slot, row)
            g = inv.add(MAIN, garage, joaat("slotid_garage"), c)
            if slot != cars.S_AMBIENT:
                garages[pid] = g
    # a storage nothing is in yet still has one row under it in the game (a mailbox): keep every one of them used
    for s in storage.values():
        inv.add(MAIN, joaat("property_jason_mailbox_cash_storage"), joaat("slotid_currency_cash_container"), s)
    return garages


def _record(model: cars.Model, plate: str, street: bool = False, tracker: int | None = None) -> bytes:
    b = cars.builds(model.model)[0]
    if tracker:
        b = cars.Build(b.header, b.words + (tracker,), b.preset, b.source)
    raw = cars._garage_record(b, plate.encode(), 3)
    if street:                                       # a car out on the street keeps its state in TLVs 2 to 9
        end = raw[-12:]
        body = raw[:len(raw) - 12 - 20]              # without the plate TLV and the end marker
        for tag in range(2, 10):
            data = plate.encode() if tag == cars.PLATE_TAG else bytes(4)
            body += b"".join(x.to_bytes(4, "little") for x in (tag, len(data), 0)) + data
        raw = (len(body) + 12).to_bytes(4, "little") + body[4:] + end
    return raw


def _garage(inv: _Inventory, garages: dict[int, int]) -> list[dict]:
    records = []

    def car(label: str, plate: str, parent: int, slot: int, prop: int = 0, **how) -> None:
        m = cars.find_model(label)
        key = joaat("demo/record/" + label)
        raw = _record(m, plate, **how)
        parked = bool(prop)
        inv.add(VEHICLES, m.item, slot, parent, equipped=not parked, columns={
            cars.V_PARK: _s32(slot) if parked else 0, cars.V_SERIAL: _s32(joaat("demo/serial/" + label)), cars.V_KEY: _s32(key),
            cars.V_BITS: cars.PARKED_BITS if parked else 2080, cars.V_OWNER: 0 if parked else _s32(joaat("player_lucia")),
            cars.V_PROP: _s32(prop), cars.V_X95: True})
        records.append({vehicles.K_ID: key, vehicles.K_VER: 1, vehicles.K_CRC: zlib.crc32(raw), vehicles.K_BYTES: _col("char_array", raw)})

    store = inv.add(MAIN, joaat("vehicle_storage"), joaat("slotid_vehicle_storage"), inv.top)
    personal = inv.add(MAIN, joaat("vehicle_storage_personal"), 0x55A21112, store)
    car("Toros", "SUN  RYZ", personal, cars.SPOT[0], street=True, tracker=ADVANCED_TRACKER)
    car("Banshee", "PLM  086", garages[OWNED_PROPERTIES[0]], cars.SPOT[1], OWNED_PROPERTIES[0], tracker=STANDARD_TRACKER)
    car("Comet S2", "OCN  DRV", garages[OWNED_PROPERTIES[1]], cars.SPOT[0], OWNED_PROPERTIES[1])
    return records


def _stats(bank: int, guns: int) -> dict:
    """The stats block: every value the edits read or keep in step, and a few to look at."""
    total, lucia, jason = 0x5B5EEFFE, 0xB3634B85, 0x25350E5C
    rows: dict[str, list] = {t: [] for t in ("IntData", "FloatData", "BoolData", "UInt32Data", "UInt64Data")}
    for who in (lucia, jason):
        for name, value in (("moneyownednowbank", bank), ("moneyownednow", bank), ("moneyownednowpocket", 0), ("moneyownednowsavings", 5000)):
            rows["IntData"].append((joaat(name), 0, who, value))
    rows["UInt32Data"] += [(properties.OWNED_STAT, 0, total, len(OWNED_PROPERTIES)), (armory.STUDIED, armory.WEAPONS_QUAL, total, guns),
                           (armory.STUDIED, armory.STD_QUAL, total, guns)]
    rows["FloatData"].append((armory.PROGRESS, armory.DISCOVERED_QUAL, total, "%.6f" % (min(guns, 50) / 50 * 100)))
    rows["UInt64Data"].append((joaat("spent"), joaat("consumable_pocket_pills_001"), total, 45))
    have = {cars.find_model(x).name for x in ("Toros", "Banshee", "Comet S2")}
    for m in cars.models().values():
        if m.tag == "garage_seen" and m.name:
            rows["BoolData"].append((joaat("ownednow"), joaat(m.name + "_base_spec"), total, m.name in have))
    unique: list[list[int]] = [[], [], []]

    def index(kind: int, h: int) -> int:
        if h not in unique[kind]:
            unique[kind].append(h)
        return unique[kind].index(h)

    out = {}
    value_kind = {"IntData": "int_array", "UInt32Data": "int_array", "UInt64Data": "int64_array", "FloatData": "float_array"}
    for table, rs in rows.items():
        t = {name: _col("int_array", (index(n, r[n]) for r in rs)) for n, name in enumerate(("baseIds", "itemIds", "scopes"))}
        values = [r[3] for r in rs]
        t["DataValues"] = values if table == "BoolData" else _col(value_kind[table], values)
        out[key_of(joaat(table))] = {key_of(joaat(k)): v for k, v in t.items()}
    for n, name in enumerate(("UniqueBaseIds", "UniqueItemIds", "UniqueScopes")):
        out[key_of(joaat(name))] = _col("int_array", unique[n])
    return out


def _appearance(looks: dict[str, dict]) -> dict:
    entries = []
    for who in ("jason", "lucia"):
        kits = lambda ids: [{outfits.K_KIT: _data(h), outfits.K_STATE: _data(outfits.BASE)} for h in ids]
        record = lambda slot, ids, name: {"$key": "0x%08x" % slot, outfits.K_KITS: kits(ids), outfits.K_PEDS: [],
                                          outfits.K_LABEL: _data(name), outfits.K_FLAG: 0}
        worn = 0x9D26590D                            # the record of clothes put on one by one
        records = [record(s, looks[who]["worn"] if s == outfits.OUTFIT_SLOTS[0] else (),
                          outfits.OUTFIT if s == outfits.OUTFIT_SLOTS[0] else 0) for s in outfits.OUTFIT_SLOTS]
        records += [record(worn, looks[who]["worn"], 0), record(0x3DB5F65A, [looks[who]["hair"]], 0)]
        entries.append({"$key": outfits.ENTRY[who], outfits.K_SAVED: sorted(records, key=lambda r: r["$key"]),
                        outfits.K_ACTIVE: _data(worn), outfits.K_PREFERRED: _data(worn)})
    return {outfits.K_ENTRIES: entries}


def _unlocks(looks: dict[str, dict]) -> dict:
    """The unlock list: owned garments at 15, the rest at 0; every gun kit and property the game knows."""
    mine = set(looks["lucia"]["owned"]) | set(looks["jason"]["owned"])
    ids, states = [], []
    for h, e in gamedata.item_db().items():
        if e.get("k") == "clothing" and "game" in (e.get("tg") or ()):
            ids.append(h)
            states.append(15 if h in mine else 0)
        elif e.get("k") == "weapon_kit":
            ids.append(h)
            states.append(14 if e.get("b") else 0)
    for pid in properties.table():
        ids.append(pid)
        states.append(15 if pid in OWNED_PROPERTIES else 0)
    return {key_of(joaat("UnlockItemHashArray")): _col("int_array", ids),
            key_of(joaat("UnlockItemPackedDataArray")): _col("char_array", states), "$0x56585b94": 0}


def _ledger(bank: int) -> dict:
    entry = lambda n, delta, balance: {"$0x9d8e7980": n, "$0x6d0bd92f": LUCIA, "$0xf0e40798": _data(0), "$0x37f7ebed": _data(0),
                                       "$0xd876c338": _data(0), "$0xcfcdc72c": 0, "$0x706a1287": 0, "$0xa662d8be": delta,
                                       "$0x818f6f6d": balance}
    lists = {"$0x92a8e532": [], "$0x1e1e8a08": [entry(1, bank + 15, bank + 15), entry(2, -15, bank)], "$0xf4a14422": []}
    return {"$0x6296c122": {"$0x45a134ec": lists}}


# The missions that decide what can be given already are all done in the example save.
FINISHED = tuple(r for m in story.MISSIONS + story.CLOTHES_SHOPPING for r in m.done)


def _completion() -> dict:
    records = [{story.K_ID: _data(r), "$0x56a4ee91": 2} for r in sorted(FINISHED, key=_s32)]
    return {story.PATH[1]: {story.PATH[2]: {story.PATH[3]: records}}}


# ------------------------------------------------------------------------------------------------ the save
def build() -> Jsav:
    """The made-up save, freshly built (about 60 KB)."""
    _Inventory.low = 0x80000000
    top = PREFIX << 32 | 0x80000001
    lucia, jason = _Inventory(LUCIA, top), _Inventory(JASON, top)
    bank = _bank(lucia)
    records = _garage(lucia, _properties(lucia))
    looks = {"lucia": _character(lucia, "lucia"), "jason": _character(jason, "jason")}
    guns = sorted(set(looks["lucia"]["guns"]) | set(looks["jason"]["guns"]))
    code = {
        joaat("MasterVersion"): {key_of(joaat("saveVersion")): 15},
        0xD3F59A5E: {key_of(joaat("Inventories")): [lucia.build(looks["lucia"]["guns"], [0xBC4DD2D7]),
                                                    jason.build(looks["jason"]["guns"], [0xBC4DD2D7])]},
        0x0635CBD9: _stats(bank, len(guns)),
        vehicles.VEHICLES_BLOCK: {vehicles.K_RECORDS: records},
        outfits.APPEARANCE: _appearance(looks),
        armory.COMPENDIUM: {armory.K_DISC: [{"$0x53786a88": armory.WEAPON_TYPE, "$0x872289a1": _col("int_array", guns),
                                             "$0x4b621302": _col("int_array", (1 for _ in guns))}]},
        0x6DF5D2CF: _unlocks(looks),
        joaat("SimpleVariables"): {key_of(joaat(k)): v for k, v in (
            ("GameClockHour", 13), ("GameClockMinute", 45), ("GameClockSecond", 0))},
        joaat("PlayerPed"): {key_of(joaat("Position")): {"$x": "-480.500000", "$y": "1213.250000", "$z": "3.380000"}},
    }
    script = {0x6296C122: _ledger(bank), story.COMPLETION: _completion()}
    text = lambda o: _numbers(json.dumps(o, separators=(",", ":"))).encode()
    blocks = [Block("code", h, 1, 0, text({key_of(CODE_WRAPPER): {key_of(h): v}})) for h, v in code.items()]
    blocks += [Block("script", h, 1, 0, text({key_of(SCRIPT_WRAPPER): v})) for h, v in script.items()]
    gaps = [b'{"CodeSaveBlocks":[\r\n'] + [b",\r\n"] * (len(code) - 1) + [b'],\r\n"ScriptSaveBlocks":[\r\n'] \
        + [b",\r\n"] * (len(script) - 1) + [b"]\r\n}"]
    save = Jsav(3, bytes(8), blocks, gaps, 0)
    return Jsav.parse(save.build() + bytes(8))


def _numbers(text: str) -> str:
    """The game writes its floats as bare numbers with 6 decimals; json.dumps would shorten them, so they were kept as
    strings until here."""
    import re
    return re.sub(r'"(-?\d+\.\d{6})"', r"\1", text)
