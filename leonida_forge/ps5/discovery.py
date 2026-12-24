"""Find PS5 consoles on the local network (the same UDP search the PS5 app uses, port 1006)."""

from __future__ import annotations

import errno
import select
import socket
import time
from dataclasses import dataclass

SEARCH = b"SRCH * HTTP/1.1\ndevice-discovery-protocol-version:00030000\n"
PORT = 1006
_RESET = {errno.ECONNRESET, 10054}


@dataclass
class Console:
    ip: str
    name: str
    host_id: str          # 12 hex digits
    system_version: str   # 8 hex digits, e.g. 14400005 = firmware 14.40
    status: str           # "200 Ok" when awake, "620 Server Standby" in rest mode

    @property
    def firmware(self) -> str:
        v = self.system_version
        return "%d.%s" % (int(v[:2]), v[2:4]) if len(v) == 8 and v.isdigit() else v


def _parse(packet: bytes, ip: str) -> Console | None:
    if not packet.startswith(b"HTTP/1.1"):
        return None
    lines = packet.decode("ascii", "replace").splitlines()
    fields = dict(line.split(":", 1) for line in lines[1:] if ":" in line)
    return Console(ip, fields.get("host-name", "PS5"), fields.get("host-id", ""),
                   fields.get("system-version", ""), lines[0][9:].strip())


def local_ipv4s() -> list[str]:
    """This PC's IPv4 addresses (one per network adapter), without loopback."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith(("127.", "169.254.")))


def _routes(targets: list[str] | None) -> list[tuple[str, str]]:
    """(local address to send from, where to send). Windows sends 255.255.255.255 out of one adapter
    only, so we also send from every adapter to its own /24 broadcast address, as GarlicTransfer does."""
    if targets:
        return [("", t) for t in targets]
    routes = [("", "255.255.255.255")]
    for ip in local_ipv4s():
        routes.append((ip, "255.255.255.255"))
        routes.append((ip, ip.rsplit(".", 1)[0] + ".255"))
    return routes


def find(timeout: float = 2.0, target: str | None = None, also: list[str] | None = None) -> list[Console]:
    """Search for consoles. target: ask only that IP. also: IPs to ask directly as well as broadcasting
    (e.g. the last console we saw)."""
    found: dict[str, Console] = {}
    routes = _routes([target] if target else None) + [("", ip) for ip in (also or []) if not target]
    socks = []
    try:
        for bind, dest in routes:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
                if bind:
                    s.bind((bind, 0))
                s.setblocking(False)
                s.sendto(SEARCH, (dest, PORT))
            except OSError:
                s.close()
                continue
            socks.append(s)
        deadline = time.monotonic() + timeout
        while socks and (left := deadline - time.monotonic()) > 0:
            ready, _, _ = select.select(socks, [], [], min(0.2, left))
            for s in ready:
                try:
                    packet, (ip, _) = s.recvfrom(4096)
                except BlockingIOError:
                    continue
                except OSError as e:
                    if e.errno in _RESET or getattr(e, "winerror", None) == 10054:
                        continue
                    raise
                console = _parse(packet, ip)
                if console and console.host_id:
                    found[ip] = console
    finally:
        for s in socks:
            s.close()
    return list(found.values())
