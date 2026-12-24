"""The health check, and undoing an edit."""

import os
import tempfile
import unittest

import made_up
from leonida_forge import edits, health, history
from leonida_forge.jsav import Jsav
from leonida_forge.tables import field, raw_column


def read(path):
    with open(path, "rb") as f:
        return f.read()


def damage(s):
    inv = field(s.block(0xD3F59A5E).payload, "Inventories")[1]
    items = raw_column(inv, "Items")
    items.append(items[0])                                      # one row listed twice
    s.block(0xD3F59A5E).touch()
    return s


class HealthTest(unittest.TestCase):
    def test_the_example_save_is_clean(self):
        self.assertEqual([f.severity for f in health.check(made_up.save())], ["info"])

    def test_damage_is_found(self):
        self.assertTrue([f for f in health.check(damage(made_up.save())) if f.severity == "error" and f.area == "items"])

    def test_only_new_damage_counts_against_an_edit(self):
        self.assertTrue(health.new_errors(made_up.save(), damage(made_up.save())))
        self.assertEqual(health.new_errors(damage(made_up.save()), damage(made_up.save())), [])


class HistoryTest(unittest.TestCase):
    def test_two_writes_two_undos_give_the_original(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "S")
            with open(path, "wb") as f:
                f.write(made_up.raw())
            for line in ("bank max", "fill"):
                s = Jsav.parse(read(path))
                edits.apply(s, line)
                history.write(path, s.build(), line)
            self.assertNotEqual(read(path), made_up.raw())
            history.undo(path)
            history.undo(path)
            self.assertEqual(read(path), made_up.raw())
            with self.assertRaises(FileNotFoundError):
                history.undo(path)


if __name__ == "__main__":
    unittest.main()
