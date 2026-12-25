"""Getting a garage."""

import unittest

import made_up
from leonida_forge import cars, properties
from leonida_forge.web import actions, views


class PropertyTest(unittest.TestCase):
    def test_only_garages_the_game_sells_are_offered(self):
        """Homes of the story broke the map on a player's PS5, and one garage isn't in the game at all."""
        s = made_up.save()
        offered = {int(p["id"], 16) for p in views.garage(s)["properties"]}
        table = properties.table()
        self.assertTrue(offered and all(table[p]["kind"] == "garage" and table[p]["sold"] for p in offered))
        self.assertFalse(offered & cars.NOT_IN_GAME)
        for c in properties.choices(s):
            if c["id"] not in offered:
                with self.assertRaises(actions.ActionError, msg=c["label"]):
                    actions.run(s, "property_give", {"id": "%08x" % c["id"]})

    def test_a_garage_that_is_not_in_the_game_takes_no_cars(self):
        s = made_up.save()
        gone = next(iter(cars.NOT_IN_GAME))
        properties.give(s, gone, experimental=True)                     # as this tool did before 1.0.2
        g = next(g for g in cars.garages(s) if g.prop == gone)
        shown = next(x for x in views.garage(s)["groups"] if x["id"] == "%016x" % g.guid)
        self.assertEqual((shown["addable"], shown["gone"]), (False, True))
        with self.assertRaisesRegex(cars.CarError, "no such garage"):
            cars.add_car(s, cars.find_model("Banshee"), g)
        for _ in range(sum(len(x.free()) for x in cars.garages(s) if not x.ambient and x.prop != gone)):
            cars.add_car(s, cars.find_model("Banshee"))                 # fills the real ones
        with self.assertRaisesRegex(cars.CarError, "no free garage spot"):
            cars.add_car(s, cars.find_model("Banshee"))

    def test_one_the_game_sells(self):
        s = made_up.save()
        spots = sum(len(g.free()) for g in cars.garages(s) if not g.ambient)
        pick = [c for c in properties.choices(s) if c["sold"] and not c["experimental"]][0]
        log = properties.give(s, pick["id"])
        self.assertIsInstance(log["ledger"], dict)                      # recorded as a purchase
        t = made_up.again(s)
        self.assertIn(pick["id"], properties.owned(t))
        self.assertGreater(sum(len(g.free()) for g in cars.garages(t) if not g.ambient), spots)
        self.assertEqual(made_up.errors(t), [])
        with self.assertRaises(properties.PropertyError):
            properties.give(t, pick["id"])                              # never twice

    def test_one_it_doesnt_needs_a_yes(self):
        s = made_up.save()
        pick = [c for c in properties.choices(s) if c["experimental"]][0]
        with self.assertRaises(properties.PropertyError):
            properties.give(s, pick["id"])

    def test_every_place_has_a_readable_name(self):
        for p in properties.table().values():
            self.assertRegex(properties.label(p), r"^[A-Z0-9]")
            self.assertNotIn("0x", properties.label(p))
            self.assertNotIn("property_", properties.label(p))


if __name__ == "__main__":
    unittest.main()
