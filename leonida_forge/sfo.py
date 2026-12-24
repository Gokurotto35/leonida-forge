"""param.sfo: the small key/value file in every PS4/PS5 save's sce_sys folder."""

from __future__ import annotations

import struct


def read(data: bytes) -> dict[str, object]:
    if data[:4] != b"\0PSF":
        raise ValueError("not a param.sfo")
    _, key_table, data_table, count = struct.unpack_from("<IIII", data, 4)
    out: dict[str, object] = {}
    for i in range(count):
        key_off, fmt, length, _max, data_off = struct.unpack_from("<HHIII", data, 20 + i * 16)
        end = data.index(b"\0", key_table + key_off)
        key = data[key_table + key_off:end].decode("utf-8", "replace")
        raw = data[data_table + data_off:data_table + data_off + length]
        if fmt == 0x0404:
            out[key] = struct.unpack("<I", raw[:4])[0]
        elif fmt == 0x0204:
            out[key] = raw.rstrip(b"\0").decode("utf-8", "replace")
        else:
            out[key] = raw
    return out
