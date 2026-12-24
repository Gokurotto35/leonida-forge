"""Where Leonida Forge keeps its own files on this computer: never inside the project folder, so a save can't end up in a
commit or a zip someone shares."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path


def data_dir() -> Path:
    """%LOCALAPPDATA%\\LeonidaForge on Windows, ~/.local/share/leonida-forge elsewhere; LEONIDA_HOME names another."""
    home, base = os.environ.get("LEONIDA_HOME"), os.environ.get("LOCALAPPDATA")
    root = Path(home) if home else Path(base) / "LeonidaForge" if base else Path.home() / ".local" / "share" / "leonida-forge"
    root.mkdir(parents=True, exist_ok=True)
    return root


def write_private(path: Path, data: bytes) -> None:
    """Write a file other users of this computer can't read, replacing it in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def read_json(path: Path) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None
