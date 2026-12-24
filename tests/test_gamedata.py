"""The game tables that come with Leonida Forge, and the credit their licence asks for."""

import json
import unittest
from pathlib import Path

from leonida_forge import cars, gamedata, sgtables, unlock
from leonida_forge.web import views

ROOT = Path(__file__).resolve().parents[1]
LINE = "Based on Save Garage by NotHGM (https://github.com/NotHGM/save-garage)"
LINK = "https://github.com/NotHGM/save-garage"


class TablesTest(unittest.TestCase):
    def test_all_of_them_are_here(self):
        for module, _ in sgtables.TABLES.items():
            with self.subTest(module=module):
                self.assertTrue(gamedata.tables(module))
        self.assertRegex(gamedata.source(), r"^Save Garage \d+\.\d+\.\d+$")

    def test_what_the_page_offers(self):
        self.assertGreater(len(views._models()), 100)
        self.assertGreater(len(cars.models()), 300)
        self.assertGreater(len(gamedata.garment_labels()), 5000)
        self.assertGreater(len(unlock.tattoo_choices("lucia")), 300)

    def test_no_name_keeps_the_text_tables_quoting(self):
        from leonida_forge import catalog
        self.assertEqual([v for v in catalog.get().items.values() if '""' in v], [])


class CreditTest(unittest.TestCase):
    """Save Garage's NOTICE, additional terms 1 and 2: the line and its link stay visible, and it is said that this is a
    modified version and not the official one."""

    def test_in_the_readme(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn(LINE, text)
        self.assertRegex(text, r"modified version of Save Garage")
        self.assertRegex(text, r"not the official")

    def test_in_the_page_footer_and_credits(self):
        static = ROOT / "leonida_forge" / "web" / "static"
        for name in ("index.html", "guide.js"):
            text = (static / name).read_text(encoding="utf-8")
            self.assertIn(LINE, text, name)
            self.assertRegex(text.lower(), r"modified version", name)
            self.assertRegex(text, r"not the official", name)
        self.assertIn('<a href="%s" target="_blank" rel="noopener">%s</a>' % (LINK, LINE), (static / "index.html").read_text(encoding="utf-8"))
        self.assertIn('link("%s", "%s")' % (LINK, LINE), (static / "guide.js").read_text(encoding="utf-8"))

    def test_the_notices_travel_along(self):
        here = ROOT / "third_party" / "save-garage"
        self.assertIn("ADDITIONAL TERMS (GNU General Public License version 3, section 7)", (here / "NOTICE").read_text(encoding="utf-8"))
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (ROOT / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("Apache License", (ROOT / "third_party" / "saverift" / "LICENSE").read_text(encoding="utf-8"))
        self.assertIn("SIL OPEN FONT LICENSE", (ROOT / "leonida_forge" / "web" / "static" / "fonts" / "OFL.txt").read_text(encoding="utf-8").upper())
        source = json.loads((gamedata.DATA / "SOURCE.json").read_text(encoding="utf-8"))
        self.assertTrue(source["commit"])


if __name__ == "__main__":
    unittest.main()
