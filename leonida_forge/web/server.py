"""The page's local web server. Standard library only, and only this computer can reach it (127.0.0.1).

Reading is GET, everything that changes something is POST. A POST needs the page's token (made fresh at every start and
only written into the page itself), a Host of 127.0.0.1 or localhost and, when the browser sends one, a matching Origin,
so no other website can make your browser edit a save here. Nothing goes to the internet except the GarlicSaves queue
check, and only when its button is pressed.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import sys
import threading
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from .. import __version__, gamedata, workspace
from ..jsav import Jsav
from . import actions, views

STATIC = Path(__file__).parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".svg": "image/svg+xml", ".woff2": "font/woff2"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
TOKEN = secrets.token_urlsafe(24)
PORT = 7290
QUEUE_URL = "https://garlicsaves.com/api/v1/stats"
MAX_JSON = 1 << 20

_parsed: dict[str, tuple[tuple, Jsav]] = {}


class NotFound(Exception):
    pass


def _view(save: workspace.OpenSave) -> Jsav:
    """The edited copy for reading, kept parsed until the file changes. Views never change it."""
    st = save.path.stat()
    key = (st.st_mtime_ns, st.st_size)
    hit = _parsed.get(save.id)
    if not hit or hit[0] != key:
        _parsed.clear()                                     # one save is worked on at a time
        hit = _parsed[save.id] = (key, save.jsav())
    return hit[1]


def _state(save: workspace.OpenSave) -> dict:
    return {**save.summary(), "changeList": save.changes, "canUndo": save.can_undo(), "findings": views.findings(_view(save))}


# ------------------------------------------------------------------------------------------------ GET
def get_start(q: dict) -> dict:
    return {"version": __version__, "tables": gamedata.source(), "saves": [s.summary() for s in workspace.recent()],
            "folder": str(workspace.root())}


def get_save(q: dict) -> dict:
    return _state(workspace.get(q.get("id", "")))


def get_section(q: dict) -> dict:
    build = views.SECTIONS.get(q.get("name", ""))
    if build is None:
        raise NotFound
    return build(_view(workspace.get(q.get("id", ""))))


def get_look(q: dict) -> dict:
    """One table or list, asked for when it is opened."""
    save, what = workspace.get(q.get("id", "")), q.get("what", "")
    j = _view(save)
    if what == "parts":
        return views.car_parts(j, q.get("car", ""))
    if what == "garments":
        return views.garments(j, "lucia" if q.get("who") == "lucia" else "jason", q.get("want", ""))
    if what == "items":
        return views.items(j, q.get("find", ""))
    if what == "stats":
        return views.stat_rows(j, q.get("find", ""))
    if what == "blocks":
        return views.blocks(j)
    if what == "compare":
        other = q.get("with", "")
        return views.compare(workspace.get(other).jsav() if other else save.original(), j)
    raise NotFound


def get_queue(q: dict) -> dict:
    req = urllib.request.Request(QUEUE_URL, headers={"User-Agent": "LeonidaForge/" + __version__})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            d = json.loads(r.read(1 << 16))
    except (OSError, ValueError):
        raise workspace.SaveError("GarlicSaves didn't answer. Try again in a minute.") from None
    return {k: d.get(k) for k in ("free_queued", "priority_queued", "free_queue_closed", "workers_online")}


# ------------------------------------------------------------------------------------------------ POST
def post_demo(b: dict) -> dict:
    return _state(workspace.open_demo())


def post_do(b: dict) -> dict:
    save = workspace.get(str(b.get("id", "")))

    def edit(j: Jsav) -> tuple[str, list[str]]:
        done = actions.run(j, str(b.get("action", "")), b.get("args") or {})
        return done.what, done.lines
    change = save.apply(edit)
    return {"change": change, "save": _state(save)}


def post_undo(b: dict) -> dict:
    save = workspace.get(str(b.get("id", "")))
    return {"undone": save.undo(), "save": _state(save)}


def post_start_over(b: dict) -> dict:
    save = workspace.get(str(b.get("id", "")))
    save.start_over()
    return {"save": _state(save)}


def post_forget(b: dict) -> dict:
    workspace.forget(str(b.get("id", "")))
    return get_start({})


GET = {"/api/start": get_start, "/api/save": get_save, "/api/section": get_section, "/api/look": get_look, "/api/queue": get_queue}
POST = {"/api/demo": post_demo, "/api/do": post_do, "/api/undo": post_undo, "/api/start-over": post_start_over,
        "/api/forget": post_forget}


def _explain(e: Exception) -> str:
    text = str(e).strip()
    if isinstance(e, KeyError):
        return "Something in this save isn't laid out the way Leonida Forge knows it (%s)." % text.strip("'\"")
    return text or type(e).__name__


class Handler(BaseHTTPRequestHandler):
    server_version = "LeonidaForge/" + __version__
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):                      # keep the window quiet
        pass

    # ---------------------------------------------------------------- answers
    def _send(self, code: int, body: bytes, ctype: str, extra: dict | None = None) -> None:
        self.send_response(code)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP,
                     "Cross-Origin-Resource-Policy": "same-origin", **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, data: dict) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json")

    def _refuse(self, code: int, why: str) -> None:
        self.close_connection = True                        # the request's body, if any, was not read
        self._json(code, {"error": why})

    def _answer(self, fn, arg) -> None:
        try:
            self._json(200, fn(arg))
        except NotFound:
            self._json(404, {"error": "not found"})
        except workspace.ChooseSlot as e:
            self._json(200, {"choose": [{"sarc": s.sarc, "number": s.number, "title": s.title} for s in e.slots]})
        except (workspace.SaveError, *actions.ERRORS) as e:
            self._json(400, {"error": _explain(e)})
        except Exception as e:                              # a bug: shown on the page and in the window
            import traceback
            traceback.print_exc()
            self._json(500, {"error": "Something went wrong in Leonida Forge: %s. Your save wasn't changed." % (_explain(e))})

    def _host_ok(self) -> bool:
        return re.sub(r":\d+$", "", self.headers.get("Host", "")) in ("127.0.0.1", "localhost")      # no DNS rebinding

    # ---------------------------------------------------------------- requests
    def do_GET(self):
        if not self._host_ok():
            return self._refuse(403, "forbidden")
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            page = (STATIC / "index.html").read_text(encoding="utf-8").replace("__TOKEN__", TOKEN)
            return self._send(200, page.encode("utf-8"), TYPES[".html"])
        if url.path == "/api/ping":
            return self._json(200, {"app": "leonida-forge", "version": __version__})
        if url.path in GET:
            return self._answer(GET[url.path], q)
        name = url.path.lstrip("/")
        file = STATIC / name
        if re.fullmatch(r"(fonts/)?[a-z0-9-]+\.(css|js|svg|woff2)", name) and file.is_file():
            return self._send(200, file.read_bytes(), TYPES[file.suffix])
        self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok():
            return self._refuse(403, "forbidden")
        origin = self.headers.get("Origin")
        if origin and origin != "http://" + self.headers.get("Host", ""):
            return self._refuse(403, "forbidden origin")
        if not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self._refuse(403, "This page is from before Leonida Forge was restarted. Reload it.")
        url = urlparse(self.path)
        size = int(self.headers.get("Content-Length") or 0)
        opening = url.path == "/api/open"
        if size > (workspace.MAX_FILE if opening else MAX_JSON):
            return self._refuse(413, "That file is too big to be a GTA VI save." if opening else "too big")
        body = self.rfile.read(size)
        if opening:
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            return self._answer(lambda data: _state(workspace.open_file(unquote(q.get("name", "")), data, q.get("slot"))), body)
        try:
            b = json.loads(body or b"{}")
        except ValueError:
            b = None
        if not isinstance(b, dict):
            return self._json(400, {"error": "json only"})
        if url.path == "/api/export":
            return self._export(b)
        if url.path in POST:
            return self._answer(POST[url.path], b)
        self._json(404, {"error": "not found"})

    def _export(self, b: dict) -> None:
        try:
            number = b.get("slot")
            name, data = workspace.get(str(b.get("id", ""))).export(int(number) if number is not None else None)
        except Exception as e:
            return self._json(400, {"error": _explain(e)})
        self._send(200, data, "application/octet-stream", {"X-File-Name": quote(name)})


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"       # on Windows it would let two programs share the port


def _running(port: int) -> str | None:
    """The version of the Leonida Forge already answering on that port, if one is."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:%d/api/ping" % port, timeout=1) as r:
            d = json.loads(r.read(1000))
            return d.get("version") if d.get("app") == "leonida-forge" else None
    except (OSError, ValueError, AttributeError):
        return None


def start(port: int | None = None) -> tuple[Server | None, int]:
    """(a server on the first free port, the port), or (None, port) when this version already runs there."""
    first = port or PORT
    for p in [first] if port else range(first, first + 20):
        if _running(p) == __version__:
            return None, p
        try:
            return Server(("127.0.0.1", p), Handler), p
        except OSError:
            continue
    raise OSError("no free port" if not port else "port %d is taken by another program" % port)


def serve(port: int | None = None, open_browser: bool = True) -> int:
    try:
        httpd, port = start(port)
    except OSError as e:
        print("Leonida Forge can't start: %s." % e)
        return 1
    url = "http://127.0.0.1:%d/" % port
    if httpd is None:
        print("Leonida Forge is already open: %s" % url)
        if open_browser:
            webbrowser.open(url)
        return 0
    print("Leonida Forge %s is open in your browser:  %s" % (__version__, url))
    print("Keep this window open while you use it. Close it when you're done.")
    print("Your saves stay on this computer, in %s" % workspace.root())
    sys.stdout.flush()
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nClosed.")
    return 0
