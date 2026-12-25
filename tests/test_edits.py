"""Money, items, stats, the clock and lists of edits."""

import unittest
from unittest import mock

import made_up
from leonida_forge import demo, edits, health, itemedit, limits, money, moneyedit, stats, world
from leonida_forge.jsav import Jsav


class MoneyTest(unittest.TestCase):
    def test_filling_the_bank_moves_every_figure_with_it(self):
        s = made_up.save()
        bank = moneyedit.find_bank(s)
        report = moneyedit.set_bank(s, bank.most)
        t = made_up.again(s)
        self.assertEqual(moneyedit.find_bank(t).spendable, bank.most)
        _, newest = moneyedit._ledger_newest(t)                       # BuckMe shows the ledger's figure
        self.assertEqual(int(newest.get(moneyedit.K_BALANCE)), report.new_shown)
        self.assertIn(bank.most, [int(x.value) for x in stats.all_stats(t) if x.base == moneyedit.STAT_BANK])
        self.assertEqual(made_up.errors(t), [])

    def test_more_than_the_account_holds_is_refused(self):
        s = made_up.save()
        with self.assertRaises(moneyedit.MoneyEditError):
            moneyedit.set_bank(s, moneyedit.find_bank(s).most + 1)

    def test_savings_are_left_alone(self):
        s = made_up.save()
        savings = [a.spendable for a in money.accounts(s) if a.kind == "savings"]
        moneyedit.set_bank(s, 1000)
        self.assertEqual([a.spendable for a in money.accounts(made_up.again(s)) if a.kind == "savings"], savings)


class ItemTest(unittest.TestCase):
    def test_quantity_changes_one_row(self):
        s = made_up.save()
        row = itemedit.carried(s, "Lucia")[0]
        itemedit.set_quantity(s, row, 1 if row.quantity != 1 else 2)
        old = {(r.owner, r.collection, r.row): r.quantity for r in itemedit.rows(made_up.save())}
        new = {(r.owner, r.collection, r.row): r.quantity for r in itemedit.rows(made_up.again(s))}
        self.assertEqual([k for k in old if old[k] != new[k]], [("Lucia", "items", row.row)])

    def test_zero_and_too_many_are_refused(self):
        s = made_up.save()
        row = itemedit.carried(s, "Lucia")[0]
        for n in (0, limits.for_item(row.item).most + 1):
            with self.assertRaises(itemedit.ItemEditError):
                itemedit.set_quantity(s, row, n)

    def test_filling_twice_does_nothing_the_second_time(self):
        s = made_up.save()
        self.assertTrue(itemedit.fill(s))
        t = made_up.again(s)
        for r in itemedit.carried(t):
            self.assertEqual(int(r.quantity), limits.for_item(r.item).most)
        self.assertEqual(itemedit.fill(t), [])


class LimitsTest(unittest.TestCase):
    def test_what_a_ps5_kept(self):
        """Save Garage 1.69.0 wrote 99 of each and 9,999 rounds, and read back what a PS5 made of it."""
        kept = {"Driip Vape": 3, "Joint": 3, "Vitality Manifestick": 10, "Pure Manifestick": 10, "Coke Baggie": 5,
                "RPG ammo": 5, "Speargun ammo": 10, "Flare gun ammo": 6, "Grenade launcher ammo": 12, "Coil Shocker charge": 12}
        self.assertEqual({x.label: x.most for x in limits.all_limits() if x.label in kept}, kept)

    def test_every_item_is_listed_once(self):
        self.assertEqual(len(limits.BY_ITEM), len(limits.all_limits()))

    def test_an_item_nobody_knows_the_internal_name_of(self):
        self.assertEqual(itemedit.find_item("Coke Baggie"), {0x86C4F67D})
        self.assertEqual(itemedit.find_item(""), set())
        with mock.patch.dict(demo.CARRIED, {"jason": (("Coke Baggie", 1), ("Driip Vape", 3), ("Joint", 2))}):
            s = Jsav.parse(demo.build().build())
        self.assertEqual({(c.limit.label, c.old, c.new) for c in itemedit.fill(s, "Jason")}, {("Coke Baggie", 1, 5), ("Joint", 2, 3)})
        self.assertEqual([f.text for f in health.check(made_up.again(s)) if f.area == "limits"], [])


class ListOfEditsTest(unittest.TestCase):
    def test_a_bad_line_is_named(self):
        with self.assertRaises(edits.EditError) as e:
            edits.apply(made_up.save(), "# a comment\n\nbank max\nfrobnicate 3\n")
        self.assertEqual(e.exception.line_no, 4)

    def test_clock_and_position(self):
        s = made_up.save()
        self.assertEqual(len(edits.apply(s, "clock 9:30\nposition 10 -20.5 3")), 2)
        self.assertEqual(world.position(made_up.again(s)), (10.0, -20.5, 3.0))
        for bad in ("clock 24:00", "position 99999 0 0"):
            with self.assertRaises(edits.EditError):
                edits.apply(made_up.save(), bad)

    def test_a_stat_round_trips(self):
        s = made_up.save()
        first = [x for x in stats.all_stats(s) if x.table == "Int64Data" or x.table == "IntData"][0]
        stats.set_value(s, first, 7)
        self.assertEqual([x.value for x in stats.all_stats(made_up.again(s)) if (x.table, x.row) == (first.table, first.row)], [7])


if __name__ == "__main__":
    unittest.main()
