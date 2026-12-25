"""Cars: the inventory rows, their records (build and plate), and the plate edit.

THE ROW (vehicles list of an inventory; Lucia's inventory holds every car of both characters in saves seen so far):
  the six usual columns, then 13 more (Save Garage's garage.py names them): $0xd65b1f97 SaveKeys is the id of the
  car's record (0: no record yet), $0x851442d9 its serial, $0xfb1eff6a Owners (0 shared, or player_jason/lucia), ...
  Under it (main list): wear rows, the trunk, and a row per mod-shop part bought for it.

THE RECORD (block $0x7e56d644, list $0x74b31be3 of {id, version 1, crc, bytes}): crc is zlib CRC-32 of the bytes.
  0   u32 the record's length, then u32 0, 10, 1
  20  u32 the model hash (garagedata MODELS' second field: cheetah2 = 0x0d4e5f4d)
  26  TLV 1: u32 tag 1, u32 4*wc+4, u32 flag 0, u32 wc, then wc u32 part words (the build: every part fitted)
  then TLVs {u32 tag 1-9, u32 length, u32 flag, data} and the end marker {0xffffffff, u32, 0}
  tag 7 is the 8-byte plate. A parked car's record ("garage form") has only tag 7; a car that was out on the street
  has tags 2-9 as well (its state there).
All 13 records of our saves decode this way with a matching CRC (and all 839 Save Garage checked).

THE PLATE (Save Garage's PLATES notes, tested on PS5s): 8 positions, A-Z and 0-9; positions 4 and 5 sit under the
state emblem and stay blank: "ABC  DEF". A short left half starts at position 1, a short right half ends at position
8; 7 or 8 characters without a space are one block ending at position 8. "BOB  RU" is the game's placeholder (no
plate). A plate_text part word in the build makes the game show that word's plate and write it back over tag 7, so
setting a plate also takes those words out. Only garage-form records are changed: a street record's plate swaps with
the placeholder from one save to the next.
"""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass

from . import catalog, gamedata, rawjson
from .jsav import Jsav
from .tables import column, field
from .tree import Node, inventories

M32 = 0xFFFFFFFF
VEHICLES_BLOCK = 0x7E56D644
K_RECORDS, K_ID, K_VER, K_CRC, K_BYTES = "$0x74b31be3", "$0x1b60404d", "$0x68c27e33", "$0x5405a4f4", "$0x08ccb621"
V_KEY, V_SERIAL, V_OWNER = "$0xd65b1f97", "$0x851442d9", "$0xfb1eff6a"
PLATE_TAG, PLATE_LEN = 7, 8
PLACEHOLDER = b"BOB  RU"
PLATE_CHARS = re.compile(r"[A-Z0-9]+")


class VehicleEditError(Exception):
    pass


@dataclass
class Record:
    id: int
    raw: bytes
    crc_ok: bool
    obj: rawjson.Obj               # the record in the save, edited in place

    @property
    def model(self) -> int | None:
        return struct.unpack_from("<I", self.raw, 20)[0] if self.layout_ok else None

    @property
    def layout_ok(self) -> bool:
        return len(self.raw) >= 54 and struct.unpack_from("<IIII", self.raw) == (len(self.raw), 0, 10, 1)

    def tlvs(self) -> list[tuple[int, int, int, int]] | None:
        """[(tag, data offset, length, flag)] after the word list, or None when the layout isn't the known one."""
        if not self.layout_ok:
            return None
        tag, n, flag, wc = struct.unpack_from("<IIII", self.raw, 26)
        if tag != 1 or flag != 0 or n != 4 * wc + 4:
            return None
        pos, out = 42 + 4 * wc, []
        while pos + 12 <= len(self.raw):
            t, n, f = struct.unpack_from("<III", self.raw, pos)
            if t == M32:
                return out if pos + 12 == len(self.raw) and f == 0 else None
            if not 1 <= t <= 9 or pos + 12 + n > len(self.raw) - 12:
                return None
            out.append((t, pos + 12, n, f))
            pos += 12 + n
        return None

    def words(self) -> tuple[int, ...]:
        if self.tlvs() is None:
            return ()
        wc = struct.unpack_from("<I", self.raw, 38)[0]
        return struct.unpack_from("<%dI" % wc, self.raw, 42)

    def plate(self) -> tuple[str, int, bytes] | None:
        """(form, offset, 8 bytes): form 'garage' (tag 7 only) or 'street'."""
        t = self.tlvs()
        if t is None:
            return None
        p = [x for x in t if x[0] == PLATE_TAG]
        if len(p) != 1 or p[0][2] != PLATE_LEN or p[0][3] != 0:
            return None
        return ("garage" if len(t) == 1 else "street"), p[0][1], self.raw[p[0][1]:p[0][1] + PLATE_LEN]

    def plate_text(self) -> str:
        p = self.plate()
        if p is None:
            return "?"
        b = p[2]
        if b.rstrip(b" \0") == PLACEHOLDER:
            return "(none yet)"
        return b.rstrip(b"\0").decode("ascii", "replace")


@dataclass
class Car:
    node: Node
    key: int
    serial: int
    owner: int
    record: Record | None

    @property
    def model_label(self) -> str:
        if self.record and self.record.model is not None:
            m = gamedata.model_labels().get(self.record.model)
            if m:
                return m[1]
        return self.node.name

    @property
    def place(self) -> str:
        """The row's parents up to the property, by name: 'garage_02 < property_xyz'."""
        names, n, inv = [], self.node, self._inv
        for _ in range(4):
            p = inv.by_guid.get(n.parent) if n.parent is not None else None
            if p is None:
                break
            names.append(p.name)
            n = p
        return " < ".join(names)


def records(save: Jsav) -> dict[int, Record]:
    out = {}
    for r in field(save.block(VEHICLES_BLOCK).payload, K_RECORDS) or []:
        raw = bytes(int(x) for x in r.get(K_BYTES).get("$data"))
        crc = int(r.get(K_CRC)) & M32
        out[int(r.get(K_ID)) & M32] = Record(int(r.get(K_ID)) & M32, raw, zlib.crc32(raw) & M32 == crc, r)
    return out


def cars(save: Jsav) -> list[Car]:
    recs = records(save)
    out = []
    for inv in inventories(save):
        v = field(save.block(0xD3F59A5E).payload, "Inventories")[inv.index].get("$0x6ebbccb1")
        if v is None:
            continue
        keys, serials, owners = column(v, V_KEY), column(v, V_SERIAL), column(v, V_OWNER)
        for n in inv.in_list("vehicles"):
            k = int(keys[n.index]) & M32 if n.index < len(keys) else 0
            c = Car(n, k, int(serials[n.index]) if n.index < len(serials) else 0,
                    int(owners[n.index]) & M32 if n.index < len(owners) else 0, recs.get(k) if k else None)
            c._inv = inv
            out.append(c)
    return out


def fitted(record: Record) -> list[tuple[str, list[str], bool]]:
    """[(slot label, names of the fitted parts, stock?)] for the car's mod-shop slots, from its build's words."""
    words = set(record.words())
    names, items, cat = gamedata.part_names(), gamedata.part_items(), catalog.get()
    out = []
    for suffix, label, options, stock in gamedata.mod_slots(record.model or 0):
        on = [w for w in options if w in words]
        if not on:
            continue
        shown = [names.get(w) or (cat.item(items[w]) if w in items else "0x%08x" % w) for w in on]
        out.append((label, shown, set(on) <= set(stock)))
    return out


def plate_bytes(text: str) -> bytes:
    """The 8 bytes of a plate written by a person, laid out as the game lays its plates out (see the notes above)."""
    t = text.strip().upper()
    parts = t.split()
    if len(parts) == 2:
        left, right = parts
    elif len(parts) == 1 and len(t) >= 7:
        left, right = t[:3], t[3:]                     # one block across the emblem
    elif len(parts) == 1:
        left, right = t[:-3], t[-3:]
    else:
        raise VehicleEditError("a plate is one or two groups of letters and digits")
    if not left or not PLATE_CHARS.fullmatch(left + right):
        raise VehicleEditError("a plate uses A-Z and 0-9 only, with something on both sides of the emblem")
    if len(left + right) > PLATE_LEN or len(left) > 3 or (len(right) > 3 and len(parts) == 2):
        raise VehicleEditError("at most 3 characters each side of the emblem, or one block of 7-8")
    b = ((left + right).rjust(PLATE_LEN) if len(right) > 3 else left.ljust(3) + "  " + right.rjust(3)).encode()
    if b.rstrip(b" ") == PLACEHOLDER or (left, right) == ("BOB", "RU"):
        raise VehicleEditError("that's the game's 'no plate' placeholder")
    return b


def _store(rec: Record, raw: bytes) -> None:
    obj = rec.obj
    i = obj.index_of(K_BYTES)
    data = obj[i][1]
    j = data.index_of("$data")
    data[j] = ("$data", [rawjson.number(b) for b in raw])
    old = int(obj.get(K_CRC))
    crc = zlib.crc32(raw) & M32
    k = obj.index_of(K_CRC)
    obj[k] = (K_CRC, rawjson.number(crc - (1 << 32) if old < 0 and crc >= 1 << 31 else crc))
    rec.raw, rec.crc_ok = raw, True


def set_plate(save: Jsav, record_id: int, text: str) -> tuple[str, str, int]:
    """Write a plate into a parked car's record. Returns (old plate, new plate, plate words dropped)."""
    owner = [c for c in cars(save) if c.key == record_id & M32]
    if not owner:
        raise VehicleEditError("no car uses record %d" % record_id)
    spot = owner[0]._inv.by_guid.get(owner[0].node.parent)
    if spot is None or not (spot.internal or "").startswith("garage_0"):
        raise VehicleEditError("only a car parked in a garage spot is changed (not an edition, personal or impounded "
                               "car), as Save Garage found on PS5s")
    rec = records(save).get(record_id & M32)
    if rec is None:
        raise VehicleEditError("no vehicle record %d" % record_id)
    if not rec.crc_ok:
        raise VehicleEditError("that record's CRC doesn't match its bytes; leaving it alone")
    p = rec.plate()
    if p is None:
        raise VehicleEditError("that record isn't laid out the known way")
    if p[0] != "garage":
        raise VehicleEditError("that car's record is in its street form; its plate swaps with the placeholder from "
                               "save to save, so park it in a garage, save, and edit that save")
    new = plate_bytes(text)
    old_text = rec.plate_text()
    raw = bytearray(rec.raw)
    raw[p[1]:p[1] + PLATE_LEN] = new
    drop = gamedata.plate_words()
    words = list(rec.words())
    keep = [w for w in words if w not in drop]
    dropped = len(words) - len(keep)
    if dropped:
        wc = len(words)
        raw = raw[:42] + struct.pack("<%dI" % len(keep), *keep) + raw[42 + 4 * wc:]
        struct.pack_into("<I", raw, 0, len(raw))
        struct.pack_into("<II", raw, 30, 4 * len(keep) + 4, 0)
        struct.pack_into("<I", raw, 38, len(keep))
    _store(rec, bytes(raw))
    check = Record(rec.id, bytes(raw), True, rec.obj)
    if check.tlvs() is None or check.plate() is None or check.plate()[2] != new:
        raise VehicleEditError("the new record didn't read back right")
    save.block(VEHICLES_BLOCK).touch()
    return old_text, new.decode(), dropped


# ---------------------------------------------------------------- parts (rims, a spoiler and calipers tested on a PS5)
# A fitted part is a word in the build (TLV 1). For a part bought at the mod shop the game also writes a row under the
# car, holding the part's shop item at slotid_vmod_<model>_base_<slot> (our Tempesta: rims, wheel size, spoiler finish
# and engine stage each have one). Swapping a part changes the word and, when such a row exists, that row's ItemId to
# the new part's item; nothing is added or removed, so the record's length stays the same.

def _find_car(save: Jsav, target: str) -> Car:
    cs = [c for c in cars(save) if c.record]
    if target.isdigit():
        hits = [c for c in cs if c.key == int(target)]
    else:
        hits = [c for c in cs if target.lower() in c.model_label.lower()]
    if len(hits) != 1:
        raise VehicleEditError("no car %r" % target if not hits else "several cars match: " +
                               ", ".join("%s (%d)" % (c.model_label, c.key) for c in hits))
    return hits[0]


def part_options(save: Jsav, target: str, slot_text: str | None = None):
    """(car, [(suffix, label, [(word, name, fitted, stock)])]) for the car's slots (or one slot)."""
    c = _find_car(save, target)
    words, names, items, cat = set(c.record.words()), gamedata.part_names(), gamedata.part_items(), catalog.get()
    out = []
    for suffix, label, opts, stock in gamedata.mod_slots(c.record.model or 0):
        if slot_text and slot_text.lower() not in (suffix.lower(), label.lower()):
            continue
        out.append((suffix, label, [(w, names.get(w) or (cat.item(items[w]) if w in items else "0x%08x" % w),
                                     w in words, w in stock) for w in opts]))
    return c, out


def swappable(record: Record) -> list[str]:
    """The slots set_part can change on this car: those with exactly one of their options fitted."""
    words = set(record.words())
    return [suffix for suffix, _, options, _ in gamedata.mod_slots(record.model or 0) if sum(w in words for w in options) == 1]


def set_part(save: Jsav, target: str, slot_text: str, option_text: str) -> tuple[Car, str, str, str, bool]:
    """Fit another option in one of the car's slots. Returns (car, slot label, old name, new name, row changed)."""
    c, slots = part_options(save, target, slot_text)
    if len(slots) != 1:
        raise VehicleEditError("choose one slot of: " + ", ".join(lab for _, lab, _ in part_options(save, target)[1]))
    spot = c._inv.by_guid.get(c.node.parent)
    if spot is None or not (spot.internal or "").startswith("garage_0"):
        raise VehicleEditError("only a car parked in a garage spot is changed")
    suffix, label, opts = slots[0]
    on = [o for o in opts if o[2]]
    if len(on) != 1:
        raise VehicleEditError("the %s slot has %d parts fitted; only a slot with exactly one is changed" % (label, len(on)))
    t = option_text.strip().lower()
    want = [o for o in opts if (t.startswith("0x") and o[0] == int(t, 16)) or o[1].lower() == t]
    if len(want) != 1:
        raise VehicleEditError("no single %s option called %r (see: car-part SAVE CAR '%s')" % (label, option_text, label))
    old, new = on[0], want[0]
    if old[0] == new[0]:
        return c, label, old[1], new[1], False
    items = gamedata.part_items()
    row = [k for k in c.node.children if items.get(old[0]) is not None and k.item == items[old[0]]]
    if row and new[0] not in items:
        raise VehicleEditError("the fitted part has a shop row under the car but the new one has no shop item")
    rec = c.record
    words = list(rec.words())
    i = words.index(old[0])
    raw = bytearray(rec.raw)
    struct.pack_into("<I", raw, 42 + 4 * i, new[0])
    _store(rec, bytes(raw))
    if row:
        from .tree import set_column
        set_column(save, row[0], "ItemIds", items[new[0]])
    save.block(VEHICLES_BLOCK).touch()
    return c, label, old[1], new[1], bool(row)
