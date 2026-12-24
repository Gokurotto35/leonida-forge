"""Saved outfits (outfits.py) on the owner's saves: experiment slots 4 -> 5 (Jason saved an outfit) and the main save
build."""

import copy
import unittest

from leonida_forge import gamedata, health, outfits, rawjson
from leonida_forge.jsav import Jsav

from real import MAIN, experiment, load

S4, S5 = experiment(4), experiment(5)



@unittest.skipUnless(S4 and S5 and MAIN, "needs experiment saves and LEONIDA_MAIN")
class OutfitsTest(unittest.TestCase):
    def test_save_worn_is_the_games_own(self):
        s4, s5 = load(S4), load(S5)
        r4, r5 = outfits.records(s4, "jason"), outfits.records(s5, "jason")
        # what Jason wore when he saved (he took his glasses off between the two saves)
        r4[0x9D26590D].first(outfits.K_KITS)[:] = copy.deepcopy(r5[0x9D26590D].first(outfits.K_KITS))
        log = outfits.save_worn(s4, "jason")
        self.assertEqual(log["slot"], 0xE251A9C6)                       # the slot the game chose
        a = Jsav.parse(s4.build())
        self.assertEqual(rawjson.dumps(outfits.records(a, "jason")[0xE251A9C6]), rawjson.dumps(r5[0xE251A9C6]))
        self.assertEqual(outfits.active(a, "jason"), outfits.active(s5, "jason"))

    def test_rules(self):
        s = load(MAIN)
        slots = outfits._wardrobe_slots(s, "lucia")
        worn = [g for g, _ in outfits.kits(outfits.records(s, "lucia")[outfits.active(s, "lucia")])]
        second_bottom = [g for g in slots if slots[g] == 0x75EB6957][:1]   # her bikini bottoms are worn, not owned
        with self.assertRaises(outfits.OutfitError):
            outfits.build(s, "lucia", worn + second_bottom)
        js = outfits._wardrobe_slots(s, "jason")
        hers = [g for g in js if "J" not in (gamedata.item_db().get(g) or {}).get("c", "LJ")]
        if hers:
            with self.assertRaises(outfits.OutfitError):
                outfits.build(s, "jason", hers[:1])

    def test_never_the_hidden_slot_and_limit(self):
        s = load(MAIN)
        filled = []
        while True:
            try:
                filled.append(outfits.save_worn(s, "lucia", wear=False)["slot"])
            except outfits.OutfitError:
                break
        self.assertNotIn(outfits.HIDDEN, filled)
        used = [sl for sl, r in outfits.records(s, "lucia").items() if sl in outfits.OUTFIT_SLOTS and not outfits.is_empty(r)]
        self.assertEqual(len(used), outfits.LIMIT)
        self.assertFalse([f for f in health.check(Jsav.parse(s.build())) if f.severity == "error"])


if __name__ == "__main__":
    unittest.main()
