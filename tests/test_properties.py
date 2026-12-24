"""Getting a garage."""

import unittest

import made_up
from leonida_forge import cars, properties


class PropertyTest(unittest.TestCase):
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
