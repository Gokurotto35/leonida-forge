"""Properties (properties.py) on the main save build."""

import unittest

from leonida_forge import health, properties
from leonida_forge.jsav import Jsav



from real import MAIN, load


@unittest.skipUnless(MAIN, "needs LEONIDA_MAIN")
class PropertiesTest(unittest.TestCase):
    def test_give_for_sale_garage(self):
        s = load(MAIN)
        c = [x for x in properties.choices(s) if x["sold"] and not x["experimental"]][0]
        before = len(properties.owned(s))
        log = properties.give(s, c["id"])
        self.assertTrue(log["counted"])
        self.assertIsInstance(log["ledger"], dict)
        s2 = Jsav.parse(s.build())
        self.assertEqual(len(properties.owned(s2)), before + 1)
        self.assertFalse([f for f in health.check(s2) if f.severity == "error"])
        with self.assertRaises(properties.PropertyError):
            properties.give(s2, c["id"])                         # never twice

    def test_story_given_needs_experimental(self):
        s = load(MAIN)
        story = [x for x in properties.choices(s) if x["experimental"]]
        if story:
            with self.assertRaises(properties.PropertyError):
                properties.give(s, story[0]["id"])


if __name__ == "__main__":
    unittest.main()
