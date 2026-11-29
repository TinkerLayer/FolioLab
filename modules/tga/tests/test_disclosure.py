"""Result disclosure (docs/RULES.md, rule 11): every TGA value has its equation with the numbers put in, or a kind."""
import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labbundle  # noqa: E402
from tga import bundle as B  # noqa: E402
from tga import kinetics as KI  # noqa: E402
from tga import library as LB  # noqa: E402
from tga import readers as RD  # noqa: E402
from tga import search as SR  # noqa: E402
from tga import synth as SY  # noqa: E402
from tga import valuecat as VC  # noqa: E402
from tga.analysis import run as analyse  # noqa: E402

UNC = {"m0": {"parts": [{"kind": "u", "u": 0.05}]}, "bal": {"parts": [{"kind": "u", "u": 0.002}]},
       "drift": {"parts": [{"kind": "u", "u": 0.01}]}}
STATE = {"calib": True, "reactions": [{"step": 1, "key": "oxalat1"}], "steps": {"opts": {"residue_T": 500}},
         "composition": {"preset": "free", "params": {"bounds": [300.0, 600.0]}},
         "deconv": {"lo": 120, "hi": 260, "peaks": [{"name": "A", "x0": 180, "hwl": 20, "hwr": 15}]},
         "equations": [{"sym": "z", "label": "Sechs", "expr": "2*3"}], "unc": UNC}


def values(b):
    return next(i["values"] for i in b["items"] if i["kind"] == "values")


def single(raw, name, state, lang):
    return values(B.build([(raw, name, None, copy.deepcopy(state))], {"items": [{"name": name}]}, lang=lang))


def de(v, nd):
    return f"{v:.{nd}f}".replace(".", "{,}")


class Catalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = SY.make("oxalat")[0]
        el, eln = SY.make("elastomer")[0]
        cls.de = single(cls.raw, cls.name, STATE, "de")
        cls.en = single(cls.raw, cls.name, STATE, "en")
        cls.el = single(el, eln, {"composition": {"preset": "e1131"}, "steps": {"opts": {"iso_after": 2.0}}}, "de")
        items = [(d, n, None, {}) for d, n in SY.make("kinetik")]
        cls.kin = values(B.build(items, {"items": [{"name": n} for _, n, _, _ in items],
                                         "kinetics": {"T_lo": 300, "T_hi": 600, "opts": {"t_target_h": 1000}}}, lang="en"))
        cls.by = {v["key"]: v for v in cls.de}
        cls.a = analyse(RD.load_bytes(cls.raw, cls.name)[0], copy.deepcopy(STATE))

    def test_no_gaps(self):
        for name, vals in (("de", self.de), ("en", self.en), ("elastomer", self.el), ("kinetics", self.kin)):
            with self.subTest(name):
                self.assertTrue(vals)
                self.assertEqual(labbundle.disclosure_gaps(vals), {"no_values": [], "no_equation": []})

    def test_every_equation_has_its_numbers_or_a_kind(self):
        for vals in (self.de, self.en, self.el, self.kin):
            for v in vals:
                with self.subTest(v["key"]):
                    if v.get("eq"):
                        self.assertTrue(v.get("eqn"))
                    else:
                        self.assertIn(v.get("kind"), labbundle.VALUE_KINDS)

    def test_equations_are_one_line_with_balanced_braces(self):
        for vals in (self.de, self.en, self.el, self.kin):
            for v in vals:
                for f in ("eq", "eqn"):
                    t = v.get(f)
                    if not t:
                        continue
                    with self.subTest(key=v["key"], field=f):
                        self.assertNotIn("\n", t)
                        self.assertNotIn("$", t)
                        self.assertEqual(t.replace(r"\{", "").count("{"), t.replace(r"\}", "").count("}"))

    def test_step_loss_puts_in_the_numbers_used(self):
        s = self.a.steps[0]
        eqn = self.by["step1-loss"]["eqn"]
        self.assertIn(de(s["loss"], 3), eqn)
        self.assertTrue(eqn.endswith(de(s["loss"], 3)))
        self.assertIn(de(s["m_end"], 3), eqn)

    def test_reaction_content_puts_in_loss_and_theory(self):
        v = self.by["content1"]
        self.assertIn(de(self.by["step1-loss"]["num"], 3), v["eqn"])
        self.assertIn(de(self.by["content1-theory"]["num"], 3), v["eqn"])
        self.assertTrue(v["eqn"].endswith(de(v["num"], 2)))

    def test_decimal_mark_follows_the_language(self):
        self.assertTrue(any("{,}" in (v.get("eqn") or "") for v in self.de))
        self.assertFalse(any("{,}" in (v.get("eqn") or "") for v in self.en))


class PageMaps(unittest.TestCase):
    """What only the page shows (search hits, mixtures, kinetics, run comparison) comes with its equation from the server."""

    @classmethod
    def setUpClass(cls):
        raw, name = SY.make("oxalat")[0]
        cls.a = analyse(RD.load_bytes(raw, name)[0], {})
        cls.Q = SR.query(cls.a.run, cls.a.steps, cls.a.st["residue"]["end"])
        cls.lib = LB.model_library()

    def check(self, info):
        json.dumps(info)
        self.assertTrue(info)
        for key, x in info.items():
            with self.subTest(key):
                self.assertTrue(x.get("kind") or (x.get("eq") and x.get("eqn")))

    def test_run(self):
        info = VC.run_disclosure(self.a, "de")
        self.check(info)
        self.assertIn("step1-loss", info)
        self.assertIn("residue", info)

    def test_search(self):
        res = SR.search(self.Q, [self.lib], n=3)
        info = VC.search_disclosure(res, res["hits"], "en")
        self.check(info)
        self.assertIn("hqi1", info)

    def test_mixture(self):
        res = SR.mixture(self.Q, [self.lib], 2)
        self.assertTrue(res["combos"])
        for combo in res["combos"][:2]:
            self.check(VC.mixture_disclosure(combo, "de"))

    def test_kinetics(self):
        runs = [RD.load_bytes(d, n)[0] for d, n in SY.make("kinetik")]
        res = KI.run_all(runs, 300.0, 600.0, {"t_target_h": 1000}, "de")
        info = VC.kinetics_disclosure(res, "de")
        self.check(info)
        self.assertTrue(any(k.startswith("ea-") for k in info))

    def test_page_registers_its_canvas_labels(self):
        page = (ROOT / "tga" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("Lab.addResultSpots(resultSpots)", page)
        self.assertIn("spot: { key: `step${s.no}-loss` }", page)


if __name__ == "__main__":
    unittest.main()
