"""Guns and kits (armory.py) on the owner's saves: experiment slots 8 -> 9 (Jason bought the W-10's standard kit) and the
main save build."""

import unittest
from collections import Counter

from leonida_forge import armory, health, rows
from leonida_forge.jsav import Jsav
from leonida_forge.tables import column, field

from real import MAIN, experiment, load

S8, S9 = experiment(8), experiment(9)



def _shape(s, who):
    i = rows.inventory_index(s, who)
    pg = column(field(s.block(0xD3F59A5E).payload, "Inventories")[i], "ParentGuids")
    main = rows.rows_of(s, i, 1)
    by = {r["guid"]: r for r in main + rows.rows_of(s, i, 3)}
    par = lambda r: (by.get(pg[r["parent"]] & rows.M64) or {}).get("item")
    return Counter((r["item"], r["slot"], r["eq"], par(r)) for r in main)   # quantities left out: ammo changes in play


@unittest.skipUnless(S8 and S9 and MAIN, "needs experiment saves and LEONIDA_MAIN")
class ArmoryTest(unittest.TestCase):
    def test_standard_kit_is_the_games_purchase(self):
        s8 = load(S8)
        armory.add_kit(s8, "jason", armory.find_gun("Wortham W-10"), 0xD01BFE8C)
        self.assertEqual(_shape(Jsav.parse(s8.build()), "jason"), _shape(load(S9), "jason"))

    def test_add_gun(self):
        s = load(MAIN)
        g = armory.find_gun("Girardi Super400")
        log = armory.add_gun(s, "jason", g)
        self.assertEqual(log["parts"], 9)
        s2 = Jsav.parse(s.build())
        i, inv, weap, main, pg = armory._ctx(s2, "jason")
        hist = [int(e.get("$data"), 16) for e in inv.get(armory.K_HISTORY)]
        self.assertIn(g, hist)
        self.assertEqual(hist, sorted(hist))
        self.assertIn(g, armory.owned_guns(s2, "jason"))
        self.assertFalse([f for f in health.check(s2) if f.severity == "error"])
        with self.assertRaises(armory.ArmoryError):
            armory.add_gun(s2, "jason", g)                       # never twice

    def test_finish_gets_state_15(self):
        s = load(MAIN)
        g = armory.find_gun("Duke 1922")
        kit = [h for h, e in armory.kits_of(g) if not e.get("b")][0]
        log = armory.add_kit(s, "jason", g, kit)
        self.assertTrue(log["unlock_15"])
        self.assertTrue(log["equipped"])
        i, inv, weap, main, pg = armory._ctx(s, "jason")
        kits = [r for r in armory._children(main, pg, armory.owned_guns(s, "jason")[g]["guid"])]
        self.assertEqual(sum(r["eq"] for r in kits), 1)          # one kit in use

    def test_untrusted_and_thrown_refused(self):
        s = load(MAIN)
        rec = armory.recipes()
        spear = armory.find_gun("Arras Bullhead")
        self.assertFalse(rec[spear].trusted)
        if spear not in armory.owned_guns(s, "lucia"):
            with self.assertRaises(armory.ArmoryError):
                armory.add_gun(s, "lucia", spear)

    def test_thrown_is_carried_with_ammo(self):
        s = load(MAIN)
        g = armory.find_gun("Molotov")
        log = armory.add_gun(s, "lucia", g)
        self.assertEqual(log["where"], "the weapon wheel")
        self.assertEqual(log["ammo"], 5)
        i, inv, weap, main, pg = armory._ctx(Jsav.parse(s.build()), "lucia")
        row = [r for r in weap if r["item"] == g][0]
        self.assertEqual(row["slot"], armory.S_UNOWNED)
        hist = [int(e.get("$data"), 16) for e in inv.get(armory.K_HISTORY)]
        self.assertNotIn(g, hist)                                     # the game leaves thrown weapons out


class RewardAndUnlockTest(unittest.TestCase):
    @unittest.skipUnless(MAIN, "needs LEONIDA_MAIN")
    def test_reward_kit_equipped_with_award(self):
        s = load(MAIN)
        kit = 0xB45B016E                                    # Lyle's H&L .38, PS5-tested equipped
        gun = armory.reward_kits()[kit]["gun"]
        if gun not in armory.owned_guns(s, "jason"):
            self.skipTest("Jason has no H&L .38")
        log = armory.add_kit(s, "jason", gun, kit)
        self.assertTrue(log["reward"] and log["equipped"] and log["unlock_15"])
        i, inv, weap, main, pg = armory._ctx(s, "jason")
        ids = [int(x) & 0xFFFFFFFF for x in inv.get(armory.K_AWARDS).get(armory.K_AWARD_IDS).get("$data")]
        self.assertIn(armory.reward_kits()[kit]["award"], ids)
        kits = [r for r in armory._children(main, pg, armory.owned_guns(s, "jason")[gun]["guid"])]
        self.assertEqual([r["item"] for r in kits if r["eq"]], [kit])

    @unittest.skipUnless(MAIN, "needs LEONIDA_MAIN")
    def test_given_garments_are_never_left_hidden(self):
        from leonida_forge import unlock
        s = load(MAIN)
        unlock.unlock_all_garments(s, "lucia")
        self.assertEqual(unlock.fix_unlock_states(s), {"garments": 0, "variants": 0})   # already done by the give


if __name__ == "__main__":
    unittest.main()
