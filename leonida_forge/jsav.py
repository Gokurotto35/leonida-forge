"""The JSAV container: a decrypted GTA VI save.

Layout, as found in a PS5 manual save (JSAV version 3):

    0x00  "JSAV"                    magic
    0x04  u32 version               3
    0x08  u32 code_count            CodeSaveBlocks
    0x0C  u32 script_count          ScriptSaveBlocks
    0x10  entry[code_count + script_count], 20 bytes each:
              u32 hash, u32 unknown_a (1), u32 unknown_b (0), u32 offset, u32 length
    ....  8 bytes, all zero so far
    ....  text: {"CodeSaveBlocks":[\\r\\n<block>,\\r\\n<block>...],\\r\\n"ScriptSaveBlocks":[\\r\\n...]\\r\\n}
    ....  zero padding to the end of the file

offset is from the start of the file and points at one block's JSON; length is its size in bytes.
No checksum has been found: a rebuilt file only has to get the offsets and lengths right.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from . import rawjson
from .joaat import key_of

MAGIC = b"JSAV"
HEADER = struct.Struct("<4sIII")
ENTRY = struct.Struct("<IIIII")
RESERVED_SIZE = 8

CODE_WRAPPER = 0x7A47CB05      # every code block is {"$0x7a47cb05": {"$0x<its hash>": payload}}
SCRIPT_WRAPPER = 0x24D043F2    # every script block starts {"$0x24d043f2": ...}


class JsavError(Exception):
    pass


@dataclass
class Block:
    kind: str                  # "code" or "script"
    hash: int
    unknown_a: int
    unknown_b: int
    raw: bytes
    _tree: object = field(default=None, repr=False)
    dirty: bool = False

    @property
    def tree(self):
        """The block's JSON, parsed so it writes back byte for byte. Call touch() after changing it."""
        if self._tree is None:
            self._tree = rawjson.loads(self.raw)
        return self._tree

    def touch(self) -> None:
        self.dirty = True

    @property
    def payload(self):
        """A code block's data without its two wrapper keys."""
        if self.kind != "code":
            raise JsavError("only code blocks have a single payload")
        return self.tree.first(key_of(CODE_WRAPPER)).first(key_of(self.hash))

    def encoded(self) -> bytes:
        return rawjson.dumps(self.tree) if self.dirty else self.raw


@dataclass
class Jsav:
    version: int
    reserved: bytes
    blocks: list[Block]
    gaps: list[bytes]          # text before each block, then the text after the last one
    original_size: int

    @property
    def code(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == "code"]

    @property
    def script(self) -> list[Block]:
        return [b for b in self.blocks if b.kind == "script"]

    def block(self, h: int, kind: str = "code") -> Block:
        for b in self.blocks:
            if b.hash == h and b.kind == kind:
                return b
        raise KeyError("no %s block %s" % (kind, key_of(h)))

    # ------------------------------------------------------------------ reading
    @classmethod
    def parse(cls, data: bytes) -> "Jsav":
        if len(data) < HEADER.size or data[:4] != MAGIC:
            raise JsavError("not a decrypted JSAV save (no JSAV magic)")
        _, version, n_code, n_script = HEADER.unpack_from(data, 0)
        n = n_code + n_script
        table_end = HEADER.size + n * ENTRY.size
        body_start = table_end + RESERVED_SIZE
        if body_start > len(data):
            raise JsavError("block table runs past the end of the file")
        entries = [ENTRY.unpack_from(data, HEADER.size + i * ENTRY.size) for i in range(n)]

        blocks, gaps, pos = [], [], body_start
        for i, (h, a, b, off, length) in enumerate(entries):
            if off < pos or off + length > len(data):
                raise JsavError("block %d (%s) is out of order or out of range" % (i, key_of(h)))
            gaps.append(data[pos:off])
            blocks.append(Block("code" if i < n_code else "script", h, a, b, data[off:off + length]))
            pos = off + length
        gaps.append(data[pos:].rstrip(b"\0"))
        return cls(version, data[table_end:body_start], blocks, gaps, len(data))

    # ------------------------------------------------------------------ writing
    def build(self) -> bytes:
        n_code = len(self.code)
        if self.blocks[:n_code] != self.code:
            raise JsavError("code blocks must come before script blocks")
        n = len(self.blocks)
        pos = HEADER.size + n * ENTRY.size + len(self.reserved)
        table, body = [], []
        for gap, blk in zip(self.gaps, self.blocks):
            data = blk.encoded()
            pos += len(gap)
            table.append(ENTRY.pack(blk.hash, blk.unknown_a, blk.unknown_b, pos, len(data)))
            body += [gap, data]
            pos += len(data)
        body.append(self.gaps[-1])
        out = b"".join([HEADER.pack(MAGIC, self.version, n_code, n - n_code), *table, self.reserved, *body])
        # Pad with zeros like the game does: back to the original size when the save still fits,
        # otherwise to the next 16 bytes.
        size = self.original_size if len(out) <= self.original_size else (len(out) + 15) // 16 * 16
        return out + b"\0" * (size - len(out))


def load(path: str) -> Jsav:
    with open(path, "rb") as f:
        return Jsav.parse(f.read())
