"""GarlicSaves (garlicsaves.com): sign this install in, and ask a volunteer worker for PPR keys.

Sign-in is the device flow GarlicTransfer uses: Leonida Forge shows a short code, you approve it on
garlicsaves.com in your own browser, and GarlicSaves hands back a worker key for this install only.
The key is saved in %LOCALAPPDATA%\\LeonidaForge\\garlicsaves.json and never printed. You never give
Leonida Forge your password.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
import uuid

from .. import __version__
from . import storage

SERVER = "https://garlicsaves.com"
USER_AGENT = "LeonidaForge/%s" % __version__


class GarlicError(Exception):
    pass


class GarlicBusy(GarlicError):
    """No answer in time: the site is slow or unreachable. Safe to try again."""


def _request(method: str, path: str, *, json_body=None, form=None, headers=None, timeout=90):
    """Returns (status, parsed JSON). GarlicSaves can take 15-30 s to answer when busy, hence the long timeout."""
    data, hdrs = None, {"Accept": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
    if json_body is not None:
        data = json.dumps(json_body).encode()
        hdrs["Content-Type"] = "application/json"
    elif form is not None:
        boundary = uuid.uuid4().hex
        parts = []
        for k, v in form.items():
            parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (boundary, k, v)).encode())
        data = b"".join(parts) + ("--%s--\r\n" % boundary).encode()
        hdrs["Content-Type"] = "multipart/form-data; boundary=%s" % boundary
    req = urllib.request.Request(SERVER + path, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            status, text = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read()
    except (TimeoutError, urllib.error.URLError, OSError) as e:
        raise GarlicBusy("GarlicSaves didn't answer (%s)" % getattr(e, "reason", e)) from None
    try:
        return status, json.loads(text or b"{}")
    except ValueError:
        raise GarlicError("GarlicSaves sent an unreadable answer (HTTP %d)" % status) from None


# ---------------------------------------------------------------- sign-in
def login(on_code, name: str = "Leonida Forge", timeout: float = 600, on_wait=None) -> str:
    """Run the device sign-in. on_code(user_code, url) tells the user what to approve.
    Saves the worker key and returns the GarlicSaves user name."""
    for attempt in range(3):                      # starting a sign-in is safe to retry
        try:
            status, created = _request("POST", "/api/v1/device/code", json_body={"name": name[:64]})
            break
        except GarlicBusy:
            if attempt == 2:
                raise
            if on_wait:
                on_wait()
    if status >= 400 or not all(created.get(k) for k in ("device_code", "user_code", "verification_uri")):
        raise GarlicError(created.get("error") or "GarlicSaves did not start the sign-in (HTTP %d)" % status)
    if not created["verification_uri"].startswith(("https://", "http://")):
        raise GarlicError("GarlicSaves sent an unexpected sign-in link")
    on_code(created["user_code"], created["verification_uri"])
    interval = max(3.0, float(created.get("interval") or 3))
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        time.sleep(interval)
        if on_wait:
            on_wait()
        try:
            status, result = _request("POST", "/api/v1/device/token", json_body={"device_code": created["device_code"]})
        except GarlicBusy:
            continue                              # slow answer: just ask again
        if status in (202, 429) or result.get("status") == "authorization_pending":
            continue
        if status >= 400:
            raise GarlicError(result.get("error") or "sign-in failed (HTTP %d)" % status)
        if result.get("status") != "authorized" or not result.get("worker_key"):
            raise GarlicError("GarlicSaves sent incomplete sign-in details")
        storage.write_private(storage.auth_path(), json.dumps({
            "worker_key": result["worker_key"],
            "installation_id": result.get("installation_id", ""),
            "user": result.get("username", ""),
        }).encode())
        return result.get("username", "")
    raise GarlicError("the sign-in code expired; run login again")


def signed_in_user() -> str | None:
    auth = storage.read_json(storage.auth_path())
    return (auth.get("user") or "(signed in)") if auth and auth.get("worker_key") else None


def _worker_key() -> str:
    auth = storage.read_json(storage.auth_path())
    if not auth or not auth.get("worker_key"):
        raise GarlicError("not signed in to GarlicSaves: run  python -m leonida_forge ps5 login")
    return auth["worker_key"]


# ---------------------------------------------------------------- PPR key derivation
def derive_ppr(client_value: bytes, server_value: bytes, log=print, timeout: float = 600) -> bytes:
    """Ask a volunteer worker for the session keys of one Data Transfer handshake.
    Returns 40 bytes: key1 (16), key2 (16), nonce1 (4), nonce2 (4)."""
    key = _worker_key()
    status, job = _request("POST", "/api/v1/jobs", headers={"X-Worker-Key": key},
                           form={"operation": "ppr_derive", "client_value": client_value.hex(),
                                 "server_value": server_value.hex()})
    if status >= 400 or not job.get("job_id"):
        raise GarlicError(job.get("error") or "GarlicSaves refused the key request (HTTP %d)" % status)
    jid, hdrs = job["job_id"], {"X-Worker-Key": key, "X-Job-Token": job.get("job_token", "")}
    log("GarlicSaves job %s: waiting for a volunteer worker" % jid)
    deadline, seen, last_pos = time.monotonic() + timeout, 0, None
    while True:
        if time.monotonic() > deadline:
            raise GarlicError("no worker answered in time; try again")
        try:
            status, info = _request("GET", "/api/v1/jobs/%s" % jid, headers=hdrs)
        except GarlicBusy:
            continue
        if status >= 400:
            raise GarlicError(info.get("error") or "could not read the job (HTTP %d)" % status)
        for entry in (info.get("logs") or [])[seen:]:
            if entry.get("msg"):
                log("  worker: %s" % entry["msg"])
        seen = len(info.get("logs") or [])
        if info.get("status") == "queued" and info.get("queue_position") not in (None, 0, last_pos):
            last_pos = info["queue_position"]
            log("  queue position %s of %s" % (last_pos, info.get("queue_total", "?")))
        if info.get("status") == "done":
            break
        if info.get("status") == "failed":
            raise GarlicError(info.get("error") or "the worker failed")
        time.sleep(1)
    status, res = _request("GET", "/api/v1/jobs/%s/result" % jid, headers=hdrs)
    if status >= 400:
        raise GarlicError(res.get("error") or "could not fetch the keys (HTTP %d)" % status)
    out = b""
    for name, size in (("key1", 32), ("key2", 32), ("nonce1", 8), ("nonce2", 8)):
        v = res.get(name)
        if not isinstance(v, str) or len(v) != size:
            raise GarlicError("the worker's answer is missing %s" % name)
        out += bytes.fromhex(v)
    return out


# ---------------------------------------------------------------- service status (public, no sign-in)
def status(timeout: float = 20) -> dict | None:
    """GarlicSaves' public stats (queues, workers), or None when it doesn't answer."""
    try:
        code, data = _request("GET", "/api/v1/stats", timeout=timeout)
    except GarlicError:
        return None
    return data if code == 200 and isinstance(data, dict) else None
