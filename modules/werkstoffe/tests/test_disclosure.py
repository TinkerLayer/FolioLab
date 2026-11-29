"""Ergebnisfenster: jeder Wert des Berichts trägt seine Gleichung mit Zahlen oder sagt, was er ist (RULES.md, Regel 11)."""
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT, ROOT.parents[1] / "sdk" / "python"):
    sys.path.insert(0, str(p))
os.environ.setdefault("FOLIO_STRICT_IDS", "1")

import labbundle  # noqa: E402
import test_werkstoffe as W  # noqa: E402
from werk import bundle as B, tools as T  # noqa: E402

PAGE = ROOT / "werk" / "static" / "index.html"
SOURCE = ROOT / "werk" / "valuecat.py"
TAIL = re.compile(r"=\s*\(?(-?\d+(?:[.]\d+)?)\)?\s*$")


def values(lang: str) -> list:
    ctx, secs = W.all_cases()
    b = B.build({"sections": [{"tool": n, "req": r} for n, r in secs], "lang": lang, "include": {"figures": False}},
                ctx or T.Ctx(), {})
    return [v for it in b["items"] if it.get("kind") == "values" for v in it["values"]]


class DisclosureTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vals = {lang: values(lang) for lang in ("de", "en")}
        cls.by = {lang: {v["key"]: v for v in vs} for lang, vs in cls.vals.items()}

    def test_no_gaps(self):
        for lang, vs in self.vals.items():
            with self.subTest(lang=lang):
                self.assertGreater(len(vs), 500)
                gaps = labbundle.disclosure_gaps(vs)
                self.assertEqual(gaps["no_values"], [])
                self.assertEqual(gaps["no_equation"], [])

    def test_equation_ends_in_the_result(self):
        for key in ("kristall-L1-tth", "xrd-p1-d", "stahl-CE", "weibull-m", "bruch-KQ", "ermuedung-Se", "korrosion-CR",
                    "korrosion-Rp", "korrosion-r2a", "laminat-Ex", "haerte-i1-H", "gitter-sol1-misfit"):
            with self.subTest(key=key):
                v = self.by["en"][key]
                m = TAIL.search(v["eqn"].replace(r"\cdot 10^", " e"))
                if m is None:                         # Zahl in Zehnerpotenz: Mantisse und Exponent lesen
                    m2 = re.search(r"=\s*(-?\d+(?:[.]\d+)?)\s*\\cdot 10\^\{(-?\d+)\}\s*$", v["eqn"])
                    self.assertIsNotNone(m2, v["eqn"])
                    shown = float(m2.group(1)) * 10 ** int(m2.group(2))
                    self.assertAlmostEqual(shown / v["num"], 1, delta=0.02)
                else:
                    digits = len(m.group(1).partition(".")[2])
                    self.assertLessEqual(abs(float(m.group(1)) - v["num"]), 0.6 * 10 ** -digits, v["eqn"])

    def test_numbers_of_the_real_case(self):
        de, en = self.by["de"], self.by["en"]
        self.assertIn("1{,}54060", de["kristall-L1-tth"]["eqn"])            # Cu-Kα1 mit Dezimalkomma
        self.assertIn("1.54060", en["kristall-L1-tth"]["eqn"])
        self.assertIn("0{,}3010", de["haerte-i1-H"]["eqn"])                 # d aus dem Eindruck
        self.assertIn("0{,}3000 + 0{,}3020", de["haerte-i1-d"]["eqn"])
        for v in self.vals["de"]:
            for f in ("eq", "eqn"):
                self.assertNotRegex(v.get(f) or "", r"\d\.\d", v["key"])

    def test_page_binds_to_existing_keys(self):
        page = PAGE.read_text("utf-8")
        src = SOURCE.read_text("utf-8")
        known = set(self.by["de"])
        keys = set(re.findall(r'dKey\("([a-z]+-[^"]+)"', page))
        self.assertGreater(len(keys), 100)
        for key in sorted(keys):
            with self.subTest(key=key):
                self.assertTrue(key in known or f'"{key.split("-", 1)[1]}"' in src, key)


if __name__ == "__main__":
    unittest.main()
