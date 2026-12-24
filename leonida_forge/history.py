"""Every write keeps the file it replaces, so any edit can be undone.

Before a save file is overwritten, the old bytes go to .leonida_history/<file name>/<time>_<what>.bak next to it
(at most KEEP per file; the oldest go first). `undo` puts the newest one back and takes it off the list; `history`
lists them. A write to a new file (-o) keeps nothing, as nothing is lost.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from dataclasses import dataclass

from .jsav import Jsav

FOLDER = ".leonida_history"
KEEP = 50


@dataclass
class Snapshot:
    path: str
    when: str
    what: str
    size: int


def _dir(target: str) -> str:
    target = os.path.abspath(target)
    return os.path.join(os.path.dirname(target), FOLDER, os.path.basename(target))


def snapshots(target: str) -> list[Snapshot]:
    d = _dir(target)
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d)):
        m = re.match(r"(\d{8}-\d{6}-\d{3})_(.*)\.bak$", name)
        if m:
            p = os.path.join(d, name)
            out.append(Snapshot(p, m.group(1), m.group(2).replace("_", " "), os.path.getsize(p)))
    return out


def _label(what: str) -> str:
    return re.sub(r"[^A-Za-z0-9 .-]+", "", what)[:60].strip().replace(" ", "_") or "edit"


def keep(target: str, what: str) -> str | None:
    """Copy target into its history before it is overwritten. Returns the snapshot's path (None: nothing to keep)."""
    if not os.path.isfile(target):
        return None
    d = _dir(target)
    os.makedirs(d, exist_ok=True)
    t = time.time()
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(t)) + "-%03d" % int((t % 1) * 1000)
    path = os.path.join(d, "%s_%s.bak" % (stamp, _label(what)))
    with open(target, "rb") as src, open(path, "wb") as dst:
        dst.write(src.read())
    for old in snapshots(target)[:-KEEP]:
        os.remove(old.path)
    return path


def write(target: str, data: bytes, what: str) -> str | None:
    """Write a save, keeping the old file first. Refuses bytes that don't rebuild exactly. Returns the snapshot."""
    if Jsav.parse(data).build() != data:
        raise ValueError("the edited save doesn't rebuild byte for byte; nothing written")
    snap = keep(target, what)
    tmp = target + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, target)                        # never a half-written save
    return snap


def undo(target: str) -> Snapshot:
    """Put the newest snapshot back over target and drop it from the history."""
    snaps = snapshots(target)
    if not snaps:
        raise FileNotFoundError("no history for %s" % target)
    last = snaps[-1]
    with open(last.path, "rb") as f:
        data = f.read()
    tmp = target + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, target)
    os.remove(last.path)
    return last


def forget(target: str) -> None:
    """Drop every kept version of a file."""
    shutil.rmtree(_dir(target), ignore_errors=True)
