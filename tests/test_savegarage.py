"""The Save Garage bridge, on a fake data folder laid out like Save Garage's."""

import os
import shutil
import tempfile
import unittest
from pathlib import Path

from leonida_forge import savegarage

JSAV = b"JSAV" + bytes(60)


class SaveGarageBridgeTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        for sess, data in (("20261208-060442", JSAV + b"old"), ("20261208-071500", JSAV + b"new")):
            d = self.root / "consoles" / "020000C0FFEE" / "sessions" / sess / "dec" / "sdimg_SAVEDATASARC0001"
            d.mkdir(parents=True)
            (d / "SARC0001").write_bytes(data)
        undecrypted = self.root / "consoles" / "020000C0FFEE" / "sessions" / "20261208-071500" / "dec" / "sdimg_SAVEDATASARC0002"
        undecrypted.mkdir(parents=True)

    def tearDown(self):
        shutil.rmtree(self.root)

    def test_latest_and_older(self):
        self.assertTrue(savegarage.resolve("sg:latest/SARC0001", self.root).read_bytes().endswith(b"new"))
        self.assertTrue(savegarage.resolve("sg:latest-1/SARC0001", self.root).read_bytes().endswith(b"old"))
        self.assertTrue(savegarage.resolve("sg:20261208-060442/sarc0001", self.root).read_bytes().endswith(b"old"))

    def test_clear_errors(self):
        with self.assertRaises(FileNotFoundError):
            savegarage.resolve("sg:latest/SARC0002", self.root)     # folder there, decrypt not finished
        with self.assertRaises(FileNotFoundError):
            savegarage.resolve("sg:latest-5/SARC0001", self.root)


if __name__ == "__main__":
    unittest.main()
