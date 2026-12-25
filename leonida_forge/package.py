"""A decrypted save's zip: open it, put an edited save back into it, and take the image out of an encrypted one.

The route a PS5 accepted (docs/lab/PS5-LOG.md):
  1. Decrypting a save (GarlicTransfer or garlicsaves.com) gives a zip with one folder per save slot,
     sdimg_SAVEDATASARCnnnn/: SARCnnnn (the save itself), chives.dat, chives.json and sce_sys/ (param.sfo, keystone, icon).
  2. pack: the same folder with only SARCnnnn replaced by the edited one. The keystone must stay: without it the PS5
     deletes the save as corrupted. chives.dat is the container the edited save is packed back into when it is encrypted.
  3. Encrypting that zip gives one encrypted image, sdimg_SAVEDATASARCnnnn (8 MiB), which goes back to the PS5.
  Or Garlic SaveMgr on a jailbroken PS5: it downloads the saves in the same folders with the game's own layer still on
  (unwrap takes it off), and imports the folder from pack as it is, unzipped.
  4. unpack: take that image out of an encrypted zip, for a transfer tool that sends files as they are.
"""

from __future__ import annotations

import io
import json
import os
import re
import struct
import zipfile
from dataclasses import dataclass

from . import asav, sfo
from .jsav import MAGIC, Jsav

SLOT_FOLDER = re.compile(r"^((?:.*/)?((?:sdimg_)?SAVEDATA(SARC\d{4})))/")
IMAGE = re.compile(r"^(?:.*/)?((?:sdimg_)?SAVEDATA(?:SARC\d{4}|\w+)|sdimg_sce_sdmemory)$")
NEEDED = ("chives.dat", "chives.json", "sce_sys/param.sfo", "sce_sys/keystone")
PFS_MAGIC = struct.pack("<I", 20130315)
PFS_BLOCK = 0x10000
STAMP = (2026, 1, 1, 0, 0, 0)           # a zip has no dates before 1980; GarlicSaves' own zips carry none
MAX_UNZIPPED = 512 << 20                # a decrypted slot is about 5 MB; this only stops a zip bomb

ROOM_MIN = 0x10000                      # room after the container: at least 64 KiB,
ROOM_PART = 16                          # or a sixteenth of the container, whichever is more

STILL_ENCRYPTED = ("This save is still encrypted. Decrypt it first (GarlicTransfer: Encrypt / Decrypt, or Decrypt on "
                   "garlicsaves.com, or the decrypted download in Garlic SaveMgr), then open the zip you get back.")


class PackageError(Exception):
    pass


@dataclass(frozen=True)
class Slot:
    sarc: str           # "SARC0013"
    path: str           # its folder inside the zip, e.g. "sdimg_SAVEDATASARC0013"
    title: str = ""     # what the game's own save list says, e.g. "The End of the Road"

    @property
    def number(self) -> int:
        return int(self.sarc[4:])

    @property
    def folder(self) -> str:
        return self.path.rsplit("/", 1)[-1]


# ------------------------------------------------------------------------------------------------ reading
def is_image(data: bytes) -> bool:
    """An encrypted PS5 save image."""
    return PFS_BLOCK <= len(data) and len(data) % PFS_BLOCK == 0 and data[8:12] == PFS_MAGIC


def read_zip(data: bytes) -> dict[str, bytes]:
    """{path inside the zip: bytes}."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
            if sum(i.file_size for i in infos) > MAX_UNZIPPED:
                raise PackageError("This zip is far bigger than a GTA VI save; not opening it.")
            files = {i.filename.replace("\\", "/"): z.read(i) for i in infos}
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as e:
        raise PackageError("This zip can't be read (%s). Download it again." % e) from None
    return unwrap(files)


def unwrap(files: dict[str, bytes]) -> dict[str, bytes]:
    """Garlic SaveMgr's decrypted saves keep the game's own layer on and come without a chives.dat: with the layer off and
    the chives.dat added, they are what GarlicSaves gives. Everything else stays as it is."""
    out = dict(files)
    for name, data in files.items():
        m = SLOT_FOLDER.match(name)
        if m and name == "%s/%s" % (m.group(1), m.group(3)) and data[:4] == asav.MAGIC:
            try:
                out[name] = asav.unpack(data)
            except asav.AsavError:
                continue                                    # slots() says it isn't decrypted properly
            out.setdefault(m.group(1) + "/chives.dat", asav.chives(m.group(3), data))
    return out


def read_folder(src: str) -> dict[str, bytes]:
    base = os.path.dirname(os.path.abspath(src)) if SLOT_FOLDER.match(os.path.basename(src) + "/") else os.path.abspath(src)
    files = {}
    for root, _, names in os.walk(src):
        for n in names:
            p = os.path.join(root, n)
            with open(p, "rb") as f:
                files[os.path.relpath(p, base).replace("\\", "/")] = f.read()
    return unwrap(files)


def _files(src: str) -> dict[str, bytes]:
    if os.path.isdir(src):
        return read_folder(src)
    with open(src, "rb") as f:
        data = f.read()
    if data[:2] != b"PK":
        raise PackageError("%s is neither a zip nor a folder" % src)
    return read_zip(data)


def slots(files: dict[str, bytes]) -> list[Slot]:
    """The decrypted save slots in a zip, by number. Raises PackageError, in words for a player, when there is none."""
    found = {}
    for name in files:
        m = SLOT_FOLDER.match(name)
        if m and name == "%s/%s" % (m.group(1), m.group(3)) and files[name][:4] == MAGIC:
            title = ""
            try:
                p = sfo.read(files[m.group(1) + "/sce_sys/param.sfo"])
                title = str(p.get("SUBTITLE") or p.get("MAINTITLE") or "")
            except (KeyError, ValueError, struct.error):
                pass
            found[m.group(1)] = Slot(m.group(3), m.group(1), title)
    if found:
        return sorted(found.values(), key=lambda s: s.sarc)
    if any(IMAGE.match(n) and is_image(d) for n, d in files.items()):
        raise PackageError(STILL_ENCRYPTED)
    if any(SLOT_FOLDER.match(n) for n in files):
        raise PackageError("The save inside this zip isn't decrypted properly. Decrypt it again.")
    raise PackageError("There's no GTA VI save in this zip. It should hold a folder named like sdimg_SAVEDATASARC0013.")


def one_slot(files: dict[str, bytes], sarc: str | None = None) -> Slot:
    found = [s for s in slots(files) if sarc in (None, s.sarc)]
    if len(found) != 1:
        raise PackageError("expected one save slot, found %d%s" % (len(found), (": " + ", ".join(s.sarc for s in found)) if found else ""))
    return found[0]


def slot_files(files: dict[str, bytes], slot: Slot) -> dict[str, bytes]:
    """Only that slot's files, by their path inside the slot's folder."""
    start = slot.path + "/"
    return {n[len(start):]: d for n, d in files.items() if n.startswith(start)}


def read_save(decrypted: str) -> tuple[str, bytes]:
    """(slot name, the save's bytes) from a decrypted zip or folder with one slot."""
    files = _files(decrypted)
    s = one_slot(files)
    return s.sarc, slot_files(files, s)[s.sarc]


# ------------------------------------------------------------------------------------------------ the container's room
def roomy_chives(chives: bytes) -> tuple[bytes, int, int]:
    """chives.dat with zeros added after its ASAV container, so GarlicSaves can pack an edited save that compresses a
    little bigger into the same file instead of falling back to an uncompressed one (about 3x the size, which PS Plus
    cloud then can't download back: CE-100028-1). The game reads a container only to the end its header names (0x168),
    so the zeros are never read. Save Garage found this and does it on every export (its engine/encsave.py,
    roomy_chives). Layout: "SLAYER1\\0", u32 version, then u32 name length, name, u64 size, the container.
    Returns (new chives.dat, old size, new size); a chives.dat that isn't laid out that way comes back unchanged."""
    if not chives.startswith(b"SLAYER1\0") or len(chives) < 24:
        return chives, 0, 0
    nlen = struct.unpack_from("<I", chives, 12)[0]
    at = 16 + nlen
    if at + 8 > len(chives):
        return chives, 0, 0
    size = struct.unpack_from("<Q", chives, at)[0]
    start = at + 8
    if start + size > len(chives) or chives[start:start + 4] != b"ASAV":
        return chives, 0, 0
    end = struct.unpack_from("<I", chives, start + 0x168)[0]
    if end > size:
        return chives, 0, 0
    want = end + max(ROOM_MIN, end // ROOM_PART)
    want += -want % 16
    if want <= size:
        return chives, size, size
    body = chives[start:start + size] + bytes(want - size)
    return chives[:at] + struct.pack("<Q", want) + body + chives[start + size:], size, want


# ------------------------------------------------------------------------------------------------ another slot
# A save names its slot in six places: the folder (sdimg_SAVEDATASARCnnnn), the save file (SARCnnnn), chives.json
# (save_directory, encrypted_name, the ownership path), param.sfo's SAVEDATA_DIRECTORY ("SAVEDATASARCnnnn", same
# length for every slot), chives.dat's SLAYER1 entry name, and the ASAV container header in chives.dat: the slot's
# name at 0x128 and its number at 0x15C, covered by the header checksum at 0x160 (Jenkins one-at-a-time over signed
# bytes, seeded 0x4BF672ED, over the 0x170-byte header with that field zeroed; Save Garage's xboxsave.py documents it,
# and it matches every real header we have). GarlicSaves re-encodes with that header, so all of them move together.
# Tested on a PS5: slot 2 packed as slot 5 loaded (docs/lab/PS5-LOG.md, test H).
HDR, OFF_NAME, OFF_NUMBER, OFF_CHECKSUM = 0x170, 0x128, 0x15C, 0x160
LAST_SLOT = 14


def header_checksum(header: bytes) -> int:
    h, m = 0x4BF672ED, 0xFFFFFFFF
    b = bytearray(header[:HDR])
    b[OFF_CHECKSUM:OFF_CHECKSUM + 4] = bytes(4)
    for x in b:
        h = (h + (x - 256 if x > 127 else x)) & m
        h = (h + (h << 10)) & m
        h ^= h >> 6
    h = (h + (h << 3)) & m
    h ^= h >> 11
    return (h + (h << 15)) & m


def _sfo_set_text(data: bytes, key: str, value: str) -> bytes:
    _, kt, dt, count = struct.unpack_from("<IIII", data, 4)
    for i in range(count):
        ko, fmt, length, mx, do = struct.unpack_from("<HHIII", data, 20 + i * 16)
        end = data.index(b"\0", kt + ko)
        if data[kt + ko:end].decode() == key:
            v = value.encode() + b"\0"
            if fmt != 0x0204 or len(v) != length or len(v) > mx:
                raise PackageError("param.sfo's %s isn't laid out as expected" % key)
            out = bytearray(data)
            out[dt + do:dt + do + length] = v
            return bytes(out)
    raise PackageError("param.sfo has no %s" % key)


def move_to_slot(files: dict[str, bytes], sarc: str, number: int) -> tuple[dict[str, bytes], str]:
    """One slot's files (paths inside its folder) rewritten for another slot number. Returns (files, new SARC name)."""
    if not 0 <= number <= LAST_SLOT:
        raise PackageError("manual save slots are 0 to %d" % LAST_SLOT)
    new = "SARC%04d" % number
    out = dict(files)
    out[new] = out.pop(sarc)
    # chives.json: only the slot name changes, as text, so its layout is kept
    text = files["chives.json"].decode("utf-8")
    for a in ('"%s"', '"SAVEDATA%s"', '"sdimg_SAVEDATA%s"'):
        text = text.replace(a % sarc, a % new)
    j = json.loads(text)
    if j.get("save_directory") != "SAVEDATA" + new or j.get("encrypted_name") != "sdimg_SAVEDATA" + new:
        raise PackageError("chives.json isn't laid out as expected")
    out["chives.json"] = text.encode("utf-8")
    out["sce_sys/param.sfo"] = _sfo_set_text(files["sce_sys/param.sfo"], "SAVEDATA_DIRECTORY", "SAVEDATA" + new)
    c = bytearray(files["chives.dat"])
    if not c.startswith(b"SLAYER1\0") or struct.unpack_from("<I", c, 12)[0] != 8 or c[16:24] != sarc.encode():
        raise PackageError("chives.dat isn't laid out as expected")
    a = 32
    if c[a:a + 4] != b"ASAV" or header_checksum(c[a:a + HDR]) != struct.unpack_from("<I", c, a + OFF_CHECKSUM)[0]:
        raise PackageError("chives.dat's container header doesn't check out")
    c[16:24] = new.encode()
    c[a + OFF_NAME:a + 0x150] = new.encode() + bytes(0x150 - OFF_NAME - 8)
    struct.pack_into("<I", c, a + OFF_NUMBER, number)
    struct.pack_into("<I", c, a + OFF_CHECKSUM, header_checksum(c[a:a + HDR]))
    out["chives.dat"] = bytes(c)
    return out, new


# ------------------------------------------------------------------------------------------------ writing
def pack_bytes(files: dict[str, bytes], slot: Slot, new: bytes, room: bool = True, number: int | None = None) -> tuple[bytes, dict]:
    """(the zip to encrypt, a summary): that slot's files with its save replaced by `new`, and (room) chives.dat given
    room for it when the save changed; number: as another manual slot."""
    mine = slot_files(files, slot)
    missing = [n for n in NEEDED if n not in mine]
    if missing:
        raise PackageError("the decrypted save is missing %s (the encrypt or the PS5 needs it)" % ", ".join(missing))
    if Jsav.parse(new).build() != new:
        raise PackageError("the edited save doesn't rebuild byte for byte; not packing it")
    room_note = None
    if room and mine[slot.sarc] != new:
        chives, before, after = roomy_chives(mine["chives.dat"])
        if after > before:
            mine["chives.dat"] = chives
            room_note = (before, after)
    mine[slot.sarc] = new
    folder, sarc, moved = slot.folder, slot.sarc, None
    if number is not None and number != slot.number:
        mine, sarc = move_to_slot(mine, slot.sarc, number)
        folder, moved = "sdimg_SAVEDATA" + sarc, (slot.sarc, sarc)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(mine):
            z.writestr(zipfile.ZipInfo("%s/%s" % (folder, name), STAMP), mine[name], zipfile.ZIP_DEFLATED)
    return out.getvalue(), {"slot": sarc, "folder": folder, "files": len(mine), "save_bytes": len(new), "room": room_note,
                            "moved": moved}


def pack(decrypted: str, edited: str, out: str, room: bool = True, slot: int | None = None) -> dict:
    """pack_bytes for the command line: a decrypted zip or folder, an edited save file, the zip to write."""
    files = _files(decrypted)
    with open(edited, "rb") as f:
        data, info = pack_bytes(files, one_slot(files), f.read(), room, slot)
    with open(out, "wb") as f:
        f.write(data)
    return {**info, "out": out}


# ------------------------------------------------------------------------------------------------ an encrypted zip
def _images(encrypted: str) -> dict[str, bytes]:
    with open(encrypted, "rb") as f:
        data = f.read()
    if data[:2] != b"PK":
        raise PackageError("%s isn't a zip" % encrypted)
    out = {}
    for name, body in read_zip(data).items():
        m = IMAGE.match(name)
        if not m:
            continue
        if not is_image(body):
            raise PackageError("%s isn't an encrypted PS5 image (a decrypted zip? encrypt it first)" % name)
        out[m.group(1) if m.group(1).startswith("sdimg_") else "sdimg_" + m.group(1)] = body    # newer zips drop "sdimg_"
    return out


def image_names(encrypted: str) -> list[str]:
    return list(_images(encrypted))


def unpack(encrypted: str, out_dir: str) -> list[str]:
    """Write every encrypted image in the zip to out_dir as a plain file; return their paths."""
    images = _images(encrypted)
    if not images:
        raise PackageError("no encrypted sdimg_SAVEDATA... image in %s (a decrypted zip holds a folder instead: "
                           "encrypt it first)" % encrypted)
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for name, body in images.items():
        path = os.path.join(out_dir, name)
        with open(path, "wb") as f:
            f.write(body)
        written.append(path)
    return written
