"""What the tests work on: the example save (leonida_forge/demo.py), and a decrypted zip built around it the way
GarlicSaves lays one out. No real save is needed, and none is in this repository."""

from __future__ import annotations

import io
import json
import struct
import zipfile
from functools import lru_cache

from leonida_forge import asav, demo, health, package
from leonida_forge.jsav import Jsav


@lru_cache(maxsize=None)
def raw() -> bytes:
    return demo.build().build()


def save() -> Jsav:
    """A fresh copy of the example save, safe to edit."""
    return Jsav.parse(raw())


def again(s: Jsav) -> Jsav:
    """The save written out and read back."""
    return Jsav.parse(s.build())


def errors(s: Jsav) -> list[str]:
    return [f.text for f in health.check(s) if f.severity == "error"]


def sfo(**texts: str) -> bytes:
    """A param.sfo holding text keys, with room after each value like the PS5's."""
    keys, vals, index = b"", b"", b""
    for name in sorted(texts):
        v = texts[name].encode() + b"\0"
        room = len(v) + 16
        index += struct.pack("<HHIII", len(keys), 0x0204, len(v), room, len(vals))
        keys += name.encode() + b"\0"
        vals += v.ljust(room, b"\0")
    keys += bytes(-len(keys) % 4)
    at = 20 + len(index)
    return b"\0PSF" + struct.pack("<IIII", 0x101, at, at + len(keys), len(texts)) + index + keys + vals


def chives(sarc: str, size: int = 0x4000) -> bytes:
    asav = bytearray(size)
    asav[:4] = b"ASAV"
    asav[package.OFF_NAME:package.OFF_NAME + 8] = sarc.encode()
    struct.pack_into("<I", asav, package.OFF_NUMBER, int(sarc[4:]))
    struct.pack_into("<I", asav, 0x168, size)
    struct.pack_into("<I", asav, package.OFF_CHECKSUM, package.header_checksum(bytes(asav)))
    return b"SLAYER1\0" + struct.pack("<II", 1, 8) + sarc.encode() + struct.pack("<Q", size) + bytes(asav)


def slot_files(number: int, title: str = "Made up", contents: bytes | None = None) -> dict[str, bytes]:
    sarc = "SARC%04d" % number
    return {
        sarc: raw() if contents is None else contents,
        "chives.dat": chives(sarc),
        "chives.json": json.dumps({"save_directory": "SAVEDATA" + sarc, "encrypted_name": "sdimg_SAVEDATA" + sarc,
                                   "ownership": [{"path": sarc, "uid": 0}]}, indent=2).encode(),
        "sce_sys/param.sfo": sfo(MAINTITLE="GTA VI", SUBTITLE=title, SAVEDATA_DIRECTORY="SAVEDATA" + sarc, TITLE_ID="PPSA01547"),
        "sce_sys/keystone": b"keystone" + bytes(88),
        "sce_sys/icon0.png": b"\x89PNG not really",
    }


def zip_of(files: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return out.getvalue()


def decrypted_zip(*numbers: int, prefix: str = "sdimg_", inside: str = "") -> bytes:
    files = {}
    for n in numbers or (13,):
        for name, data in slot_files(n, "Slot %d" % n).items():
            files["%s%sSAVEDATASARC%04d/%s" % (inside, prefix, n, name)] = data
    return zip_of(files)


def container(sarc: str) -> bytes:
    """The example save inside the game's own layer, the way Garlic SaveMgr hands it out."""
    data = raw()
    n = len(data) - 15
    packed = b"\xf0" + b"\xff" * (n // 255) + bytes([n % 255]) + data                # LZ4: all of it as it is
    pad = 16 - len(packed) % 16
    head = bytearray(asav.HEADER)
    head[:4] = asav.MAGIC
    head[package.OFF_NAME:package.OFF_NAME + 8] = sarc.encode()
    struct.pack_into("<4I", head, 0x10, 0x180, asav.HEADER, 0, asav.HEADER + len(data))
    struct.pack_into("<I", head, package.OFF_NUMBER, int(sarc[4:]))
    struct.pack_into("<I", head, 0x168, asav.HEADER + len(packed) + pad + asav.SEAL)
    struct.pack_into("<I", head, package.OFF_CHECKSUM, package.header_checksum(bytes(head)))
    return bytes(head) + asav.crypt(packed + bytes([pad]) * pad) + bytes(asav.SEAL)


def savemgr_zip(*numbers: int) -> bytes:
    """Garlic SaveMgr's decrypted download: the layer still on, no chives.dat, and the game's other files beside the slots."""
    files = {"PPSA00000/sdimg_SAVEDATAPlayer/Player": b"not a slot"}
    for n in numbers:
        sarc = "SARC%04d" % n
        mine = slot_files(n, "Slot %d" % n, container(sarc))
        del mine["chives.dat"]
        files.update({"PPSA00000/sdimg_SAVEDATA%s/%s" % (sarc, name): d for name, d in mine.items()})
    return zip_of(files)


def image() -> bytes:
    """Something laid out like an encrypted save image."""
    b = bytearray(package.PFS_BLOCK * 2)
    b[8:12] = package.PFS_MAGIC
    return bytes(b)
