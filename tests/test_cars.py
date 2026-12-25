"""Plates, parts, trackers, and adding a car."""

import unittest

import made_up
from leonida_forge import cars, gamedata, rows, vehicles
from leonida_forge.tables import column
from leonida_forge.web import actions, views


def car(s, name):
    return [c for c in vehicles.cars(s) if c.model_label == name][0]


class PlateTest(unittest.TestCase):
    def test_layout(self):
        """Three characters each side of the emblem, or one block of seven or eight across it."""
        for text, want in (("NZTEST", b"NZT  EST"), ("AB CDE", b"AB   CDE"), ("PARTYGRL", b"PARTYGRL"), ("lf 26", b"LF    26")):
            self.assertEqual(vehicles.plate_bytes(text), want)
        for bad in ("BOB RU", "ABCD EF", "A-B C", "ABC", "", "A B C", "ÇÇÇ ABC"):
            with self.assertRaises(vehicles.VehicleEditError, msg=bad):
                vehicles.plate_bytes(bad)

    def test_a_parked_car_gets_it(self):
        s = made_up.save()
        vehicles.set_plate(s, car(s, "Comet S2").key, "LF 26")
        t = made_up.again(s)
        rec = car(t, "Comet S2").record
        self.assertTrue(rec.crc_ok)
        self.assertEqual(rec.plate()[2], b"LF    26")
        self.assertFalse(set(rec.words()) & gamedata.plate_words())     # a plate design's own text would win over ours
        self.assertEqual(made_up.errors(t), [])

    def test_a_car_on_the_street_is_left_alone(self):
        s = made_up.save()
        with self.assertRaises(vehicles.VehicleEditError):
            vehicles.set_plate(s, car(s, "Toros").key, "LF 26")


class PartTest(unittest.TestCase):
    def test_swapping_rims_changes_one_word(self):
        s = made_up.save()
        c, slots = vehicles.part_options(s, str(car(s, "Comet S2").key), "rims")
        before = c.record.words()
        other = [o for o in slots[0][2] if not o[2]][5]
        vehicles.set_part(s, str(c.key), "rims", "0x%08x" % other[0])
        after = car(made_up.again(s), "Comet S2").record.words()
        self.assertEqual(len(before), len(after))
        self.assertEqual([b for a, b in zip(before, after) if a != b], [other[0]])

    def test_every_slot_offered_can_be_swapped(self):
        s = made_up.save()
        c = car(s, "Banshee")
        offered = vehicles.swappable(c.record)
        self.assertTrue(offered)
        for suffix in offered:
            s = made_up.save()
            _, slots = vehicles.part_options(s, str(c.key), suffix)
            items = gamedata.part_items()
            other = [o for o in slots[0][2] if not o[2] and o[0] in items]
            if other:
                vehicles.set_part(s, str(c.key), suffix, "0x%08x" % other[0][0])


class AddTest(unittest.TestCase):
    def test_a_parked_car_as_the_game_writes_one(self):
        s = made_up.save()
        n = len(vehicles.records(s))
        log = cars.add_car(s, cars.find_model("'88 Comet"))
        t = made_up.again(s)
        recs = vehicles.records(t)
        self.assertEqual(len(recs), n + 1)
        rec = recs[int(log["record"], 16)]
        self.assertTrue(rec.crc_ok)
        self.assertEqual(rec.plate()[0], "garage")
        self.assertFalse(set(rec.words()) & cars.TRACKER_WORDS)
        lst = rows._list(t, cars._cars_inv(t), cars.VEH_LIST)
        r = [j for j, x in enumerate(column(lst, "Guids")) if x & rows.M64 == int(log["guid"], 16)][0]
        self.assertEqual(column(lst, cars.V_BITS)[r], cars.PARKED_BITS)
        self.assertEqual(column(lst, cars.V_KEY)[r] & cars.M32, int(log["record"], 16))
        self.assertEqual(made_up.errors(t), [])

    def test_a_spot_is_used_up(self):
        s = made_up.save()
        free = lambda: sum(len(g.free()) for g in cars.garages(s) if not g.ambient)
        self.assertEqual(free(), 1)
        cars.add_car(s, cars.find_model("Banshee"))
        self.assertEqual(free(), 0)
        with self.assertRaises(cars.CarError):
            cars.add_car(s, cars.find_model("Banshee"))

    def test_cars_that_crashed_a_call_come_with_a_warning(self):
        s = made_up.save()
        models = {m["name"]: m for m in views.garage(s)["models"]}
        warned = {n for n, m in models.items() if m["note"]}
        self.assertEqual(warned, {"Akane", "'07 Buffalo", "'19 Buffalo", "Coquette", "'70 Ganado", "Sandking XL"})
        spot = next(g["id"] for g in views.garage(s)["groups"] if g["addable"])
        done = actions.run(s, "car_add", {"model": models["Coquette"]["model"], "garage": spot})
        self.assertIn("ScooterBrothers", done.lines[0])

    def test_no_build_carries_a_tracker(self):
        for m in cars.models().values():
            for b in cars.builds(m.model):
                self.assertFalse(set(b.words) & cars.TRACKER_WORDS, m.label)

    def test_a_class_the_game_never_parks_is_refused(self):
        unseen = [m for m in cars.models().values() if m.tag == "garage_unseen"][0]
        with self.assertRaises(cars.CarError):
            cars.add_car(made_up.save(), unseen)


class TrackerTest(unittest.TestCase):
    def test_only_from_parked_cars(self):
        s = made_up.save()
        parked = [t for t in cars.trackers(s) if not t["why"]]
        self.assertEqual([t["label"] for t in parked], ["Banshee"])
        for t in parked:
            cars.remove_tracker(s, t["guid"])
        t = made_up.again(s)
        self.assertEqual([x["label"] for x in cars.trackers(t)], ["Toros"])      # on the street: left alone
        self.assertTrue(all(r.crc_ok for r in vehicles.records(t).values()))
        self.assertEqual(made_up.errors(t), [])


if __name__ == "__main__":
    unittest.main()
