"""Berichtswerte der Werkstoffe: alles aus Legende, Beschriftung und Tabelle auch als Wert, mit Gruppe und Gleichung."""
import math
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT, ROOT.parents[1] / "sdk" / "python"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("FOLIO_STRICT_IDS", "1")

import test_werkstoffe as W  # noqa: E402
from werk import bundle as B, corrcreep as CC, tools as T, valuecat as VC  # noqa: E402


def values(bundle: dict) -> dict:
    return {v["key"]: v for it in bundle["items"] if it.get("kind") == "values" for v in it["values"]}


def build(secs, ctx=None, lang="de", **extra) -> dict:
    return B.build({"sections": [{"tool": n, "req": r} for n, r in secs], "lang": lang,
                    "include": {"figures": False, **extra}}, ctx or T.Ctx(), {})


def balanced(s: str) -> bool:
    depth = 0
    for m in re.finditer(r"\\.|[{}]", s):
        if m.group() == "{":
            depth += 1
        elif m.group() == "}":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


class CatalogueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ctx, secs = W.all_cases()
        cls.secs = secs
        cls.b = build(secs, ctx)
        cls.v = values(cls.b)
        ctx, secs = W.all_cases()
        with mock.patch.object(B.VC, "extend", lambda *a: None):
            cls.base = values(build(secs, ctx))

    def num(self, key):
        return self.v[key]["num"]

    def test_catalogue_covers_every_writer(self):
        self.assertEqual(set(B.WRITERS), set(VC.CATALOGUE))

    def test_existing_values_keep_key_and_printed_text(self):
        self.assertGreater(len(self.base), 50)
        for k, old in self.base.items():
            with self.subTest(key=k):
                self.assertIn(k, self.v)
                for f in ("label", "latex", "text"):
                    self.assertEqual(self.v[k].get(f), old.get(f))

    def test_catalogue_is_much_larger(self):
        self.assertGreater(len(self.v), 4 * len(self.base))

    def test_keys_are_valid_and_unique(self):
        keys = [v["key"] for it in self.b["items"] if it.get("kind") == "values" for v in it["values"]]
        self.assertEqual(len(keys), len(set(keys)))
        for k in keys:
            self.assertRegex(k, r"^[A-Za-z0-9-]+$")
            self.assertNotRegex(k, r"-eqn?$")

    def test_every_value_has_a_group(self):
        self.assertEqual([k for k, v in self.v.items() if not v.get("group")], [])

    def test_equations_are_one_line_math(self):
        n = 0
        for k, v in self.v.items():
            for f in ("eq", "eqn", "sym"):
                s = v.get(f)
                if not s:
                    continue
                n += 1
                with self.subTest(key=k, field=f):
                    self.assertNotIn("$", s)
                    self.assertNotRegex(s, r"[\r\n]")
                    self.assertNotRegex(s, r"(?<!\\)%")
                    self.assertTrue(balanced(s), s)
                    self.assertNotRegex(s, r"\\text\{|\\tfrac|\\ce\{")
                    self.assertNotRegex(s, r"_[A-Za-z0-9]_")         # doppelter Index bricht LaTeX
        self.assertGreater(n, 300)

    def test_german_equations_use_the_decimal_comma(self):
        for k, v in self.v.items():
            for f in ("eq", "eqn"):
                self.assertNotRegex(v.get(f) or "", r"\d\.\d", k)

    def test_key_row_numbers_are_values(self):
        for k in ("auswahl-nOk", "auswahl-rank1-M", "kristall-nLines", "kristall-L1-d", "gitter-vacExp", "xrd-p1-D", "xrd-Dmean",
                  "xrd-whSlope", "xrd-whInt", "xrd-whR2", "xrd-nrSlope", "xrd-nrR2", "xrd-refShift", "xrd-refPairs", "xrd-q1-vol",
                  "phasen-ph1-x", "phasen-con1-p1", "phasen-ev1-T", "stahl-carbD", "stahl-cs", "stahl-c0", "laminat-ply-tsaiwu",
                  "laminat-ang-tsaiwu", "ermuedung-lsq-A", "ermuedung-mle-B", "ermuedung-r2", "ermuedung-nFail", "ermuedung-nRun",
                  "ermuedung-ka", "ermuedung-SePrime", "ermuedung-nCyc", "ermuedung-nRev", "weibull-lsq-r2", "weibull-mle-m",
                  "weibull-mLo", "weibull-s0Hi", "weibull-q10", "weibull-Veff1", "weibull-x1", "weibull-F1", "bruch-f", "bruch-aW",
                  "bruch-chk2-lim", "bruch-KIc", "bruch-sigma", "bruch-Y", "haerte-n", "haerte-min", "haerte-max", "haerte-ci95",
                  "haerte-cv", "haerte-i1-H", "haerte-i1-d", "haerte-hpS0", "haerte-hpR2", "korrosion-r2a", "korrosion-r2c",
                  "korrosion-B", "korrosion-icorrSG", "korrosion-bvI", "korrosion-mpy", "korrosion-uma", "korrosion-EW",
                  "kriechen-lmpR2", "kriechen-lmpN", "kriechen-lmpCoef0", "kriechen-prP"):
            self.assertIn(k, self.v)

    def test_calculated_values_show_their_equation(self):
        for k in ("auswahl-best-M", "gitter-d1", "gitter-cv", "xrd-whD", "xrd-p1-d", "xrd-p1-D", "xrd-aNR", "phasen-frac-alpha",
                  "stahl-CE", "stahl-CET", "stahl-Pcm", "stahl-Ms", "stahl-Ac1", "stahl-Ac3", "stahl-Tp", "stahl-HJ", "stahl-caseDepth",
                  "laminat-Ex", "laminat-R-tsaiwu", "ermuedung-Se", "ermuedung-b", "ermuedung-D", "weibull-m", "weibull-sigma2",
                  "bruch-KQ", "bruch-ac", "haerte-mean", "haerte-sd", "haerte-G", "korrosion-icorr", "korrosion-CR", "korrosion-B",
                  "kriechen-tr", "haerte-ser-pct", "haerte-ser-pctstep"):
            with self.subTest(key=k):
                self.assertTrue(self.v[k].get("eq"))

    def test_critical_crack_equals_its_equation(self):
        ac = (self.num("bruch-KIc") / (self.num("bruch-Y") * self.num("bruch-sigma"))) ** 2 / math.pi * 1e3
        self.assertAlmostEqual(self.num("bruch-ac"), ac, places=6)
        self.assertIn(r"\pi", self.v["bruch-ac"]["eq"])

    def test_corrosion_rate_equals_its_equation(self):
        cr = CC.K1 * self.num("korrosion-icorr") * self.num("korrosion-EW") / self.num("korrosion-rho")
        self.assertAlmostEqual(self.num("korrosion-CR"), cr, places=9)
        self.assertAlmostEqual(self.num("korrosion-mpy"), cr / 0.0254, places=6)
        self.assertAlmostEqual(self.num("korrosion-uma"), cr * 1e3, places=6)
        sg = self.num("korrosion-B") / self.num("korrosion-Rp") * 1e6
        self.assertAlmostEqual(self.num("korrosion-icorrSG"), sg, places=6)

    def test_marin_endurance_limit_equals_its_equation(self):
        se = self.num("ermuedung-SePrime")
        for k in ("ka", "kb", "kc", "kd", "ke"):
            se *= self.num("ermuedung-" + k)
        self.assertAlmostEqual(self.num("ermuedung-Se"), se, places=6)

    def test_small_numbers_are_not_printed_as_zero(self):
        self.assertAlmostEqual(self.num("stahl-carbD"), self.num("stahl-carbD0") * math.exp(
            -self.num("stahl-carbQ") * 1e3 / (8.314462618 * (self.num("stahl-carbT") + 273.15))), delta=1e-15)
        self.assertRegex(self.v["stahl-carbD"]["text"], r"e-\d+")

    def test_no_trend_on_sorted_strengths(self):
        self.assertEqual([k for k in self.v if k.startswith("weibull-") and re.search(r"-(delta|pct|step|pctstep)$", k)], [])

    def test_english_labels(self):
        ctx, secs = W.all_cases()
        en = values(build(secs, ctx, "en"))
        self.assertEqual(set(en), set(self.v))
        self.assertEqual(en["haerte-n"]["label"], "Number of indents")
        self.assertEqual(en["ermuedung-nRun"]["group"], "S-N curve (Basquin)")
        self.assertNotRegex(en["korrosion-CR"]["eqn"], r"\{,\}")


class SeriesTest(unittest.TestCase):
    """Eindrücke in Messfolge: Abfall zwischen zwei Punkten und im Mittel je Schritt."""

    @staticmethod
    def hv(d):
        return {"F": 98.07, "d1": d}

    def test_decline_between_first_and_last(self):
        v = values(build([("haerte", {"method": "HV", "indents": [self.hv(0.30), self.hv(0.32), self.hv(0.35)]})]))
        H = [v[f"haerte-i{i}-H"]["num"] for i in (1, 2, 3)]
        self.assertAlmostEqual(v["haerte-ser-delta"]["num"], H[2] - H[0], places=9)
        self.assertAlmostEqual(v["haerte-ser-pct"]["num"], 100 * (H[2] - H[0]) / H[0], places=9)
        self.assertAlmostEqual(v["haerte-ser-step"]["num"], (H[2] - H[0]) / 2, places=9)
        pstep = 100 / 2 * ((H[1] - H[0]) / H[0] + (H[2] - H[1]) / H[1])
        self.assertAlmostEqual(v["haerte-ser-pctstep"]["num"], pstep, places=9)
        self.assertLess(v["haerte-ser-pct"]["num"], 0)
        for k in ("delta", "pct", "step", "pctstep"):
            self.assertTrue(v[f"haerte-ser-{k}"]["eq"])
            self.assertTrue(v[f"haerte-ser-{k}"]["eqn"])

    def test_items_stop_at_thirty(self):
        rows = [self.hv(0.30 + 0.001 * i) for i in range(40)]
        v = values(build([("haerte", {"method": "HV", "indents": rows})]))
        self.assertIn("haerte-i30-H", v)
        self.assertNotIn("haerte-i31-H", v)
        self.assertEqual(v["haerte-n"]["num"], 40)              # die Statistik zählt alle

    def test_values_can_be_switched_off(self):
        b = build([("haerte", {"method": "HV", "indents": [self.hv(0.30), self.hv(0.32)]})], values=False, text=False)
        v = values(b)                                           # mit Text bleiben die Werte an, der Text braucht sie
        self.assertNotIn("haerte-mean", v)
        self.assertNotIn("haerte-i1-H", v)


class ComparedItemsTest(unittest.TestCase):
    """Mehrere Werkstoffe oder Abschnitte in einem Bundle: jeder bietet seinen ganzen Katalog mit eigenen Zahlen."""

    def test_two_materials_each_offer_their_card(self):
        names = ["Kupfer (rein)", "Aluminium (rein)"]
        for lang in ("de", "en"):
            v = values(build([("karten", {"names": names})], lang=lang))
            for j, name in enumerate(names, 1):
                card = T.werkstoff({"name": name, "lang": lang}, None)["card"]
                rows = [w for w in card["werte"] if w.get("v") is not None]
                self.assertGreater(len(rows), 3)
                for w in rows:
                    key = re.sub(r"[^A-Za-z0-9-]+", "-", f"karten-m{j}-{w['prop']}").strip("-")
                    self.assertAlmostEqual(v[key]["num"], w["v"], places=9, msg=key)
                    self.assertTrue(v[key]["group"].startswith(card["name"] + ": "), key)
                    self.assertIn(card["name"], v[key]["label"])
                for w in card["werte"]:
                    if w.get("min") is not None and w.get("max") is not None:
                        key = re.sub(r"[^A-Za-z0-9-]+", "-", f"karten-m{j}-{w['prop']}-max").strip("-")
                        self.assertAlmostEqual(v[key]["num"], w["max"], places=9, msg=key)
            self.assertNotEqual(v["karten-m1-rho"]["num"], v["karten-m2-rho"]["num"])
            self.assertNotEqual(v["karten-m1-rho"]["group"], v["karten-m2-rho"]["group"])

    def test_same_tool_twice_keeps_the_sections_apart(self):
        r = {"hkl": [1, 1, 1], "uvw": [1, 1, 0], "hkl2": [1, 0, 0]}
        v = values(build([("kristall", {"phase": "si", **r}), ("kristall", {"phase": "cu", **r})]))
        self.assertNotEqual(v["kristall-a"]["num"], v["kristall2-a"]["num"])
        self.assertNotEqual(v["kristall-a"]["group"], v["kristall2-a"]["group"])
        self.assertTrue(v["kristall-a"]["group"].endswith(VC.GROUPS["zelle"][0]))
        self.assertTrue(v["kristall2-L1-tth"]["eq"])


if __name__ == "__main__":
    unittest.main()
