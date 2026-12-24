"""Read the saves Save Garage has downloaded and decrypted (the "hybrid" setup).

Save Garage does the PS5 transfer and GarlicSaves crypto; it keeps each download in
%LOCALAPPDATA%\\SaveGarage\\consoles\\<PS5 id>\\sessions\\<YYYYMMDD-HHMMSS>\\dec\\<sdimg_SAVEDATA...>\\
with the game's file (JSAV) inside. Leonida Forge only reads these folders; it never changes them.

A save can then be named as  sg:latest/SARC0001,  sg:20261208-060442/SARC0000  or  sg:latest/sdmemory.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from . import sfo

SESSION_RE = re.compile(r"[0-9]{8}-[0-9]{6}")


def data_dir() -> Path | None:
    env = os.environ.get("LEONIDA_SAVEGARAGE_DATA")
    if env:
        return Path(env)
    base = os.environ.get("LOCALAPPDATA")
    cands = [Path(base) / "SaveGarage"] if base else []
    cands += [Path.home() / "Library" / "Application Support" / "SaveGarage", Path.home() / ".local" / "share" / "SaveGarage"]
    return next((c for c in cands if c.is_dir()), None)


@dataclass
class Slot:
    session: str
    console: str
    folder: Path          # .../dec/sdimg_SAVEDATASARC0000
    jsav: Path | None     # the decrypted game file, when there is one
    title: str            # e.g. "The End of the Road", from param.sfo
    title_id: str

    @property
    def short(self) -> str:
        n = self.folder.name.replace("sdimg_", "")
        return n.replace("SAVEDATA", "") if n.startswith("SAVEDATA") else n.replace("sce_", "")


def _jsav_in(folder: Path) -> Path | None:
    try:
        for f in sorted(folder.iterdir()):
            if f.is_file() and not f.is_symlink():
                with f.open("rb") as fh:
                    if fh.read(4) == b"JSAV":
                        return f
    except OSError:
        pass
    return None


def _slot(session: Path, console: str, folder: Path) -> Slot:
    title, tid = "", ""
    try:
        p = sfo.read((folder / "sce_sys" / "param.sfo").read_bytes())
        title, tid = str(p.get("SUBTITLE", "") or p.get("MAINTITLE", "")), str(p.get("TITLE_ID", ""))
    except (OSError, ValueError, struct_error):
        pass
    return Slot(session.name, console, folder, _jsav_in(folder), title, tid)


try:
    from struct import error as struct_error
except ImportError:          # pragma: no cover
    struct_error = ValueError


def sessions(root: Path | None = None) -> list[tuple[str, str, Path]]:
    """(console id, session name, path) for every download that has decrypted saves, oldest first."""
    root = root or data_dir()
    out = []
    if root and (root / "consoles").is_dir():
        for path in (root / "consoles").glob("*/sessions/*"):
            if SESSION_RE.fullmatch(path.name) and (path / "dec").is_dir():
                out.append((path.parent.parent.name, path.name, path))
    return sorted(out, key=lambda t: t[1])


def slots(session_path: Path, console: str = "") -> list[Slot]:
    return [_slot(session_path, console, f) for f in sorted((session_path / "dec").glob("sdimg_*")) if f.is_dir()]


def resolve(ref: str, root: Path | None = None) -> Path:
    """sg:<session|latest|latest-1>/<slot> -> path of the decrypted JSAV file."""
    if not ref.startswith("sg:"):
        raise ValueError("not a Save Garage reference")
    spec = ref[3:]
    if "/" not in spec:
        raise ValueError("use sg:<session or latest>/<slot>, e.g. sg:latest/SARC0000")
    which, slot = spec.split("/", 1)
    found = sessions(root)
    if not found:
        raise FileNotFoundError("no decrypted Save Garage downloads found (download a save in Save Garage first)")
    if which.startswith("latest"):
        back = int(which[7:] or 0) if which[6:7] == "-" else 0
        if back >= len(found):
            raise FileNotFoundError("there are only %d downloads" % len(found))
        console, name, path = found[-1 - back]
    else:
        match = [t for t in found if t[1] == which]
        if not match:
            raise FileNotFoundError("no download %r (see: sg list)" % which)
        console, name, path = match[-1]
    want = slot.upper().replace("SDIMG_", "").replace("SAVEDATA", "")
    for s in slots(path, console):
        if s.short.upper() == want or s.folder.name.upper() == slot.upper():
            if not s.jsav:
                raise FileNotFoundError("%s in %s has no decrypted file (did the decrypt finish?)" % (slot, name))
            return s.jsav
    raise FileNotFoundError("no slot %r in download %s" % (slot, name))
