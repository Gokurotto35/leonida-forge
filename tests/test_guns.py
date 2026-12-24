"""Adding guns, finishes and attachments, and fitting owned ones."""

import unittest

import made_up
from leonida_forge import armory, rows, unlock, weapons


def history(s, who):
    inv = armory._ctx(s, who)[1]
    return [int(e.get("$data"), 16) for e in inv.get(armory.K_HISTORY)]


class AddGunTest(unittest.TestCase):
    def test_stored_with_its_kit_and_parts(self):
        s = made_up.save()
        gun = armory.find_gun("Girardi Super400")
        log = armory.add_gun(s, "jason", gun)
        self.assertEqual(log["parts"], 9)
        t = made_up.again(s)
        self.assertIn(gun, armory.owned_guns(t, "jason"))
        self.assertIn(gun, history(t, "jason"))
        self.assertEqual(history(t, "jason"), sorted(history(t, "jason")))
        self.assertEqual(made_up.errors(t), [])
        with self.assertRaises(armory.ArmoryError):
            armory.add_gun(t, "jason", gun)                             # never twice

    def test_a_loaned_gun_is_left_alone(self):
        s = made_up.save()
        gun = armory.find_gun("Girardi Super400")
        i, _, weap, _, _ = armory._ctx(s, "jason")
        like = weap[0]
        rows.insert_row(s, i, armory.WEAPONS, gun, 0xB0D77466, like["parent"], rows.GuidCounter(s).next(), 1, False,
                        {k: 0 for k in (armory.DAMAGE, armory.ATTACH, armory.X73, armory.LOCATIONS, armory.SOURCES)}
                        | {k: True for k in (armory.FAVOURITE, armory.X08, armory.X59)})
        self.assertNotIn(gun, armory.owned_guns(s, "jason"))
        self.assertIn(gun, armory.held_guns(s, "jason"))
        with self.assertRaises(armory.ArmoryError):
            armory.add_gun(s, "jason", gun)

    def test_one_without_a_sure_recipe_needs_a_yes(self):
        s = made_up.save()
        gun = armory.find_gun("Arras Bullhead")
        self.assertFalse(armory.recipes()[gun].trusted)
        with self.assertRaises(armory.ArmoryError):
            armory.add_gun(s, "lucia", gun)
        armory.add_gun(s, "lucia", gun, experimental=True)
        self.assertEqual(made_up.errors(made_up.again(s)), [])

    def test_a_thrown_weapon_is_carried_with_ammo(self):
        s = made_up.save()
        gun = armory.find_gun("Molotov")
        log = armory.add_gun(s, "lucia", gun)
        self.assertEqual((log["where"], log["ammo"]), ("the weapon wheel", 5))
        t = made_up.again(s)
        row = [r for r in armory._ctx(t, "lucia")[2] if r["item"] == gun][0]
        self.assertEqual(row["slot"], armory.S_UNOWNED)
        self.assertNotIn(gun, history(t, "lucia"))                      # the game leaves thrown weapons out of it


class FinishTest(unittest.TestCase):
    def in_use(self, s, who, gun):
        _, _, _, main, pg = armory._ctx(s, who)
        return [r["item"] for r in armory._children(main, pg, armory.owned_guns(s, who)[gun]["guid"]) if r["eq"]]

    def test_a_new_finish_is_unlocked_and_put_on(self):
        s = made_up.save()
        gun = armory.find_gun("Duke 1922")
        kit = [h for h, e in armory.kits_of(gun) if not e.get("b") and h not in armory.reward_kits()][0]
        log = armory.add_kit(s, "lucia", gun, kit)
        self.assertTrue(log["unlock_15"] and log["equipped"])
        t = made_up.again(s)
        self.assertEqual(self.in_use(t, "lucia", gun), [kit])
        self.assertEqual(made_up.errors(t), [])

    def test_switching_back(self):
        s = made_up.save()
        gun = armory.find_gun("Duke 1922")
        standard, other = [h for h, e in armory.kits_of(gun) if e.get("b")][0], [h for h, e in armory.kits_of(gun) if not e.get("b")][0]
        armory.add_kit(s, "lucia", gun, other)
        weapons.switch_kit(s, "Lucia", "0x%08x" % gun, "0x%08x" % standard)
        self.assertEqual(self.in_use(made_up.again(s), "lucia", gun), [standard])

    def test_a_reward_finish_brings_its_award(self):
        s = made_up.save()
        kit = 0x555E2464                                                # the Little Friend, for the Wortham W-10
        award = armory.reward_kits()[kit]
        log = armory.add_kit(s, "jason", award["gun"], kit)
        self.assertTrue(log["reward"] and log["equipped"] and log["unlock_15"])
        inv = armory._ctx(made_up.again(s), "jason")[1]
        ids = [int(x) & 0xFFFFFFFF for x in inv.get(armory.K_AWARDS).get(armory.K_AWARD_IDS).get("$data")]
        self.assertIn(award["award"], ids)


class AttachmentTest(unittest.TestCase):
    def test_all_of_them_then_fit_one(self):
        s = made_up.save()
        n = len(unlock.missing_gun_parts(s, "lucia"))
        self.assertEqual(len(unlock.unlock_gun_parts(s, "lucia")), n)
        self.assertEqual(unlock.missing_gun_parts(s, "lucia"), [])
        t = made_up.again(s)
        self.assertEqual(made_up.errors(t), [])
        for g in weapons.guns(t, "Lucia"):
            for slot, parts in g.slots().items():
                self.assertLessEqual(sum(p.equipped for p in parts), 1)         # added, not fitted
        gun = [g for g in weapons.guns(t, "Lucia") if any(len(p) > 1 for p in g.slots().values())][0]
        slot, parts = [(sl, ps) for sl, ps in gun.slots().items() if len(ps) > 1][0]
        want = [p for p in parts if not p.equipped][0]
        weapons.fit_part(t, "Lucia", "0x%08x" % gun.node.item, "%s:0x%08x" % (weapons.slot_label(slot, parts), want.item))
        after = [g for g in weapons.guns(made_up.again(t), "Lucia") if g.node.guid == gun.node.guid][0]
        self.assertEqual([p.item for p in after.slots()[slot] if p.equipped], [want.item])


if __name__ == "__main__":
    unittest.main()
