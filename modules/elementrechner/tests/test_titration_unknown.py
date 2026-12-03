"""Titration of an unknown sample: from key values or a measured series to candidates. The measurements are generated with
the forward model, so the right answer is known."""
import base64
import math
import random
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parents[1] / "sdk" / "python"), str(ROOT)]

import matplotlib  # noqa: E402
matplotlib.use("Agg")

from elementrechner import bundle as B  # noqa: E402
from labcalc import acidbase as AB, substances as SUB, titration_unknown as U  # noqa: E402
from laboptional import skip_unless  # noqa: E402


def forward(analyte, titrant, c, Vf=60, V0=25):
    r = AB.titration(analyte, V0, titrant, c, Vf, n=321)
    e = r["equivalence"]
    return [x["V"] for x in e], [x["pH"] for x in e], r["points"][0][1], r["points"][-1][1]


def series(analyte, titrant, c, Vmax, n, noise=0.0, seed=1, V0=25):
    base = [AB.component(t, float(x)) for t, x in AB.parse_mixture(analyte)]
    tit = AB.component(titrant, 1.0)
    rnd = random.Random(seed)
    out, V, step = [], 0.0, Vmax / n
    while V <= Vmax:
        f0, ft = V0 / (V0 + V), V / (V0 + V)
        comps = [U._scaled(b, f0) for b in base] + [U._scaled(tit, c * ft)]
        out.append([round(V, 3), round(AB.solve(comps, 13.995) + rnd.gauss(0, noise), 3)])
        V += step * rnd.uniform(0.6, 1.4)
    return out


def top(result):
    return result["unknown"]["candidates"][0]


class KeyValues(unittest.TestCase):
    def check(self, analyte, titrant, c, want, ceq):
        V, P, p0, pf = forward(analyte, titrant, c)
        r = U.analyse(titrant, c, 25, [V[0]], pH0=p0, pHeq=[P[0]], pHf=pf, Vf=60)
        self.assertIn(want, top(r)["name"])
        self.assertEqual(top(r)["rating"], "good")
        self.assertAlmostEqual(r["unknown"]["c_eq"], ceq, places=3)
        self.assertGreater(len(r["points"]), 50)

    def test_acetic_acid(self):
        self.check("0,1 M CH3COOH", "NaOH", 0.1, "Essigsäure", 0.1)

    def test_benzoic_acid(self):
        self.check("0,02 M C6H5COOH", "NaOH", 0.05, "Benzoesäure", 0.02)

    @skip_unless("pka")                                  # the pKa of NH4+ comes from the optional IUPAC data
    def test_ammonia_with_acid(self):
        self.check("0,1 M NH3", "HCl", 0.1, "Ammoniak", 0.1)

    def test_strong_acid_is_named_as_a_group(self):
        self.check("0,1 M HCl", "NaOH", 0.1, "Starke", 0.1)

    @skip_unless("pka")                                  # so do the pKa values of phosphoric acid
    def test_phosphoric_acid_two_turning_points(self):
        V, P, p0, pf = forward("0,05 M H3PO4", "NaOH", 0.1)
        r = U.analyse("NaOH", 0.1, 25, V[:2], pH0=p0, pHeq=P[:2], pHf=pf, Vf=60)
        self.assertIn("Phosphorsäure", top(r)["name"])

    def test_turning_point_alone_gives_a_curve_but_no_names(self):
        r = U.analyse("NaOH", 0.1, 25, 25)
        self.assertEqual(r["unknown"]["candidates"], [])
        self.assertAlmostEqual(r["unknown"]["c_eq"], 0.1)
        self.assertTrue(r["points"])

    def test_final_ph_without_volume_finds_the_volume(self):
        r = U.analyse("NaOH", 0.1, 25, 25, pH0=2.88, pHeq=8.73, pHf=12.2)
        self.assertTrue(r["unknown"]["Vf_derived"])
        self.assertGreater(r["unknown"]["Vf"], 25)

    @skip_unless("pka")
    def test_blank_turning_point_ph_keeps_its_place(self):
        V, P, p0, pf = forward("0,05 M H3PO4", "NaOH", 0.1)
        r = U.analyse("NaOH", 0.1, 25, f"{V[0]};{V[1]}", pH0=p0, pHeq=f";{P[1]}", pHf=pf, Vf=60)
        eq = r["equivalence"]
        self.assertIsNone(eq[0]["measured"])
        self.assertAlmostEqual(eq[1]["measured"], P[1], places=3)

    def test_refusals(self):
        with self.assertRaises(AB.AcidBaseError):
            U.analyse("NaCl", 0.1, 25, 25, pH0=3)
        with self.assertRaises(AB.AcidBaseError):
            U.analyse("NaOH", 0.1, 25, "25;12", pH0=3)

    def test_measurements_that_fit_nothing_get_no_good_match(self):
        r = U.analyse("NaOH", 0.1, 25, 25, pH0=9, pHeq=5, pHf=2, Vf=50)
        self.assertFalse([c for c in r["unknown"]["candidates"] if c["rating"] == "good"])
        self.assertTrue(r["unknown"]["checks"])


class Series(unittest.TestCase):
    def test_noisy_series_finds_turning_point_and_substance(self):
        pts = series("0,1 M acetic acid", "NaOH", 0.1, 45, 40, noise=0.03)
        r = U.analyse("NaOH", 0.1, 25, "", points=pts, series_name="probe")
        u = r["unknown"]
        self.assertTrue(u["series"] and u["turn_auto"])
        self.assertEqual(u["series_n"], len(pts))
        self.assertEqual(len(u["V_turn"]), 1)
        self.assertLess(abs(u["V_turn"][0] - 25), 0.3)
        names = [c["name"] for c in u["candidates"]]
        pka = [c["pKa"][0] for c in u["candidates"] if c["pKa"]]
        self.assertIn("Essigsäure", names)
        self.assertLess(abs(pka[0] - 4.76), 0.15)

    def test_strong_acid_series_ranks_the_group_first(self):
        pts = series("0,1 M HCl", "NaOH", 0.1, 45, 40, noise=0.03)
        self.assertIn("Starke", top(U.analyse("NaOH", 0.1, 25, "", points=pts))["name"])

    def test_detected_turning_point_ph_is_not_called_measured(self):
        pts = series("0,04 M benzoic acid", "NaOH", 0.1, 25, 40)
        r = U.analyse("NaOH", 0.1, 25, "", points=pts)
        self.assertTrue(all(e["measured"] is None for e in r["equivalence"]))

    def test_unusable_series_is_refused(self):
        for bad in ([[1, 2]], [["a", "b"]] * 10):
            with self.assertRaises(AB.AcidBaseError):
                U.analyse("NaOH", 0.1, 25, "", points=bad)

    def test_flat_series_has_no_turning_point(self):
        self.assertEqual(U.turning_points([(float(i), 3 + 0.01 * i) for i in range(30)]), [])

    @staticmethod
    def _sig(V, v0, w):
        return 1 / (1 + math.exp(-(V - v0) / w))

    def test_additions_made_densely_around_the_jump(self):
        """Lab practice: 0.1 mL steps only around the end point. The median slope is then high (the jump is only 1.9 times
        it), which once hid the turning point."""
        pts = [(round(2 + 0.1 * k, 2), 3.3 + 3 * self._sig(2 + 0.1 * k, 3.4, 0.3)) for k in range(22)]
        tp = U.turning_points(pts)
        self.assertEqual(len(tp), 1)
        self.assertAlmostEqual(tp[0]["V"], 3.4, delta=0.05)
        r = U.analyse("NaOH", 0.1, 25, "", points=[list(p) for p in pts])
        self.assertAlmostEqual(r["unknown"]["V_turn"][0], 3.4, delta=0.05)

    def test_coarse_steps_with_two_soft_jumps(self):
        """0.5 mL steps over two gentle jumps (a measured curve of a two-step acid): both turning points, none in between."""
        pts = [(0.5 * k, 2.7 + 2.6 * self._sig(0.5 * k, 3.7, 0.6) + 5.5 * self._sig(0.5 * k, 8.8, 1.0)) for k in range(25)]
        tp = [t["V"] for t in U.turning_points(pts)]
        self.assertEqual(len(tp), 2)
        self.assertAlmostEqual(tp[0], 3.7, delta=0.15)
        self.assertAlmostEqual(tp[1], 8.8, delta=0.15)


class Names(unittest.TestCase):
    def test_pretty_formula(self):
        self.assertEqual(U._pretty_formula("C12H17N4OS^+"), "C₁₂H₁₇N₄OS⁺")
        self.assertEqual(U._pretty_formula("CO3^2-"), "CO₃²⁻")

    def test_condensed_formula_picks_the_acid(self):
        keys = SUB.isomers_of("C7H6O2")
        self.assertGreater(len(keys), 1)
        first = SUB.prefer_group(keys, "C6H5COOH")[0]
        self.assertIn("Benzoe", SUB.molecules()[first].get("name_de", "") or str(SUB.molecules()[first]))

    def test_unique_name_has_no_isomers(self):
        self.assertEqual(SUB.isomers_of("Essigsäure"), [])


class Report(unittest.TestCase):
    def pieces(self, ti, lang="de"):
        r = B.build({"state": {"titration": ti}}, lang=lang)
        return r, {(p.get("kind"), p.get("id")): p for p in r["items"] if p.get("id")}

    @staticmethod
    def text(r, p):
        return base64.b64decode(r["files"][p["file"]]).decode("utf-8")

    def test_minimal_inputs(self):
        for lang in ("de", "en"):
            r, by = self.pieces({"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "Veq": "25", "pH0": 2.88, "pHeq": "8.72",
                                 "pHf": 12.6, "Vf": 60, "T": 25}, lang)
            for key in (("text", "titration"), ("table", "titration-kandidaten")):
                body = self.text(r, by[key])
                self.assertFalse(re.findall(r"\{\{|\}\}|\{(?:n|ceq|names|pts|pl|V0|t|c|pk|rms|what|name)\}", body), key)
            self.assertIn("\\raggedright", self.text(r, by["table", "titration-kandidaten"]))

    def test_series_keeps_its_data(self):
        pts = series("0,04 M benzoic acid", "NaOH", 0.1, 25, 30)
        r, by = self.pieces({"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "Veq": "", "T": 25, "points": pts,
                             "series_name": "probe", "show": []})
        self.assertEqual(len(self.text(r, by["data", "titration-messreihe"]).strip().splitlines()), len(pts) + 1)

    def test_known_substance(self):
        """Known substance, unknown concentration: page call, report text, figure and values for a curve and for end points."""
        from labcalc import titration_known as TK
        from elementrechner import analysis as AN
        PK = "2.15; 7.20; 12.35"
        m, *_ = TK._setup("H3PO4", "NaOH", 0.1, 20, PK, 25, "en")
        at = m.pH_at(0.05)
        pts = [[0.5 * i, round(at(0.5 * i), 3)] for i in range(56)]
        for ti in ({"mode": "known", "sample": "H3PO4", "pka": PK, "titrant": "NaOH", "c": 0.1, "V0": 20, "Va": 10, "points": pts, "series_name": "1J"},
                   {"mode": "known", "sample": "H3PO4", "pka": PK, "titrant": "NaOH", "c": 0.1, "V0": 20, "ends": "19.1; 19.3; 19.0",
                    "indicator": "phenolphthalein"}):
            out = AN.titration_call(ti, "en")
            self.assertAlmostEqual(out["known"]["c"], 0.05, delta=0.002)
            for lang in ("de", "en"):
                r, by = self.pieces(ti, lang)
                body = self.text(r, by["text", "titration"])
                self.assertIn("H3PO4", body)
                self.assertNotRegex(body, r"\{[a-z_]+\[|\{f\(|None")         # no unfilled placeholder or missing value
                self.assertIn("\\cite{", body)
                self.assertIn(("figure", "titration"), by)
        r, by = self.pieces({**ti, "ends": None, "points": pts, "series_name": "1J"})
        self.assertIn(("data", "titration-messreihe"), by)
        self.assertIn("pK$_{\\mathrm{a}2}$", self.text(r, by["text", "titration"]))      # pKa from the buffer region

    def test_unknown_end_points(self):
        """Unknown sample, indicator end points only: equivalents per run, candidates, report text and values."""
        from elementrechner import analysis as AN
        ti = {"mode": "known", "sample": "", "titrant": "HCl", "c": 0.01, "V0": 25, "ends": "5.0; 5.05; 4.95", "pHend": 8.2,
              "indicator": "phenolphthalein"}
        out = AN.titration_call(ti, "en")
        self.assertTrue(out["known"]["unknown"])
        self.assertAlmostEqual(out["known"]["c"], 0.002, places=8)
        for lang in ("de", "en"):
            r, by = self.pieces(ti, lang)
            body = self.text(r, by["text", "titration"])
            self.assertIn("HCl", body)
            self.assertNotRegex(body, r"\{[a-z_]+\[|\{f\(|None")
            self.assertIn(("figure", "titration"), by)


if __name__ == "__main__":
    unittest.main()
