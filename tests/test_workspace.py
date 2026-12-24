"""Opening a save, editing the copy, undoing, starting over and taking it out again."""

import os
import tempfile
import unittest
from unittest import mock

import made_up
from leonida_forge import edits, moneyedit, package, workspace
from leonida_forge.tables import field, raw_column


def bank_max(s):
    return edits.apply_line(s, "bank max"), []


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = mock.patch.dict(os.environ, {"LEONIDA_HOME": d.name})
        p.start()
        self.addCleanup(p.stop)

    def test_a_zip_edited_and_exported(self):
        zipped = made_up.decrypted_zip(13)
        s = workspace.open_file("my save.zip", zipped)
        self.assertEqual((s.number, s.meta["title"], s.meta["file"]), (13, "Slot 13", "my save.zip"))
        change = s.apply(bank_max)
        self.assertIn("BuckMe", change["what"])
        name, data = workspace.get(s.id).export()
        self.assertEqual(name, "SARC0013_edited.zip")
        out = package.read_zip(data)
        b = moneyedit.find_bank(made_up.Jsav.parse(out["sdimg_SAVEDATASARC0013/SARC0013"]))
        self.assertEqual(b.spendable, b.most)
        self.assertEqual((s.folder / "original.zip").read_bytes(), zipped)      # what was opened never changes
        self.assertEqual(workspace.get(s.id).export(4)[0], "SARC0004_edited.zip")

    def test_undo_and_start_over(self):
        s = workspace.open_file("x.zip", made_up.decrypted_zip())
        s.apply(bank_max)
        s.apply(lambda j: (edits.apply_line(j, "fill"), []))
        self.assertEqual(len(workspace.get(s.id).changes), 2)
        s.undo()
        self.assertEqual(len(s.changes), 1)
        s.start_over()
        self.assertEqual((s.changes, s.can_undo()), ([], False))
        self.assertEqual(s.path.read_bytes(), made_up.raw())
        with self.assertRaises(workspace.SaveError):
            s.undo()

    def test_nothing_changed_is_not_a_change(self):
        s = workspace.open_demo()
        self.assertIsNone(s.apply(lambda j: ("nothing", [])))
        self.assertEqual(s.changes, [])

    def test_an_edit_that_breaks_the_save_is_refused(self):
        def breaks(j):
            items = raw_column(field(j.block(0xD3F59A5E).payload, "Inventories")[1], "Items")
            items.append(items[0])
            j.block(0xD3F59A5E).touch()
            return "break it", []
        s = workspace.open_demo()
        with self.assertRaisesRegex(workspace.SaveError, "Not done"):
            s.apply(breaks)
        self.assertEqual((s.path.read_bytes(), s.changes), (made_up.raw(), []))

    def test_several_slots_ask_which(self):
        z = made_up.decrypted_zip(2, 13)
        with self.assertRaises(workspace.ChooseSlot) as e:
            workspace.open_file("both.zip", z)
        self.assertEqual([s.sarc for s in e.exception.slots], ["SARC0002", "SARC0013"])
        self.assertEqual(workspace.recent(), [])
        s = workspace.open_file("both.zip", z, "SARC0002")
        self.assertEqual(s.number, 2)
        self.assertEqual(list(package.read_zip(s.export()[1])), sorted(n for n in package.read_zip(z) if "0002" in n))

    def test_a_bare_save_file(self):
        s = workspace.open_file("SARC0005", made_up.raw())
        s.apply(bank_max)
        name, data = s.export()
        self.assertEqual((s.number, name), (5, "SARC0005"))
        self.assertEqual(data, s.path.read_bytes())

    def test_wrong_files_say_what_to_do(self):
        for data, words in ((b"", "isn't a decrypted"), (b"hello", "isn't a decrypted"), (made_up.image(), "still encrypted"),
                            (made_up.zip_of({"sdimg_SAVEDATASARC0003": made_up.image()}), "still encrypted"),
                            (made_up.raw()[:4000], "damaged"), (b"PK\x03\x04", "can't be read")):
            with self.assertRaisesRegex(workspace.SaveError, words):
                workspace.open_file("x", data)
        self.assertEqual(workspace.recent(), [])

    def test_the_example_stays_here(self):
        s = workspace.open_demo()
        with self.assertRaises(workspace.SaveError):
            s.export()

    def test_the_list_and_forgetting(self):
        a, b = workspace.open_demo(), workspace.open_file("SARC0005", made_up.raw())
        a.apply(bank_max)
        self.assertEqual({s.id for s in workspace.recent()}, {a.id, b.id})
        workspace.forget(a.id)
        self.assertEqual([s.id for s in workspace.recent()], [b.id])
        self.assertFalse(a.folder.exists())

    def test_ids_cannot_leave_the_folder(self):
        for bad in ("../x", "..", "", "a/b", "C:\\x", "%2e%2e", ".hidden"):
            for f in (workspace.get, workspace.forget):
                with self.assertRaises(workspace.SaveError):
                    f(bad)


if __name__ == "__main__":
    unittest.main()
