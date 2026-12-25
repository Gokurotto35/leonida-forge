"""What missions still have to give stays theirs: owning it early got players stuck."""

import unittest
from unittest import mock

import made_up
from leonida_forge import armory, demo, gamedata, health, outfits, repair, rows, story, unlock
from leonida_forge.jsav import Jsav
from leonida_forge.web import actions, views

BIRD = next(m for m in story.MISSIONS if m.title == "Bird in the Hand")
GEAR_UP = next(m for m in story.MISSIONS if m.title == "Gear Up")
WHO = ("lucia", "jason")


def save_without(*missions: story.Mission) -> Jsav:
    """The example save, with these missions still ahead."""
    gone = {r for m in missions for r in m.done}
    with mock.patch.object(demo, "FINISHED", tuple(r for r in demo.FINISHED if r not in gone)):
        return Jsav.parse(demo.build().build())


class ClothesTest(unittest.TestCase):
    def test_every_mission_with_clothes_is_known(self):
        for m in story.MISSIONS:
            self.assertEqual(bool(m.guns), not any(story.garments(m.own + m.before, w) for w in WHO), m.title)
        self.assertEqual({w: len(story.garments(BIRD.own + BIRD.before, w)) for w in WHO}, {"lucia": 16, "jason": 13})

    def test_nothing_is_held_back_when_all_are_done(self):
        s = made_up.save()
        for who in WHO:
            self.assertEqual(story.held_back(s, who), {})
        self.assertEqual(story.shopping_ahead(s), [])

    def test_a_missions_clothes_wait_until_it_is_done(self):
        s = save_without(BIRD)
        for who in WHO:
            hers = story.garments(BIRD.own + BIRD.before, who)
            self.assertEqual(set(story.held_back(s, who)), hers)
            unlock.unlock_all_garments(s, who, True, True)
            self.assertFalse(unlock.owned(s, who) & hers)
            self.assertFalse(set(unlock.missing_garments(s, who, True, True)) & hers)
            with self.assertRaisesRegex(unlock.UnlockError, "Bird in the Hand"):
                unlock.give_garments(s, who, [min(hers)])
        self.assertIn("Bird in the Hand still has to give 29 garments", next(
            r["detail"] for r in views.quick(save_without(BIRD))["rows"] if r["action"] == "clothes_all"))

    def test_owning_everything_waits_for_the_shopping_missions(self):
        s = save_without(*story.CLOTHES_SHOPPING)
        self.assertEqual(unlock.all_garments(s, "lucia", True, True), [])
        self.assertTrue(unlock.missing_garments(s, "lucia", True, True))                  # one at a time is up to you
        with self.assertRaisesRegex(unlock.UnlockError, "Afternoon Delight and Watch It"):
            actions.run(s, "clothes_all", {"who": "both"})
        row = next(r for r in views.quick(s)["rows"] if r["action"] == "clothes_all")
        self.assertTrue(row["left"] and row["wait"])
        self.assertIn("Finish Afternoon Delight and Watch It first", row["detail"])

    def test_a_save_that_does_not_say_is_treated_as_the_start_of_the_story(self):
        s = made_up.save()
        for e in s.script:
            if e.hash == story.COMPLETION:
                e.tree.get(story.PATH[0]).get(story.PATH[1]).get(story.PATH[2]).get(story.PATH[3])[:] = ["?"]
        self.assertIsNone(story.finished(s))
        self.assertEqual(story.shopping_ahead(s), ["Afternoon Delight", "Watch It"])
        self.assertEqual(set(story.held_back(s, "jason").values()), {m.title for m in story.MISSIONS})


class GearUpTest(unittest.TestCase):
    def test_jason_gets_no_longarm_before_it(self):
        s = save_without(GEAR_UP)
        self.assertFalse(set(actions.confirmed_guns(s, "jason")) & set(GEAR_UP.guns))
        self.assertTrue(set(actions.confirmed_guns(s, "lucia")) & set(GEAR_UP.guns))      # it's Jason's mission
        self.assertTrue(set(actions.confirmed_guns(made_up.save(), "jason")) & set(GEAR_UP.guns))
        gun = next(iter(set(GEAR_UP.guns) - armory.held_guns(s, "jason")))
        with self.assertRaisesRegex(armory.ArmoryError, "Gear Up"):
            armory.add_gun(s, "jason", gun)
        offered = {int(g["gun"], 16) for g in views.guns(s)["who"]["jason"]["add"]}
        self.assertFalse(offered & set(GEAR_UP.guns))


class TakeBackTest(unittest.TestCase):
    def test_clothes_given_too_early_come_out_again(self):
        s = save_without(BIRD)
        before = s.build()
        for who in WHO:
            unlock.give_garments(s, who, sorted(story.garments(BIRD.own, who)), anyway=True)
        s = made_up.again(s)
        self.assertTrue(any(f.area == "story" and f.severity == "warn" for f in health.check(s)))
        row = views.quick(s)["rows"][0]
        self.assertEqual((row["action"], row["left"]), ("fix_clothes", 5))
        done = actions.run(s, "fix_clothes", {})
        self.assertEqual(done.what, "Took back 5 garments")
        self.assertEqual(s.build().rstrip(b"\0"), before.rstrip(b"\0"))   # rows and "handed out" marks, exactly as they were
        self.assertNotIn("fix_clothes", {r["action"] for r in views.quick(s)["rows"]})

    def test_one_that_is_worn_stays(self):
        s = save_without(BIRD)
        h = min(story.garments(BIRD.own, "lucia"))
        unlock.give_garments(s, "lucia", [h], anyway=True)
        i = rows.inventory_index(s, "lucia")
        r = next(r for r in rows.rows_of(s, i, 4) if r["item"] == h)
        for key, val in rows._list(s, i, 4):
            if key == rows.field_key("EquippedFlags"):
                (val.get("$data") if hasattr(val, "get") else val)[r["row"]] = True
        self.assertEqual(repair.clothes_back(s, "lucia"), {})

    def test_a_finished_mission_is_left_alone(self):
        s = made_up.save()
        unlock.give_garments(s, "lucia", sorted(story.garments(BIRD.own, "lucia")))
        self.assertEqual(repair.take_back_clothes(s, "lucia"), {})

    def test_the_stores_get_their_clothes_back(self):
        """After "own every garment" the missions that send you to buy clothes had nothing left to buy."""
        s = save_without(*story.CLOTHES_SHOPPING)
        for who in WHO:
            unlock.unlock_all_garments(s, who, True, True, anyway=True)
        keep = [next(h for h in unlock.all_garments(save_without(), "lucia", False) if h in unlock.owned(s, "lucia"))]
        outfits.build(s, "lucia", keep)                                    # one of them is in a saved outfit now
        s = made_up.again(s)
        self.assertEqual(sum("from the stores" in f.text for f in health.check(s)), 1)
        row = views.quick(s)["rows"][0]
        self.assertEqual(row["action"], "fix_clothes")
        self.assertIn("Afternoon Delight and Watch It send you to buy some", row["detail"])
        actions.run(s, "fix_clothes", {})
        s, db = made_up.again(s), gamedata.item_db()
        for who in WHO:                                                    # what's worn stays too, and what the story gave
            left = rows.rows_of(s, rows.inventory_index(s, who), 4)
            self.assertTrue(any(r["eq"] for r in left))
            loose = {r["item"] for r in left if not r["eq"] and "story" not in db.get(r["item"], {"tg": ["story"]})["tg"]}
            self.assertEqual(loose, set(keep) if who == "lucia" else set())
        self.assertEqual(made_up.errors(s), [])
        self.assertNotIn("fix_clothes", {r["action"] for r in views.quick(s)["rows"]})
        self.assertEqual({w: repair.clothes_back(made_up.save(), w) for w in WHO}, {w: {} for w in WHO})

    def test_the_shop_gets_its_longarms_back(self):
        """After "own every gun" Gear Up had nothing left to sell Jason."""
        s = save_without(GEAR_UP)
        before = armory.owned_guns(s, "jason")
        with mock.patch.object(story, "held_back", lambda *_: {}):          # as before 1.0.2
            guns = actions.confirmed_guns(s, "jason")
            for g in guns:
                armory.add_gun(s, "jason", g)
        s = made_up.again(s)
        i = rows.inventory_index(s, "jason")
        long = sorted(set(guns) & set(GEAR_UP.guns))
        r = next(r for r in rows.rows_of(s, i, armory.WEAPONS) if r["item"] == long[0])
        where = next(v for k, v in rows._list(s, i, armory.WEAPONS) if k == armory.LOCATIONS)
        (where.get("$data") if hasattr(where, "get") else where)[r["row"]] = rows._num(1)       # he carries one of them
        s.block(rows.INVENTORY_BLOCK).touch()
        self.assertTrue(any("Gear Up is still to come" in f.text for f in health.check(s)))
        row = views.quick(s)["rows"][0]
        self.assertEqual((row["action"], row["left"]), ("fix_longarms", len(long) - 1))
        actions.run(s, "fix_longarms", {})
        s = made_up.again(s)
        self.assertEqual(set(armory.owned_guns(s, "jason")), set(before) | set(guns) - set(long[1:]))
        self.assertEqual(made_up.errors(s), [])
        self.assertNotIn("fix_longarms", {r["action"] for r in views.quick(s)["rows"]})

    def test_a_few_longarms_are_his_own(self):
        s = save_without(GEAR_UP)
        with mock.patch.object(story, "held_back", lambda *_: {}):
            for g in [g for g in actions.confirmed_guns(s, "jason") if g in GEAR_UP.guns][:3]:
                armory.add_gun(s, "jason", g)
        self.assertEqual(repair.longarms(s), [])


if __name__ == "__main__":
    unittest.main()
