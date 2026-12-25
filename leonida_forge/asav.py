"""The game's own container around a save (ASAV), opened without another tool.

Garlic SaveMgr's "decrypted" download takes off the PS5's encryption and leaves this layer on; GarlicSaves takes off both.
A 0x170-byte header (the container's end at 0x168, the header plus the unpacked size at 0x1C), then the save as one LZ4
block, padded to 16 and encrypted with AES-256 in counter mode under a key every copy of the game shares, then 32 bytes that
seal it. Worked out from Garlic SaveMgr's src/CMP/second_layer.c by earthonion (GPL-3.0), whose key and counter these are.

Only reading is needed: SaveMgr builds the container again by itself when it imports a save next to its chives.dat.
"""

from __future__ import annotations

import struct
from functools import lru_cache

MAGIC = b"ASAV"
HEADER, SEAL = 0x170, 32
ENCRYPTED = 0x80
MOST = 512 << 20
KEY = bytes.fromhex("76a15074d1daeea87a1d19efac61e8bab3cce5a19658c5f5cb998d2261919eb2")
COUNTER = int.from_bytes(bytes.fromhex("6370edc3c58aa56eaac4550b68556e06"), "big")


class AsavError(ValueError):
    pass


# ------------------------------------------------------------------------------------------------ AES-256, one way
def _tables() -> tuple[list[int], list[list[int]]]:
    double = lambda x: (x << 1 ^ (0x1B if x & 0x80 else 0)) & 0xFF
    p = q = 1
    s = [0x63] * 256
    while True:
        p ^= double(p)                                      # p times 3, q divided by 3: every byte with its inverse
        q ^= q << 1
        q ^= q << 2
        q ^= q << 4
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        r = q * 0x101
        s[p] = (q ^ r >> 7 ^ r >> 6 ^ r >> 5 ^ r >> 4) & 0xFF ^ 0x63
        if p == 1:
            break
    first = [double(v) << 24 | v << 16 | v << 8 | double(v) ^ v for v in s]
    return s, [[x >> n | (x << 32 - n) & 0xFFFFFFFF for x in first] for n in (0, 8, 16, 24)]


SBOX, (T0, T1, T2, T3) = _tables()


def _round_keys(key: bytes) -> list[int]:
    w, rcon = list(struct.unpack(">8I", key)), 1
    sub = lambda x: SBOX[x >> 24] << 24 | SBOX[x >> 16 & 255] << 16 | SBOX[x >> 8 & 255] << 8 | SBOX[x & 255]
    for i in range(8, 60):
        t = w[-1]
        if i % 8 == 0:
            t = sub((t << 8 | t >> 24) & 0xFFFFFFFF) ^ rcon << 24
            rcon <<= 1
        elif i % 8 == 4:
            t = sub(t)
        w.append(w[-8] ^ t)
    return w


def _keystream(key: bytes, counter: int, blocks: int) -> bytes:
    k, out = _round_keys(key), []
    s, t0, t1, t2, t3 = SBOX, T0, T1, T2, T3
    middle = [k[i:i + 4] for i in range(4, 56, 4)]
    for n in range(counter, counter + blocks):
        a, b, c, d = (n >> 96 & 0xFFFFFFFF) ^ k[0], (n >> 64 & 0xFFFFFFFF) ^ k[1], (n >> 32 & 0xFFFFFFFF) ^ k[2], (n & 0xFFFFFFFF) ^ k[3]
        for k0, k1, k2, k3 in middle:
            a, b, c, d = (t0[a >> 24] ^ t1[b >> 16 & 255] ^ t2[c >> 8 & 255] ^ t3[d & 255] ^ k0,
                          t0[b >> 24] ^ t1[c >> 16 & 255] ^ t2[d >> 8 & 255] ^ t3[a & 255] ^ k1,
                          t0[c >> 24] ^ t1[d >> 16 & 255] ^ t2[a >> 8 & 255] ^ t3[b & 255] ^ k2,
                          t0[d >> 24] ^ t1[a >> 16 & 255] ^ t2[b >> 8 & 255] ^ t3[c & 255] ^ k3)
        out += ((s[a >> 24] << 24 | s[b >> 16 & 255] << 16 | s[c >> 8 & 255] << 8 | s[d & 255]) ^ k[56],
                (s[b >> 24] << 24 | s[c >> 16 & 255] << 16 | s[d >> 8 & 255] << 8 | s[a & 255]) ^ k[57],
                (s[c >> 24] << 24 | s[d >> 16 & 255] << 16 | s[a >> 8 & 255] << 8 | s[b & 255]) ^ k[58],
                (s[d >> 24] << 24 | s[a >> 16 & 255] << 16 | s[b >> 8 & 255] << 8 | s[c & 255]) ^ k[59])
    return struct.pack(">%dI" % len(out), *out)


def crypt(data: bytes, key: bytes = KEY, counter: int = COUNTER) -> bytes:
    """Encrypts and decrypts: counter mode is the same both ways."""
    stream = _keystream(key, counter, (len(data) + 15) // 16)[:len(data)]
    return (int.from_bytes(data, "big") ^ int.from_bytes(stream, "big")).to_bytes(len(data), "big")


# ------------------------------------------------------------------------------------------------ LZ4 block
def lz4(data: bytes, size: int) -> bytes:
    """One LZ4 block that unpacks to exactly `size` bytes."""
    out, at, end = bytearray(), 0, len(data)
    try:
        while at < end:
            token = data[at]
            at += 1
            n = token >> 4
            if n == 15:
                while True:
                    n += data[at]
                    at += 1
                    if data[at - 1] != 255:
                        break
            if n > end - at:
                raise AsavError("cut short")
            out += data[at:at + n]
            at += n
            if at == end:
                break
            back = data[at] | data[at + 1] << 8
            at += 2
            n = token & 15
            if n == 15:
                while True:
                    n += data[at]
                    at += 1
                    if data[at - 1] != 255:
                        break
            n += 4
            start = len(out) - back
            if back == 0 or start < 0 or len(out) + n > size:
                raise AsavError("damaged")
            if back >= n:
                out += out[start:start + n]
            else:                                           # it copies what it is writing: the piece repeats
                out += (bytes(out[start:]) * (n // back + 1))[:n]
    except IndexError:
        raise AsavError("cut short") from None
    if len(out) != size:
        raise AsavError("unpacks to %d bytes instead of %d" % (len(out), size))
    return bytes(out)


# ------------------------------------------------------------------------------------------------ the container
@lru_cache(maxsize=4)
def unpack(data: bytes) -> bytes:
    """The save inside an ASAV container."""
    if len(data) < HEADER + SEAL or data[:4] != MAGIC:
        raise AsavError("not an ASAV container")
    flags, header, _, whole = struct.unpack_from("<4I", data, 0x10)
    end = struct.unpack_from("<I", data, 0x168)[0]
    if header != HEADER or not flags & ENCRYPTED or not HEADER <= whole <= MOST or not HEADER + SEAL < end <= len(data) \
            or (end - HEADER - SEAL) % 16:
        raise AsavError("its header isn't laid out as expected")
    body = crypt(data[HEADER:end - SEAL])
    pad = body[-1]
    if not 1 <= pad <= 16 or body[-pad:] != bytes([pad]) * pad:
        raise AsavError("damaged")
    return lz4(body[:-pad], whole - HEADER)


def chives(name: str, data: bytes) -> bytes:
    """The chives.dat that goes with a container: what GarlicSaves writes, and what SaveMgr packs an edited save back into."""
    n = name.encode()
    return b"SLAYER1\0" + struct.pack("<II", 1, len(n)) + n + struct.pack("<Q", len(data)) + data
