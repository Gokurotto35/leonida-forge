"""Adding cars (cars.py), on the owner's experiment saves 10 (before) and 11 (the game registered an Asterope GZ and moved
the Zorrusso into a garage)."""

import struct
import unittest

from leonida_forge import cars, health, rows, vehicles
from leonida_forge.jsav import Jsav
from leonida_forge.tables import column

from real import MAIN, experiment, load

S10, S11 = experiment(10), experiment(11)



@unittest.skipUnless(S10 and S11, "needs experiment saves 10/11")
class CarsTest(unittest.TestCase):
    def test_garage_form_is_the_games_own_conversion(self):
        """The Zorrusso's slot-10 street record, cut to header + words + plate + end, is the game's slot-11 record
        except the end marker's middle word."""
        a, b = vehicles.records(load(S10))[0x4DE388AF], vehicles.records(load(S11))[0x4DE388AF]
        self.assertEqual(a.plate()[0], "street")
        self.assertEqual(b.plate()[0], "garage")
        build = cars._from_record(a, "test")
        footer = struct.unpack_from("<I", b.raw, len(b.raw) - 8)[0]
        self.assertEqual(cars._garage_record(build, a.plate()[2], footer), b.raw)

    def test_add_writes_a_parked_car(self):
        s = load(S10)
        donors = [load(S11)]
        n_before = len(vehicles.records(s))
        log = cars.add_car(s, cars.find_model("Asterope GZ"), donors=donors)
        self.assertEqual(log["build"], "a game-written record in your own save")
        self.assertEqual(log["children"], ["trunk (size 4)"])
        s2 = Jsav.parse(s.build())                                  # writes back and parses again
        recs = vehicles.records(s2)
        self.assertEqual(len(recs), n_before + 1)
        rec = recs[int(log["record"], 16)]
        self.assertTrue(rec.crc_ok)
        self.assertEqual(rec.plate()[0], "garage")
        self.assertEqual(rec.plate()[2], b"LEO  FRG")
        self.assertFalse(set(rec.words()) & cars.TRACKER_WORDS)
        i = cars._cars_inv(s2)
        lst = rows._list(s2, i, cars.VEH_LIST)
        r = [j for j, x in enumerate(column(lst, "Guids")) if x & rows.M64 == int(log["guid"], 16)][0]
        val = lambda k: column(lst, k)[r]
        self.assertEqual(val(cars.V_BITS), cars.PARKED_BITS)
        self.assertEqual(val(cars.V_OWNER), 0)
        self.assertEqual(val(cars.V_PARK) & cars.M32, column(lst, "SlotIds")[r] & cars.M32)
        self.assertIs(val(cars.V_X95), True)
        self.assertEqual(val(cars.V_KEY) & cars.M32, int(log["record"], 16))
        self.assertTrue(log["owned_stat"])
        self.assertFalse([f for f in health.check(s2) if f.severity == "error"])

    def test_spot_taken_after_add(self):
        s = load(S10)
        free = sum(len(g.free()) for g in cars.garages(s))
        cars.add_car(s, cars.find_model("Banshee"))
        self.assertEqual(sum(len(g.free()) for g in cars.garages(s)), free - 1)

    def test_no_tracker_words_in_any_build(self):
        for m in list(cars.models().values())[:400]:
            for b in cars.builds(m.model):
                self.assertFalse(set(b.words) & cars.TRACKER_WORDS, m.label)

    def test_refuses_unseen_class(self):
        unseen = [m for m in cars.models().values() if m.tag == "garage_unseen"][0]
        with self.assertRaises(cars.CarError):
            cars.add_car(load(S10), unseen)




@unittest.skipUnless(MAIN, "needs LEONIDA_MAIN")
class TrackerTest(unittest.TestCase):
    def test_remove_from_parked_cars_only(self):
        s = load(MAIN)
        ts = cars.trackers(s)
        parked = [t for t in ts if not t["why"]]
        self.assertTrue(parked)
        for t in parked:
            cars.remove_tracker(s, t["guid"])
        s2 = Jsav.parse(s.build())
        left = cars.trackers(s2)
        self.assertFalse([t for t in left if not t["why"]])
        self.assertEqual(len(left), len(ts) - len(parked))           # a car not in a garage keeps its tracker
        self.assertFalse([f for f in health.check(s2) if f.severity == "error"])
        for rec in vehicles.records(s2).values():
            self.assertTrue(rec.crc_ok)


if __name__ == "__main__":
    unittest.main()
