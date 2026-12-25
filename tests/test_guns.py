"""Adding guns, finishes and attachments, and fitting owned ones."""

import unittest
from unittest import mock

import made_up
from leonida_forge import armory, gamedata, health, repair, rows, unlock, weapons
from leonida_forge.web import actions, views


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


    def test_no_more_finishes_than_the_game_keeps(self):
        s = made_up.save()
        gun = armory.find_gun("Fairview Kalinga .50")                    # it has four, and a player's game crashed with all of them
        armory.add_gun(s, "lucia", gun, experimental=True)
        new = [h for h, _ in armory.kits_of(gun) if h not in {r["item"] for r in armory.finishes_on(s, "lucia", gun)}]
        for kit in new[:2]:
            armory.add_kit(s, "lucia", gun, kit)
        self.assertEqual(len(armory.finishes_on(s, "lucia", gun)), 3)
        with self.assertRaisesRegex(armory.ArmoryError, "never keeps more than 3"):
            armory.add_kit(s, "lucia", gun, new[2])

        # an older version did add them all
        with mock.patch.object(armory, "_room_for_a_finish", lambda *_: None):
            armory.add_kit(s, "lucia", gun, new[2])
        s = made_up.again(s)
        self.assertTrue(any("1 gun has more finishes than the game keeps" in f.text for f in health.check(s)))
        row = views.quick(s)["rows"][0]
        self.assertEqual((row["action"], row["title"]), ("fix_guns", "Take extra finishes off their guns"))
        self.assertEqual(actions.run(s, "fix_guns", {}).what, "Took 1 finish off their guns")
        s = made_up.again(s)
        self.assertEqual({r["item"]: r["eq"] for r in armory.finishes_on(s, "lucia", gun) if r["item"] in new}, {new[0]: False, new[2]: True})
        aw = armory._ctx(s, "lucia")[1].get(armory.K_AWARDS)                          # all three are rewards: its award went with it
        ids = {int(x) & 0xFFFFFFFF for x in aw.get(armory.K_AWARD_IDS).get("$data")}
        self.assertEqual([armory.reward_kits()[k]["award"] in ids for k in new], [True, False, True])
        self.assertEqual(len(ids), len(aw.get(armory.K_AWARD_COUNTS).get("$data")))
        b = s.build()
        repair._lower_marks(s, {new[1]})
        self.assertEqual(s.build(), b)                                                # and it isn't marked owned any more
        self.assertEqual(made_up.errors(s), [])
        self.assertEqual(repair.overloaded(s, "lucia"), [])


def pile_on(s, who):
    """What "own every attachment" did before 1.0.2: every part that fits, none of them fitted."""
    db, guids = gamedata.item_db(), rows.GuidCounter(s)
    i, _, _, main, pg = armory._ctx(s, who)
    for gun, row in armory.owned_guns(s, who).items():
        for kit in [k for k in armory._children(main, pg, row["guid"]) if (db.get(k["item"]) or {}).get("b")]:
            have = {r["item"] for r in armory._children(main, pg, kit["guid"])}
            parent = [n for n, g in enumerate(pg) if g & rows.M64 == kit["guid"]][0]
            rows.insert_rows(s, i, 1, parent, [rows.NewRow(h, unlock.part_slot(e, gun), guids.next()) for h, e in sorted(db.items())
                                               if e.get("k") == "attachment" and "%08x" % gun in (e.get("g") or ()) and h not in have])


class AttachmentTest(unittest.TestCase):
    def as_the_game_keeps_them(self, s, who):
        _, _, _, main, pg = armory._ctx(s, who)
        for gun, row in armory.owned_guns(s, who).items():
            for kit in armory._children(main, pg, row["guid"]):
                parts, slots = armory._children(main, pg, kit["guid"]), {}
                for r in parts:
                    slots.setdefault(r["slot"], []).append(r["eq"])
                self.assertLessEqual(len(parts), 34, armory.label(gun))
                for fitted in slots.values():
                    self.assertLessEqual(len(fitted), 5, armory.label(gun))
                    self.assertEqual(sum(fitted), 1, armory.label(gun))

    def test_within_what_the_game_keeps_on_a_gun(self):
        s = made_up.save()
        for who in ("lucia", "jason"):
            n = sum(map(len, unlock.missing_gun_parts(s, who).values()))
            self.assertTrue(n)
            self.assertEqual(len(unlock.unlock_gun_parts(s, who)), n)
            self.assertEqual(unlock.missing_gun_parts(s, who), {})
        t = made_up.again(s)
        self.assertEqual(made_up.errors(t), [])
        for who in ("lucia", "jason"):
            self.as_the_game_keeps_them(t, who)
            self.assertEqual(repair.crowded_guns(t, who), [])

    def test_a_save_the_old_button_filled_is_put_right(self):
        s = made_up.save()
        for who in ("lucia", "jason"):
            pile_on(s, who)
        for who in ("lucia", "jason"):
            self.assertTrue(repair.overloaded(s, who))
            on = {r["guid"] for r in armory._ctx(s, who)[3] if r["eq"]}
            _, off, _ = repair.thin_out_guns(s, who)
            self.assertTrue(off)
            self.assertLessEqual(on, {r["guid"] for r in armory._ctx(s, who)[3] if r["eq"]})    # what was fitted stays fitted
        t = made_up.again(s)
        self.assertEqual(made_up.errors(t), [])
        for who in ("lucia", "jason"):
            self.as_the_game_keeps_them(t, who)
            self.assertEqual(repair.overloaded(t, who), [])

    def test_a_part_that_sits_elsewhere_on_one_gun(self):
        h, e = next((h, e) for h, e in gamedata.item_db().items() if e.get("gs"))
        gun, slot = next(iter(e["gs"].items()))
        self.assertEqual(unlock.part_slot(e, int(gun, 16)), int(slot, 16))
        self.assertEqual(unlock.part_slot(e, next(int(g, 16) for g in e["g"] if g not in e["gs"])), int(e["s"], 16))

    def test_all_of_them_then_fit_one(self):
        s = made_up.save()
        unlock.unlock_gun_parts(s, "lucia")
        t = made_up.again(s)
        gun = [g for g in weapons.guns(t, "Lucia") if any(len(p) > 1 for p in g.slots().values())][0]
        slot, parts = [(sl, ps) for sl, ps in gun.slots().items() if len(ps) > 1][0]
        want = [p for p in parts if not p.equipped][0]
        weapons.fit_part(t, "Lucia", "0x%08x" % gun.node.item, "%s:0x%08x" % (weapons.slot_label(slot, parts), want.item))
        after = [g for g in weapons.guns(made_up.again(t), "Lucia") if g.node.guid == gun.node.guid][0]
        self.assertEqual([p.item for p in after.slots()[slot] if p.equipped], [want.item])


if __name__ == "__main__":
    unittest.main()
