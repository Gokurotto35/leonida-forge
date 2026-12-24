"""The PS5 commands' own files: the GarlicSaves sign-in, console pairings and the last addresses that answered."""

from __future__ import annotations

import json
from pathlib import Path

from ..appdata import data_dir, read_json, write_private


def auth_path() -> Path:
    return data_dir() / "garlicsaves.json"


def pairing_path(host_id: str, system_version: str) -> Path:
    # A pairing belongs to one console on one firmware; a system update needs a new one.
    return data_dir() / "pairings" / ("%s-%s.bin" % (host_id.lower(), system_version.upper()))


def last_consoles() -> list[str]:
    data = read_json(data_dir() / "consoles.json") or {}
    return [ip for ip in data.get("last_ips", []) if isinstance(ip, str)]


def remember_consoles(ips: list[str]) -> None:
    keep = list(dict.fromkeys(ips + last_consoles()))[:4]
    write_private(data_dir() / "consoles.json", json.dumps({"last_ips": keep}).encode())
