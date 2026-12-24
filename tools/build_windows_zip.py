"""Build the Windows download: Leonida Forge with the official Python inside, so nothing has to be installed.

    python tools/build_windows_zip.py [--out dist] [--python python-3.14.11-embed-amd64.zip]

Python comes from python.org (its "embeddable package") and is checked against the SHA-256 below before it is used;
--python uses a copy you already have, checked the same way.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from leonida_forge import __version__                                 # noqa: E402

PYTHON = "3.14.11"
PYTHON_URL = "https://www.python.org/ftp/python/%s/python-%s-embed-amd64.zip" % (PYTHON, PYTHON)
PYTHON_SHA256 = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"     # python.org's release page and SBOM
STAMP = (2026, 1, 1, 0, 0, 0)                                         # the same files give the same zip
TOP = ("Start Leonida Forge.bat", "README.md", "LICENSE", "NOTICE")
FOLDERS = ("leonida_forge", "third_party")


def python_zip(path: str | None) -> bytes:
    if path:
        data = Path(path).read_bytes()
    else:
        print("getting", PYTHON_URL)
        with urllib.request.urlopen(PYTHON_URL, timeout=120) as r:
            data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != PYTHON_SHA256:
        raise SystemExit("that isn't Python %s as python.org published it (SHA-256 %s)" % (PYTHON, got))
    return data


def app_files() -> dict[str, bytes]:
    paths = [ROOT / n for n in TOP]
    for folder in FOLDERS:
        paths += [p for p in sorted((ROOT / folder).rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    out = {p.relative_to(ROOT).as_posix(): p.read_bytes() for p in paths}
    out[TOP[0]] = out[TOP[0]].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")       # cmd.exe wants CRLF
    return out


def build(python: bytes, out: Path) -> Path:
    files = app_files()
    with zipfile.ZipFile(io.BytesIO(python)) as z:
        for name in z.namelist():
            data = z.read(name)
            if name.endswith("._pth"):                                # where this Python looks for code: its own library,
                data = data.rstrip() + b"\r\n..\r\n"                  # and the folder above it, where leonida_forge is
            files["python/" + name] = data
    folder = "Leonida Forge " + __version__
    out.mkdir(parents=True, exist_ok=True)
    path = out / ("Leonida-Forge-%s-Windows.zip" % __version__)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(files):
            z.writestr(zipfile.ZipInfo("%s/%s" % (folder, name), STAMP), files[name], zipfile.ZIP_DEFLATED)
    return path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", default=str(ROOT / "dist"))
    p.add_argument("--python", help="a copy of %s" % PYTHON_URL.rsplit("/", 1)[1])
    a = p.parse_args()
    path = build(python_zip(a.python), Path(a.out))
    data = path.read_bytes()
    print("%s  %.1f MB\nSHA-256 %s" % (path, len(data) / 1e6, hashlib.sha256(data).hexdigest()))


if __name__ == "__main__":
    main()
