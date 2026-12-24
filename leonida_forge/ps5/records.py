"""The encrypted record layer of PS5 Data Transfer (AES-GCM records after a 64-byte handshake)."""

from __future__ import annotations

import struct

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RECORD_VERSION = 8
MAX_RECORD = 0x400000


def recv_exact(reader, size: int) -> bytes:
    data = bytearray()
    while len(data) < size:
        chunk = reader.recv(size - len(data))
        if not chunk:
            raise EOFError("connection closed after %d/%d bytes" % (len(data), size))
        data.extend(chunk)
    return bytes(data)


def _unpad(padded: bytes) -> bytes:
    if not padded:
        raise ValueError("empty record")
    count = padded[-1]
    if count < 1 or count > 16 or len(padded) < count:
        raise ValueError("invalid record padding")
    return padded[:-count]


def recv_record(reader, key: bytes, nonce_prefix: bytes, sequence: int) -> bytes:
    header = recv_exact(reader, 24)
    version, wire_sequence, size = struct.unpack("<QQQ", header)
    if version != RECORD_VERSION or wire_sequence != sequence or size > MAX_RECORD:
        raise ValueError("unexpected record header")
    encrypted = recv_exact(reader, size + 16)
    nonce = nonce_prefix + struct.pack("<Q", sequence)
    return _unpad(AESGCM(key).decrypt(nonce, encrypted, header))
