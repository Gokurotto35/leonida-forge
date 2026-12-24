"""Pair with a PS5 once, through its own Data Transfer menu.

How it works (protocol as in GarlicTransfer's poc/dt_pair.py):
1. We answer the PS5's network search as a pretend console named "Leonida Forge Pairing".
2. You pick that name in Settings > System > System Software > Data Transfer on the PS5.
3. The PS5 connects to us (TCP 1004) and sends an encrypted 88-byte "power on" request.
4. A GarlicSaves volunteer worker derives the session key; we decrypt the request, check it came
   from the console we expected, and keep its first 32 bytes: that is the pairing.
We never answer the encrypted request and never start a transfer, so the PS5 shows
"Can't transfer data": that is expected.
"""

from __future__ import annotations

import ipaddress
import select
import socket
import struct
import sys
import time
from pathlib import Path

from . import garlic, storage
from .records import recv_exact, recv_record

HOST_ID = b"020000000001"              # the ID we advertise as (the same one GarlicTransfer uses)
HOST_NAME = b"Leonida Forge Pairing"
DISCOVERY_PORT, COMMAND_PORT = 1006, 1004
POWER_BODY_SIZE, PREFIX_SIZE = 88, 32


class PairError(Exception):
    pass


class _Reader:
    """socket.recv with one deadline across many partial reads."""

    def __init__(self, sock, deadline):
        self.sock, self.deadline = sock, deadline

    def recv(self, size):
        left = self.deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("pairing timed out while reading from the PS5")
        self.sock.settimeout(min(30, left))
        return self.sock.recv(size)


def _local_ip_for(ps5_ip: str) -> str:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect((ps5_ip, DISCOVERY_PORT))
        ip = s.getsockname()[0]
    if ip == "0.0.0.0":
        raise PairError("this PC has no network route to %s" % ps5_ip)
    return ip


def _discovery_reply(command: bytes, my_ip: str, system_version: str) -> bytes | None:
    common = (b"HTTP/1.1 200 Ok\nhost-id:" + HOST_ID + b"\nhost-request-port:" + str(COMMAND_PORT).encode()
              + b"\ndevice-discovery-protocol-version:00030010\n")
    if command == b"SRCH":
        return common + b"host-type:PS5\nhost-name:" + HOST_NAME + b"\nsystem-version:" + system_version.encode() + b"\n"
    if command == b"LAUNCH4":
        addr = ipaddress.IPv6Address("::ffff:" + my_ip).packed.hex().encode()
        return common + b"host-network:0\nhost-address:" + addr + b"\n"
    return None


def _read_power_request(client, deadline, log) -> tuple[bytes, bytes]:
    """Handshake, derive the key, decrypt the 0x91 request. Returns (32-byte prefix, 6-byte host id)."""
    import os
    reader = _Reader(client, deadline)
    server_value = os.urandom(16)
    client.sendall(server_value + bytes(48))
    client_value = recv_exact(reader, 64)[:16]
    log("PS5 connected. Asking GarlicSaves for the session key (usually under a minute)...")
    derived = garlic.derive_ppr(client_value, server_value, log=log,
                                timeout=max(5.0, deadline - time.monotonic()))
    key, nonce = derived[:16], derived[32:36]
    if recv_record(reader, key, nonce, 0):
        raise PairError("unexpected handshake data from the PS5")
    header = recv_record(reader, key, nonce, 1)
    if len(header) != 16:
        raise PairError("unexpected request header from the PS5")
    command, _sub, _ver, _flags, size = struct.unpack("<BBHIQ", header)
    if command != 0x91 or size != POWER_BODY_SIZE:
        raise PairError("the PS5 sent a different request than expected (0x%02x, %d bytes)" % (command, size))
    body, seq = bytearray(), 2
    while len(body) < POWER_BODY_SIZE:
        chunk = recv_record(reader, key, nonce, seq)
        if not chunk or len(body) + len(chunk) > POWER_BODY_SIZE:
            raise PairError("the PS5's request has the wrong length")
        body += chunk
        seq += 1
    return bytes(body[:PREFIX_SIZE]), bytes(body[32:38])


def pair(ps5_ip: str, host_id: str, system_version: str, duration: int = 300, log=print) -> Path:
    """Wait for the PS5 to pick us in Data Transfer and store the pairing. Returns where it was saved."""
    ps5_ip = str(ipaddress.IPv4Address(ps5_ip))
    if len(host_id) != 12 or len(system_version) != 8:
        raise PairError("host ID / system version must come from 'ps5 find'")
    garlic._worker_key()                                   # fail early if not signed in
    my_ip = _local_ip_for(ps5_ip)
    listen_ip = "0.0.0.0" if sys.platform == "darwin" else my_ip
    deadline = time.monotonic() + duration
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as disc, socket.socket(socket.AF_INET, socket.SOCK_STREAM) as cmd:
        for s in (disc, cmd):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            disc.bind(("0.0.0.0", DISCOVERY_PORT))
            cmd.bind((listen_ip, COMMAND_PORT))
        except PermissionError as e:
            raise PairError("not allowed to open ports 1004/1006 (%s); on Linux/macOS run with sudo" % e) from None
        except OSError as e:
            raise PairError("ports 1004/1006 are in use: close GarlicTransfer and Save Garage first (%s)" % e) from None
        cmd.listen(1)
        log("Listening on %s (search: UDP 1006, connection: TCP %d)." % (my_ip, COMMAND_PORT))
        log("Ready. On the PS5: Settings > System > System Software > Data Transfer > Continue,")
        log("then pick \"Leonida Forge Pairing\". (\"Can't transfer data\" afterwards is expected.)")
        while (left := deadline - time.monotonic()) > 0:
            ready, _, _ = select.select([disc, cmd], [], [], min(0.5, left))
            for s in ready:
                if s is disc:
                    try:
                        packet, addr = disc.recvfrom(4096)
                    except ConnectionResetError:          # Windows reports an earlier unreachable reply here
                        continue
                    what = packet.split(b" ", 1)[0].decode("ascii", "replace")[:12]
                    if addr[0] != ps5_ip:
                        log("  (search %s from %s ignored: not the chosen PS5)" % (what, addr[0]))
                        continue
                    reply = _discovery_reply(packet.split(b" ", 1)[0], my_ip, system_version)
                    if reply:
                        disc.sendto(reply, addr)
                        log("  PS5 searched (%s) and got our answer." % what)
                    continue
                client, addr = cmd.accept()
                with client:
                    if addr[0] != ps5_ip:
                        continue
                    prefix, seen_id = _read_power_request(client, deadline, log)
                if seen_id != bytes.fromhex(host_id):
                    raise PairError("the request came from a different console than the one chosen")
                path = storage.pairing_path(host_id, system_version)
                storage.write_private(path, prefix)
                return path
    raise PairError("timed out: the PS5 didn't pick \"Leonida Forge Pairing\" in time")


def paired(host_id: str, system_version: str) -> bool:
    p = storage.pairing_path(host_id, system_version)
    return p.exists() and p.stat().st_size == PREFIX_SIZE
