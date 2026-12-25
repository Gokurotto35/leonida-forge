"""The zip around a save: opening it, packing an edited save, another slot, and an encrypted zip."""

import os
import struct
import tempfile
import unittest

import made_up
from leonida_forge import asav, edits, package, sfo


def edited() -> bytes:
    s = made_up.save()
    edits.apply(s, "bank max")
    return s.build()


class OpenTest(unittest.TestCase):
    def test_every_layout(self):
        for prefix, inside in (("sdimg_", ""), ("", ""), ("sdimg_", "folder/deeper/")):
            files = package.read_zip(made_up.decrypted_zip(3, prefix=prefix, inside=inside))
            slot = package.one_slot(files)
            self.assertEqual((slot.sarc, slot.number, slot.title), ("SARC0003", 3, "Slot 3"))
            self.assertEqual(package.slot_files(files, slot)["SARC0003"], made_up.raw())

    def test_several_slots(self):
        found = package.slots(package.read_zip(made_up.decrypted_zip(5, 2, 13)))
        self.assertEqual([s.number for s in found], [2, 5, 13])

    def test_what_is_wrong_is_said(self):
        for files, words in ((made_up.zip_of({"sdimg_SAVEDATASARC0003": made_up.image()}), "still encrypted"),
                             (made_up.zip_of({"holiday.jpg": b"x"}), "no GTA VI save"),
                             (made_up.zip_of({"sdimg_SAVEDATASARC0003/SARC0003": b"\0" * 99}), "Decrypt it again")):
            with self.assertRaisesRegex(package.PackageError, words):
                package.slots(package.read_zip(files))
        with self.assertRaisesRegex(package.PackageError, "can't be read"):
            package.read_zip(b"PK\x03\x04 and then nothing")


class SaveMgrTest(unittest.TestCase):
    """Saves from Garlic SaveMgr on a jailbroken PS5: the game's own layer is still on."""

    def test_its_download_opens_and_packs(self):
        files = package.read_zip(made_up.savemgr_zip(0, 13))
        self.assertEqual([(s.number, s.title) for s in package.slots(files)], [(0, "Slot 0"), (13, "Slot 13")])
        slot = package.one_slot(files, "SARC0013")
        mine = package.slot_files(files, slot)
        self.assertEqual(mine["SARC0013"], made_up.raw())
        self.assertEqual(mine["chives.dat"][32:], made_up.container("SARC0013"))
        out = package.read_zip(package.pack_bytes(files, slot, edited(), number=5)[0])
        self.assertEqual({n.split("/")[0] for n in out}, {"sdimg_SAVEDATASARC0005"})        # only the slot, nothing of the rest
        self.assertEqual(out["sdimg_SAVEDATASARC0005/SARC0005"], edited())
        self.assertEqual(out["sdimg_SAVEDATASARC0005/chives.dat"][16:24], b"SARC0005")

    def test_a_damaged_one_is_refused(self):
        good = made_up.container("SARC0013")
        for bad in (good[:-0x1000], good[:0x14] + bytes(4) + good[0x18:], good[:80]):
            with self.subTest(len(bad)), self.assertRaisesRegex(package.PackageError, "Decrypt it again"):
                package.slots(package.read_zip(made_up.zip_of({"sdimg_SAVEDATASARC0013/SARC0013": bad})))

    def test_the_cipher(self):
        key = bytes(range(32))                              # FIPS 197, appendix C.3
        block = int.from_bytes(bytes.fromhex("00112233445566778899aabbccddeeff"), "big")
        self.assertEqual(asav.crypt(bytes(16), key, block).hex(), "8ea2b7ca516745bfeafc49904b496089")

    def test_lz4(self):
        self.assertEqual(asav.lz4(b"\x32abc\x03\x00\x10d", 10), b"abcabcabcd")     # a match that repeats what it writes
        for bad, size in ((b"\x32abc\x04\x00", 9), (b"\x32abc\x00\x00", 9), (b"\x50abc", 5), (b"\x30abc", 4), (b"\xf0", 15)):
            with self.assertRaises(asav.AsavError):
                asav.lz4(bad, size)


class PackTest(unittest.TestCase):
    def pack(self, **kw):
        files = package.read_zip(made_up.decrypted_zip(3))
        data, info = package.pack_bytes(files, package.one_slot(files), edited(), **kw)
        return package.read_zip(data), info, files

    def test_only_the_save_and_its_room_change(self):
        out, info, files = self.pack()
        changed = {n for n in files if out[n] != files[n]}
        self.assertEqual(set(out), set(files))
        self.assertEqual(changed, {"sdimg_SAVEDATASARC0003/SARC0003", "sdimg_SAVEDATASARC0003/chives.dat"})
        self.assertEqual(info["room"], (0x4000, 0x4000 + package.ROOM_MIN))

    def test_an_unchanged_save_packs_as_it_was(self):
        files = package.read_zip(made_up.decrypted_zip(3))
        data, _ = package.pack_bytes(files, package.one_slot(files), made_up.raw())
        self.assertEqual(package.read_zip(data), files)

    def test_another_slot_everywhere_it_is_named(self):
        out, info, _ = self.pack(number=7)
        self.assertEqual((info["slot"], info["moved"]), ("SARC0007", ("SARC0003", "SARC0007")))
        self.assertEqual(out["sdimg_SAVEDATASARC0007/SARC0007"], edited())
        self.assertFalse([n for n in out if "0003" in n])
        self.assertNotIn(b"0003", out["sdimg_SAVEDATASARC0007/chives.json"])
        p = sfo.read(out["sdimg_SAVEDATASARC0007/sce_sys/param.sfo"])
        self.assertEqual((p["SAVEDATA_DIRECTORY"], p["SUBTITLE"]), ("SAVEDATASARC0007", "Slot 3"))
        c = out["sdimg_SAVEDATASARC0007/chives.dat"]
        a = c[32:]
        self.assertEqual((c[16:24], a[package.OFF_NAME:package.OFF_NAME + 8]), (b"SARC0007", b"SARC0007"))
        self.assertEqual(struct.unpack_from("<I", a, package.OFF_NUMBER)[0], 7)
        self.assertEqual(struct.unpack_from("<I", a, package.OFF_CHECKSUM)[0], package.header_checksum(a))
        with self.assertRaises(package.PackageError):
            self.pack(number=15)

    def test_without_a_keystone_it_is_refused(self):
        files = package.read_zip(made_up.decrypted_zip(3))
        del files["sdimg_SAVEDATASARC0003/sce_sys/keystone"]
        with self.assertRaisesRegex(package.PackageError, "keystone"):
            package.pack_bytes(files, package.one_slot(files), edited())

    def test_room_is_only_added_after_the_container(self):
        before = made_up.chives("SARC0003", 0x200)
        after, was, now = package.roomy_chives(before)
        self.assertEqual((was, now), (0x200, 0x200 + package.ROOM_MIN))
        self.assertEqual(after[32:32 + 0x200], before[32:])
        self.assertEqual(set(after[32 + 0x200:]), {0})
        self.assertEqual(package.roomy_chives(after)[0], after)                 # once is enough
        self.assertEqual(package.roomy_chives(b"something else")[0], b"something else")


class UnpackTest(unittest.TestCase):
    def test_the_image_comes_out_as_it_is(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("sdimg_SAVEDATASARC0003", "SAVEDATASARC0003"):
                z = os.path.join(d, name + ".zip")
                with open(z, "wb") as f:
                    f.write(made_up.zip_of({name: made_up.image()}))
                paths = package.unpack(z, os.path.join(d, "raw_" + name))
                self.assertEqual([os.path.basename(p) for p in paths], ["sdimg_SAVEDATASARC0003"])
                with open(paths[0], "rb") as f:
                    self.assertEqual(f.read(), made_up.image())
            z = os.path.join(d, "decrypted.zip")
            with open(z, "wb") as f:
                f.write(made_up.decrypted_zip(3))
            with self.assertRaises(package.PackageError):
                package.unpack(z, d)


if __name__ == "__main__":
    unittest.main()
