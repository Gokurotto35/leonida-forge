"""The 'ps5' commands of the CLI."""

from __future__ import annotations


def _search(ip: str | None):
    from . import storage
    from .discovery import find
    consoles = find(target=ip) if ip else find(also=storage.last_consoles())
    if consoles:
        storage.remember_consoles([c.ip for c in consoles])    # so next time a plain search finds it too
    return consoles


def _pick_console(ip: str | None):
    consoles = _search(ip)
    if not consoles:
        print("No PS5 answered. Is it on (not in rest mode) and on the same network?"
              + ("" if ip else " Try --ip with its address (Settings > System > System Software > Console Information)."))
        return None
    if len(consoles) > 1:
        print("More than one PS5 found; pick one with --ip:")
        for c in consoles:
            print("  %s  %s" % (c.ip, c.name))
        return None
    return consoles[0]


def cmd_find(a) -> int:
    from .discovery import local_ipv4s
    from .pair import paired
    consoles = _search(a.ip)
    if not consoles:
        print("No PS5 answered. Searched from: %s" % (", ".join(local_ipv4s()) or "?"))
        print("Is it on (not in rest mode)? Try --ip with its address once; it's remembered after that.")
        return 1
    for c in consoles:
        print("%-15s %-20s firmware %-6s id %s  %s  %s" % (
            c.ip, c.name, c.firmware, c.host_id, c.status,
            "PAIRED" if paired(c.host_id, c.system_version) else "not paired"))
    return 0


def cmd_login(a) -> int:
    from .garlic import GarlicError, login, signed_in_user
    if signed_in_user() and not a.again:
        print("Already signed in as %s (use --again to sign in anew)." % signed_in_user())
        return 0

    import webbrowser

    def show(code, url):
        print("\nApprove this code on GarlicSaves (opening your browser):")
        print("  %s\n  code: %s\n" % (url, code))
        try:
            webbrowser.open(url)
        except Exception:
            pass
        print("Waiting for you to approve it (up to 10 minutes; Ctrl+C to stop)", end="", flush=True)

    print("Contacting GarlicSaves (it can take up to half a minute when busy)", end="", flush=True)

    def tick():
        print(".", end="", flush=True)

    try:
        user = login(show, on_wait=tick)
    except GarlicError as e:
        print("\nSign-in failed:", e)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Nothing was saved; run login again when ready.")
        return 1
    print()
    print("Signed in to GarlicSaves%s." % (" as " + user if user else ""))
    return 0


def cmd_pair(a) -> int:
    from .garlic import GarlicError
    from .pair import PairError, pair, paired
    c = _pick_console(a.ip)
    if not c:
        return 1
    if paired(c.host_id, c.system_version) and not a.again:
        print("%s (%s, firmware %s) is already paired. Use --again to pair anew." % (c.name, c.ip, c.firmware))
        return 0
    print("Pairing with %s at %s (firmware %s)." % (c.name, c.ip, c.firmware))
    try:
        path = pair(c.ip, c.host_id, c.system_version, duration=a.wait)
    except (PairError, GarlicError, TimeoutError, OSError, ValueError, EOFError) as e:
        print("Pairing stopped:", e)
        return 1
    print("Paired. Saved to %s" % path)
    return 0


def _status_line(d) -> tuple[str, bool]:
    if d is None:
        return "GarlicSaves: no answer (down or in maintenance)", False
    free_run, prio_run = d.get("free_running", 0), d.get("priority_running", 0)
    ok = bool(free_run)
    return ("GarlicSaves: free queue %s waiting, %s running | priority %s waiting, %s running | %s workers  %s" % (
        d.get("free_queued", "?"), free_run, d.get("priority_queued", "?"), prio_run, d.get("workers_online", "?"),
        "-> FREE JOBS ARE MOVING" if ok else "-> free queue stalled")), ok


def cmd_garlic(a) -> int:
    import time
    from .garlic import status
    while True:
        line, ok = _status_line(status())
        print(time.strftime("%H:%M:%S"), line, flush=True)
        if not a.watch or ok:
            if ok and a.watch:
                print("\a\nGo: click \"Retry decrypting\" in Save Garage now.")
            return 0 if ok else 1
        time.sleep(max(30, a.every))


def add(sub) -> None:
    p = sub.add_parser("ps5", help="connect to your PS5 (find, login, pair)")
    s = p.add_subparsers(dest="ps5cmd", required=True)
    c = s.add_parser("find", help="list PS5 consoles on this network"); c.add_argument("--ip"); c.set_defaults(fn=cmd_find)
    c = s.add_parser("login", help="sign this install in to GarlicSaves (needed for pairing)")
    c.add_argument("--again", action="store_true"); c.set_defaults(fn=cmd_login)
    c = s.add_parser("garlic", help="is GarlicSaves working right now? (--watch waits until it is)")
    c.add_argument("--watch", action="store_true", help="check every minute until free jobs move, then beep")
    c.add_argument("--every", type=int, default=60, help="seconds between checks (min 30)"); c.set_defaults(fn=cmd_garlic)
    c = s.add_parser("pair", help="pair with the PS5 through its Data Transfer menu")
    c.add_argument("--ip", help="the PS5's address, if search doesn't find it")
    c.add_argument("--wait", type=int, default=300, help="seconds to wait for the PS5 (default 300)")
    c.add_argument("--again", action="store_true", help="pair even if already paired"); c.set_defaults(fn=cmd_pair)
