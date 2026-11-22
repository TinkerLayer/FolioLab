"""The formula tree names every section in English as well (the sections were German in the English page)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from rechner import library as L  # noqa: E402
from rechner import server as S  # noqa: E402


class SubcategoriesEn(unittest.TestCase):
    def test_every_builtin_section_has_an_english_name(self):
        own = {e.sub for e in L.EQUATIONS if e.cat == L.OWN_CAT}
        missing = sorted({e.sub for e in L.EQUATIONS if e.cat != L.OWN_CAT and e.sub not in L.SUB_EN} - own)
        self.assertEqual(missing, [])
        for de, en in L.SUB_EN.items():
            self.assertTrue(en.strip(), de)

    def test_meta_carries_the_english_names(self):
        S._META = None
        meta = S.meta_payload()
        subs = [s for c in meta["categories"] for s in c["subs"]]
        self.assertTrue(subs)
        for s in subs:
            self.assertIn("en", s)
        self.assertEqual(next(s["en"] for s in subs if s["name"] == "Zugversuch"), "Tensile test")

    def test_an_own_tag_keeps_its_name(self):
        self.assertEqual(L.SUB_EN.get("Mein Abschnitt", "Mein Abschnitt"), "Mein Abschnitt")


if __name__ == "__main__":
    unittest.main()
