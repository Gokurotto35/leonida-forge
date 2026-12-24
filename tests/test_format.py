"""Reading a save and writing it back without changing a byte."""

import unittest

import made_up
from leonida_forge import rawjson
from leonida_forge.diff import diff
from leonida_forge.joaat import joaat, key_of
from leonida_forge.jsav import Jsav, JsavError
from leonida_forge.paths import get_value, resolve, set_value


class HashTest(unittest.TestCase):
    def test_known_hash(self):
        self.assertEqual(key_of(joaat("vehicles")), "$0x74b31be3")

    def test_case_counts_like_in_the_save(self):
        self.assertEqual(joaat("MasterVersion"), 0x029BBF82)
        self.assertNotEqual(joaat("masterversion"), 0x029BBF82)


class JsonTest(unittest.TestCase):
    def test_numbers_keep_their_text(self):
        src = b'{"a":930.047974,"b":15,"c":-0.000000,"d":[1,2.500000],"e":true}'
        self.assertEqual(rawjson.dumps(rawjson.loads(src)), src)

    def test_repeated_keys_survive(self):
        src = b'{"k":{"$data":"0x1"},"k":{"$data":"0x2"}}'
        obj = rawjson.loads(src)
        self.assertEqual(len(obj), 2)
        self.assertEqual(rawjson.dumps(obj), src)


class SaveTest(unittest.TestCase):
    def test_untouched_rebuild_is_identical(self):
        self.assertEqual(made_up.save().build(), made_up.raw())

    def test_every_block_reencodes_identically(self):
        for b in made_up.save().blocks:
            with self.subTest(block=key_of(b.hash)):
                self.assertEqual(rawjson.dumps(b.tree), b.raw)

    def test_an_edit_changes_only_its_own_block(self):
        s = made_up.save()
        blk, parent, key = resolve(s, "code/SimpleVariables/GameClockHour")
        set_value(parent, key, rawjson.number(7))
        blk.touch()
        t = made_up.again(s)
        self.assertEqual([a.hash for a, b in zip(made_up.save().blocks, t.blocks) if a.raw != b.raw], [blk.hash])
        _, p, k = resolve(t, "code/SimpleVariables/GameClockHour")
        self.assertEqual(get_value(p, k), "7")

    def test_diff_finds_exactly_the_edit(self):
        s = made_up.save()
        blk, parent, key = resolve(s, "code/SimpleVariables/GameClockHour")
        old = str(get_value(parent, key))
        set_value(parent, key, rawjson.number(7))
        blk.touch()
        changes = diff(made_up.save(), made_up.again(s))
        self.assertEqual([(c.kind, c.old, c.new) for c in changes], [("changed", old, "7")])

    def test_damaged_files_are_refused(self):
        for bad in (b"", b"PK\x03\x04", made_up.raw()[:3000], b"JSAV" + bytes(60)[:10]):
            with self.assertRaises(JsavError):
                Jsav.parse(bad)


if __name__ == "__main__":
    unittest.main()
