"""What holds for every save the game wrote, on the saves in samples/."""

import unittest
from pathlib import Path

from leonida_forge import health, inventory, itemedit, limits, money, moneyedit, rawjson, stats, vehicles, wardrobe, weapons
from leonida_forge.joaat import key_of
from leonida_forge.jsav import Jsav
from leonida_forge.web import actions, views

from real import SAMPLES, load

ZOMBIX = 0x2D06662E


@unittest.skipUnless(SAMPLES, "no save in samples/")
class SampleTest(unittest.TestCase):
    def each(self):
        for path in SAMPLES:
            with self.subTest(save=Path(path).name):
                yield Path(path).read_bytes()

    def test_rebuilds_byte_for_byte(self):
        for raw in self.each():
            s = Jsav.parse(raw)
            self.assertEqual(s.build(), raw)
            for b in s.blocks:
                self.assertEqual(rawjson.dumps(b.tree), b.raw, key_of(b.hash))
            self.assertFalse([f for f in health.check(s, raw) if f.severity == "error"])

    def test_what_a_story_save_holds(self):
        for raw in self.each():
            s = Jsav.parse(raw)
            self.assertLessEqual({"Lucia", "Jason"}, {r.owner for r in inventory.rows(s)})
            self.assertGreater(len(stats.all_stats(s)), 20000)
            bank = [a for a in money.accounts(s) if a.kind == "bank (BuckMe)"][0]
            for box in bank.boxes.values():
                self.assertEqual(box.spendable, box.rows[0])
            for w in wardrobe.read(s):
                kinds = [wardrobe.slot_kind(g.slot) for g in w.worn]
                self.assertTrue(kinds)
                self.assertEqual(len(kinds), len(set(kinds)))                   # one garment in each place
            for g in weapons.guns(s):
                for parts in g.slots().values():
                    self.assertLessEqual(sum(p.equipped for p in parts), 1)     # one part fitted in each slot
            for rec in vehicles.records(s).values():
                self.assertTrue(rec.crc_ok)
                self.assertIsNotNone(rec.plate())

    def test_one_item_changes_one_byte(self):
        for raw in self.each():
            s = Jsav.parse(raw)
            found = itemedit.candidates(s, "Jason", {ZOMBIX})
            if not found:
                continue
            r = itemedit.pick_row(found)
            with self.assertRaises(itemedit.ItemEditError):
                itemedit.set_quantity(s, r, limits.for_item(ZOMBIX).most + 1)
            itemedit.set_quantity(s, r, 1 if r.quantity != 1 else 2)
            self.assertEqual(sum(a != b for a, b in zip(raw, s.build())), 1)

    def test_clearing_money_the_game_wont_spend(self):
        for raw in self.each():
            s = Jsav.parse(raw)
            moneyedit.set_bank(s, 1000, clear_stacks=True)
            b = moneyedit.find_bank(Jsav.parse(s.build()))
            self.assertEqual((b.stacks, b.spendable), (0, 1000))

    def test_every_quick_edit(self):
        for raw in self.each():
            before = Jsav.parse(raw)
            s = Jsav.parse(raw)
            for r in views.quick(before)["rows"]:
                actions.run(s, r["action"], r["args"])
            s = Jsav.parse(s.build())
            self.assertEqual(health.new_errors(before, s), [])
            left = {r["title"]: r["left"] for r in views.quick(s)["rows"]}
            self.assertEqual(set(left.values()), {0}, left)


if __name__ == "__main__":
    unittest.main()
