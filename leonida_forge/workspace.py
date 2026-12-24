"""The saves you have open. Each one gets a folder of its own under appdata.data_dir()/saves:

    original.zip     the decrypted zip as you opened it (or original.sav, a bare save file): never changed
    SARC0013         the edited copy every edit goes into
    save.json        what it is, and the list of edits made
    .leonida_history the version before each edit, for undo (history.py)

So no edit can touch the file you opened, and closing the app loses nothing.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import shutil
import threading
from pathlib import Path
from typing import Callable

from . import health, history, package
from .appdata import data_dir, read_json, write_private
from .jsav import MAGIC, Jsav, JsavError

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,60}")
MAX_FILE = 128 << 20
LOCK = threading.RLock()                    # the page can ask for two things at once; a save is changed by one at a time


class SaveError(Exception):
    """Something the person can act on, in words for them."""


class ChooseSlot(SaveError):
    """The zip holds more than one save slot; .slots says which."""

    def __init__(self, slots: list[package.Slot]):
        super().__init__("This zip holds %d saves. Pick the one to edit." % len(slots))
        self.slots = slots


def root() -> Path:
    return data_dir() / "saves"


def _now() -> str:
    return datetime.datetime.now().isoformat(timespec="seconds")


class OpenSave:
    def __init__(self, folder: Path):
        self.folder = folder
        self.id = folder.name
        self.meta: dict = read_json(folder / "save.json") or {}
        if not self.meta.get("sarc"):
            raise SaveError("That save isn't here any more. Open its file again.")

    # ---------------------------------------------------------------- what it is
    @property
    def path(self) -> Path:
        return self.folder / self.meta["sarc"]

    @property
    def changes(self) -> list[dict]:
        return self.meta["changes"]

    @property
    def number(self) -> int | None:
        return int(self.meta["sarc"][4:]) if self.meta["sarc"][4:].isdigit() else None

    def can_undo(self) -> bool:
        return bool(self.changes) and bool(history.snapshots(str(self.path)))

    def summary(self) -> dict:
        m = self.meta
        return {"id": self.id, "kind": m["kind"], "slot": self.number, "title": m.get("title", ""), "file": m.get("file", ""),
                "opened": m["opened"], "used": m.get("used", m["opened"]), "changes": len(self.changes),
                "exported": m.get("exported")}

    def jsav(self) -> Jsav:
        """The edited copy, freshly parsed."""
        return Jsav.parse(self.path.read_bytes())

    def original(self) -> Jsav:
        return Jsav.parse(self._original_bytes())

    def _original_bytes(self) -> bytes:
        if self.meta["kind"] == "zip":
            files = package.read_zip((self.folder / "original.zip").read_bytes())
            return package.slot_files(files, package.one_slot(files, self.meta["sarc"]))[self.meta["sarc"]]
        return (self.folder / "original.sav").read_bytes()

    def _keep_meta(self) -> None:
        self.meta["used"] = _now()
        write_private(self.folder / "save.json", json.dumps(self.meta, indent=1, ensure_ascii=False).encode("utf-8"))

    # ---------------------------------------------------------------- changing it
    def apply(self, edit: Callable[[Jsav], tuple[str, list[str]]]) -> dict | None:
        """Run one edit on the copy and keep it. edit changes the save it is given and returns (what it did, details).
        Returns the change as it is listed, or None when nothing changed. An edit that would leave the save in a state
        the game never writes is refused, and the copy stays as it was."""
        with LOCK:
            raw = self.path.read_bytes()
            edited = Jsav.parse(raw)
            what, lines = edit(edited)
            data = edited.build()
            if data == raw:
                return None
            broken = health.new_errors(Jsav.parse(raw), Jsav.parse(data))
            if broken:
                raise SaveError("Not done: it would leave the save in a state the game never writes (%s)."
                                % "; ".join(f.text for f in broken[:3]))
            history.write(str(self.path), data, what)
            change = {"at": _now(), "what": what, "lines": lines}
            self.changes.append(change)
            self._keep_meta()
            return change

    def undo(self) -> dict:
        """Take the last edit back; returns it."""
        with LOCK:
            if not self.can_undo():
                raise SaveError("There's nothing to undo.")
            history.undo(str(self.path))
            last = self.changes.pop()
            self._keep_meta()
            return last

    def start_over(self) -> None:
        """Back to the file as it was opened, edits and undo history gone."""
        with LOCK:
            history.forget(str(self.path))
            write_private(self.path, self._original_bytes())
            self.meta["changes"], self.meta["exported"] = [], None
            self._keep_meta()

    # ---------------------------------------------------------------- taking it out
    def export(self, number: int | None = None) -> tuple[str, bytes]:
        """(file name, contents) to encrypt and send to the PS5; number puts it in another save slot."""
        with LOCK:
            kind = self.meta["kind"]
            if kind == "demo":
                raise SaveError("This is the example save, so there's nothing to send to a PS5. Open your own save to export it.")
            new = self.path.read_bytes()
            if kind == "file":
                name, data = self.meta["sarc"], new
            else:
                files = package.read_zip((self.folder / "original.zip").read_bytes())
                data, info = package.pack_bytes(files, package.one_slot(files, self.meta["sarc"]), new, number=number)
                name = "%s_edited.zip" % info["slot"]
            self.meta["exported"] = len(self.changes)
            self._keep_meta()
            return name, data


# ------------------------------------------------------------------------------------------------ the list
def recent() -> list[OpenSave]:
    """Every save here, the one used last first."""
    out = []
    if root().is_dir():
        for folder in root().iterdir():
            if folder.is_dir() and ID.fullmatch(folder.name):
                try:
                    out.append(OpenSave(folder))
                except SaveError:
                    pass
    return sorted(out, key=lambda s: s.meta.get("used", ""), reverse=True)


def get(save_id: str) -> OpenSave:
    if not ID.fullmatch(save_id or ""):
        raise SaveError("no such save")
    return OpenSave(root() / save_id)


def forget(save_id: str) -> None:
    """Delete the folder: the edited copy, the kept original and the history. The file it was opened from stays."""
    with LOCK:
        shutil.rmtree(get(save_id).folder)


def _new(kind: str, sarc: str, title: str, file: str, original: bytes, save: bytes) -> OpenSave:
    try:
        Jsav.parse(save)
    except JsavError:
        raise SaveError("The save inside this file is damaged or cut short. Decrypt it again.") from None
    with LOCK:
        base = "%s-%s" % (re.sub(r"[^a-z0-9]+", "-", sarc.lower()).strip("-") or "save", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
        folder, n = root() / base, 2
        while folder.exists():
            folder, n = root() / ("%s-%d" % (base, n)), n + 1
        folder.mkdir(parents=True)
        write_private(folder / ("original.zip" if kind == "zip" else "original.sav"), original)
        write_private(folder / sarc, save)
        meta = {"kind": kind, "sarc": sarc, "title": title, "file": file[:120], "opened": _now(), "used": _now(), "changes": [],
                "exported": None}
        write_private(folder / "save.json", json.dumps(meta, indent=1, ensure_ascii=False).encode("utf-8"))
        return OpenSave(folder)


def open_file(name: str, data: bytes, sarc: str | None = None) -> OpenSave:
    """Open what someone dropped on the page: a decrypted zip, or a bare decrypted save. sarc: which slot of a zip that
    holds several (ChooseSlot says which there are)."""
    if len(data) > MAX_FILE:
        raise SaveError("That file is too big to be a GTA VI save.")
    if data[:4] == MAGIC:
        m = re.search(r"SARC\d{4}", name)
        return _new("file", m.group(0) if m else "SARC", "", name, data, data)
    if package.is_image(data):
        raise SaveError(package.STILL_ENCRYPTED)
    if data[:2] != b"PK":
        raise SaveError("This isn't a decrypted GTA VI save. Open the zip you get after decrypting it.")
    try:
        files = package.read_zip(data)
        found = [s for s in package.slots(files) if sarc in (None, s.sarc)]
    except package.PackageError as e:
        raise SaveError(str(e)) from None
    if not found:
        raise SaveError("There's no %s in this zip." % sarc)
    if len(found) > 1:
        raise ChooseSlot(found)
    slot = found[0]
    return _new("zip", slot.sarc, slot.title, name, data, package.slot_files(files, slot)[slot.sarc])


def open_demo() -> OpenSave:
    from . import demo
    data = demo.build().build()
    return _new("demo", "SARC0000", "Example save", "", data, data)
