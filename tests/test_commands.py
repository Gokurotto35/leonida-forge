"""The command line, on the example save."""

import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

import made_up
from leonida_forge import armory, demo, moneyedit, package, story
from leonida_forge.cli import main
from leonida_forge.jsav import load


def run(*args) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main([str(a) for a in args])
    return code, out.getvalue()


class CommandTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name
        self.save = os.path.join(d.name, "try.SARC0000")
        self.assertEqual(run("example", self.save)[0], 0)

    def test_edit_check_undo(self):
        self.assertEqual(run("bank", self.save, "max")[0], 0)
        b = moneyedit.find_bank(load(self.save))
        self.assertEqual(b.spendable, b.most)
        self.assertIn("0 error(s)", run("check", self.save)[1])
        self.assertEqual(run("undo", self.save)[0], 0)
        self.assertEqual(load(self.save).build(), made_up.raw())

    def test_a_refused_edit_writes_nothing(self):
        self.assertNotEqual(run("item", self.save, "Jason", "Zombix", 99)[0], 0)
        self.assertEqual(load(self.save).build(), made_up.raw())

    def test_from_a_zip_to_a_zip(self):
        src, recipe, out = (os.path.join(self.dir, n) for n in ("in.zip", "edits.txt", "out.zip"))
        with open(src, "wb") as f:
            f.write(made_up.decrypted_zip(13))
        with open(recipe, "w", encoding="utf-8") as f:
            f.write("bank max\nfill\n")
        self.assertEqual(run("prepare", src, recipe, out, "--slot", 5)[0], 0)
        sarc, data = package.read_save(out)
        self.assertEqual(sarc, "SARC0005")
        self.assertNotEqual(data, made_up.raw())

    def test_what_gear_up_still_sells_is_left_out(self):
        gone = next(m for m in story.MISSIONS if m.title == "Gear Up").done
        early = os.path.join(self.dir, "early.SARC0001")
        with mock.patch.object(demo, "FINISHED", tuple(r for r in demo.FINISHED if r not in gone)):
            with open(early, "wb") as f:
                f.write(demo.build().build())
        code, said = run("gun-add", early, "--who", "jason", "--all")
        self.assertEqual(code, 0)
        self.assertIn("longarms left out", said)
        self.assertNotIn("skipped", said)
        s = load(early)
        self.assertFalse(set(armory.owned_guns(s, "jason")) & set(story.held_back(s, "jason")))

    def test_a_refusal_is_one_line(self):
        self.assertEqual(run("tattoo", self.save, "lucia", "no such tattoo"), (1, "error: 0 tattoos match 'no such tattoo'\n"))


if __name__ == "__main__":
    unittest.main()
