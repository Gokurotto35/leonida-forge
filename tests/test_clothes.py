"""Garments, hair, tattoos and saved outfits."""

import unittest

import made_up
from leonida_forge import gamedata, outfits, rows, unlock


class GarmentTest(unittest.TestCase):
    def test_every_color_leaves_out_what_a_ps5_refused(self):
        for who in ("lucia", "jason"):
            sure = {e["id"] for e in unlock.garment_choices(who)}
            every = {e["id"] for e in unlock.garment_choices(who, every_color=True)}
            self.assertLess(sure, every)
            extra = {int(x, 16) for x in every - sure}
            self.assertFalse(extra & set(outfits.refused()))
            self.assertFalse(extra & unlock.HIDDEN)
            slots = {e["s"] for e in unlock.garment_choices(who)}
            self.assertTrue(all(gamedata.item_db()[h]["s"] in slots for h in extra))

    def test_a_whole_wardrobe(self):
        s = made_up.save()
        for who in ("lucia", "jason"):
            n = len(unlock.missing_garments(s, who, True, True))
            self.assertGreater(n, 2000)
            self.assertEqual(len(unlock.unlock_all_garments(s, who, True, True)), n)
        t = made_up.again(s)
        for who in ("lucia", "jason"):
            self.assertEqual(unlock.missing_garments(t, who, True, True), [])
        self.assertEqual(made_up.errors(t), [])
        self.assertEqual(unlock.fix_unlock_states(t), {"garments": 0, "variants": 0})      # none left where the game hides it

    def test_many_at_once_writes_what_one_by_one_does(self):
        a, b = made_up.save(), made_up.save()
        want = unlock.missing_garments(a, "jason")[:40]
        unlock.give_garments(a, "jason", want)
        one, guids = unlock.give_garments, rows.GuidCounter(b)
        for h in want:
            one(b, "jason", [h], guids)
        self.assertEqual(a.build(), b.build())

    def test_the_other_characters_clothes_are_refused(self):
        hers = int(unlock.garment_choices("lucia")[0]["id"], 16)
        with self.assertRaises(unlock.UnlockError):
            unlock.give_garments(made_up.save(), "jason", [hers])


class LookTest(unittest.TestCase):
    def test_hair_and_a_tattoo(self):
        s = made_up.save()
        guids = rows.GuidCounter(s)
        i = rows.inventory_index(s, "lucia")
        now = [r["item"] for r in rows.rows_of(s, i, 1) if r["slot"] == rows.SLOT_HAIR][0]
        style = [int(e["id"], 16) for e in unlock.hair_choices("lucia") if int(e["id"], 16) != now][0]
        ink = unlock.tattoo_choices("lucia")[0][0]
        self.assertEqual(rows.set_hair(s, "lucia", style, guids), now)
        self.assertTrue(rows.give_tattoo(s, "lucia", ink, guids))
        self.assertFalse(rows.give_tattoo(s, "lucia", ink, guids))                         # once only
        t = made_up.again(s)
        main = rows.rows_of(t, i, 1)
        self.assertEqual([r["item"] for r in main if r["slot"] == rows.SLOT_HAIR], [style])
        self.assertEqual([r["item"] for r in main if r["slot"] == rows.SLOT_TATTOO and r["eq"]], [ink])
        self.assertEqual(made_up.errors(t), [])


class OutfitTest(unittest.TestCase):
    def test_saving_until_full_never_uses_the_hidden_slot(self):
        s = made_up.save()
        used = []
        with self.assertRaises(outfits.OutfitError):
            for _ in range(20):
                used.append(outfits.save_worn(s, "lucia", wear=False)["slot"])
        self.assertNotIn(outfits.HIDDEN, used)
        t = made_up.again(s)
        full = [sl for sl, r in outfits.records(t, "lucia").items() if sl in outfits.OUTFIT_SLOTS and not outfits.is_empty(r)]
        self.assertEqual(len(full), outfits.LIMIT)
        self.assertEqual(made_up.errors(t), [])

    def test_two_garments_in_one_place_are_refused(self):
        s = made_up.save()
        slots = outfits._wardrobe_slots(s, "jason")
        by_slot = {}
        for g, sl in slots.items():
            by_slot.setdefault(sl, []).append(g)
        two = [gs for gs in by_slot.values() if len(gs) > 1][0][:2]
        with self.assertRaises(outfits.OutfitError):
            outfits.build(s, "jason", two)

    def test_clearing_one(self):
        s = made_up.save()
        number, slot, _ = [x for x in outfits.saved(s, "jason") if not outfits.is_empty(x[2])][0]
        outfits.clear(s, "jason", slot)
        self.assertTrue(outfits.is_empty(outfits.records(made_up.again(s), "jason")[slot]))


if __name__ == "__main__":
    unittest.main()
