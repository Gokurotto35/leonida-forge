"""A fake PS5 pairs with the real listener over localhost; the GarlicSaves worker is replaced by known keys."""

import os
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
except ImportError:            # cryptography is only needed for PS5 features
    AESGCM = None

KEY, NONCE = bytes(range(16)), b"\x01\x02\x03\x04"
TEST_PORT = 51004             # the real 1004 needs admin rights on Linux/macOS


def _send_record(sock, seq, plain):
    n = 16 - len(plain) % 16
    padded = plain + bytes(n - 1) + bytes([n])
    header = struct.pack("<QQQ", 8, seq, len(padded))
    sock.sendall(header + AESGCM(KEY).encrypt(NONCE + struct.pack("<Q", seq), padded, header))


def _fake_ps5(host_id: bytes, prefix: bytes):
    time.sleep(0.3)
    with socket.create_connection(("127.0.0.1", TEST_PORT), timeout=5) as s:
        s.recv(64)
        s.sendall(os.urandom(16) + bytes(48))
        _send_record(s, 0, b"")
        _send_record(s, 1, struct.pack("<BBHIQ", 0x91, 2, 0x130, 0, 88))
        _send_record(s, 2, prefix + host_id + bytes(88 - 38))


@unittest.skipIf(AESGCM is None, "cryptography not installed")
class PairingSimTest(unittest.TestCase):
    def test_pairing_with_fake_console(self):
        from leonida_forge.ps5 import garlic, pair, storage
        host_id = "020000c0ffee"
        prefix = bytes(range(100, 132))
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(storage, "data_dir", lambda: __import__("pathlib").Path(tmp)), \
             mock.patch.object(garlic, "_worker_key", lambda: "test"), \
             mock.patch.object(garlic, "derive_ppr", lambda c, s, **k: KEY + bytes(16) + NONCE + bytes(4)), \
             mock.patch.object(pair, "_local_ip_for", lambda ip: "127.0.0.1"), \
             mock.patch.object(pair, "DISCOVERY_PORT", 0), \
             mock.patch.object(pair, "COMMAND_PORT", TEST_PORT):
            t = threading.Thread(target=_fake_ps5, args=(bytes.fromhex(host_id), prefix))
            t.start()
            path = pair.pair("127.0.0.1", host_id, "14400005", duration=10, log=lambda *a: None)
            t.join()
            self.assertEqual(path.read_bytes(), prefix)
            self.assertTrue(pair.paired(host_id, "14400005"))


if __name__ == "__main__":
    unittest.main()
