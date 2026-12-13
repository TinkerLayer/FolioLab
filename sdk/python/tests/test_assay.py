"""Content determination (labcalc.assay) and the statistics of a series (labcalc.stats). Synthetic data; the expected
numbers are worked out in the comments from the amounts, not with the code under test."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labcalc import assay as A  # noqa: E402
from labcalc import chem as C  # noqa: E402
from labcalc import expr as E  # noqa: E402
from labcalc import stats as ST  # noqa: E402
from labcalc import titration_known as TK  # noqa: E402

IODO = "Cu^2+ + I^- -> CuI + I2\nI2 + S2O3^2- -> I^- + S4O6^2-"
TITR = {"analyte": "Cu", "titrant": "Na2S2O3", "equations": IODO, "c": "0,1", "V_stock": 250, "V_aliquot": 25, "m_sample": 2.5,
        "runs": [{"V": "29,50"}, {"V": "29,60"}, {"V": "29,55"}]}
GRAV = {"kind": "gravimetry", "analyte": "Ni", "form": "Ni(C4H7N2O2)2", "m_sample": 0.5, "runs": [{"tare": 25, "gross": 25.3}, {"gross": 0.31}]}


def M(f):
    return C.molar_mass(f)["M"]


class Ratio(unittest.TestCase):
    def check(self, eqs, analyte, titrant, want, links=None):
        r = A.ratio(eqs, analyte, titrant)
        self.assertEqual(r["text"], want, (eqs, analyte))
        if links is not None:
            self.assertEqual(r["links"], links)
        return r

    def test_chains(self):
        self.check(IODO, "Cu", "Na2S2O3", "1", ["I₂"])                        # 2 Cu : 1 I2 : 2 S2O3
        self.check("IO3^- + I^- + H^+ -> I2 + H2O; I2 + S2O3^2- -> I^- + S4O6^2-", "KIO3", "Na2S2O3", "1/6", ["I₂"])
        # Winkler: O2 -> 2 MnO(OH)2 -> 2 I2 -> 4 S2O3
        self.check("Mn(OH)2 + O2 -> MnO(OH)2; MnO(OH)2 + I^- + H^+ -> Mn^2+ + I2 + H2O; I2 + S2O3^2- -> I^- + S4O6^2-", "O2", "Na2S2O3", "1/4")
        self.check("Cu + H^+ + NO3^- -> Cu^2+ + NO2 + H2O;" + IODO, "Cu", "Na2S2O3", "1", ["Cu²⁺", "I₂"])

    def test_single_equations(self):
        self.check("MnO4^- + Fe^2+ + H^+ -> Mn^2+ + Fe^3+ + H2O", "Fe", "KMnO4", "5")
        self.check("MnO4^- + Fe^2+ + H^+ -> Mn^2+ + Fe^3+ + H2O", "Fe2O3", "KMnO4", "5/2")          # two Fe per formula
        self.check("MnO4^- + C2O4^2- + H^+ -> Mn^2+ + CO2 + H2O", "Na2C2O4", "KMnO4", "5/2")
        self.check("HC8H4O4^- + OH^- -> C8H4O4^2- + H2O", "KHC8H4O4", "NaOH", "1")
        for eq in ("H2SO4 + NaOH -> Na2SO4 + H2O", "H^+ + OH^- -> H2O"):
            self.check(eq, "H2SO4", "NaOH", "1/2")

    def test_wrong_order_is_refused(self):
        # iodide would link the two equations the wrong way round and give 1/2 instead of 1
        with self.assertRaisesRegex(A.AssayError, "Reihenfolge des Versuchs"):
            A.ratio(";".join(reversed(IODO.split("\n"))), "Cu", "Na2S2O3")

    def test_messages(self):
        for eqs, a, t, msg in (("", "Cu", "I^-", "missing"), ("Cu^2+ + I^-", "Cu", "I^-", "arrow"), ("1 Cu^2+ + 3 I^- -> 1 CuI + 1 I2", "Cu", "I^-", "not balanced for charge; balanced: 2 Cu"),
                               ("Fe + O2 -> Fe2O3", "Cu", "O2", "does not occur"), ("Cu + HNO3 -> Cu(NO3)2 + NO2 + H2O;" + IODO, "Cu", "Na2S2O3", "not connected"),
                               ("Cu^2+ + I^- -> CuI + I2", "", "I^-", "Analyte is missing"), ("Cu^2+ + I^- -> CuI + I2", "Cu", "Cu^2+", "same substance")):
            with self.subTest(eqs=eqs, a=a), self.assertRaisesRegex(C.ChemError, msg):
                A.ratio(eqs, a, t, "en")

    def test_gravimetric_factor(self):
        self.assertAlmostEqual(A.grav_factor("Ni", "Ni(C4H7N2O2)2")["F"], 58.693 / 288.917, places=7)            # 0.2031
        for a, f, n in (("S", "BaSO4", 1), ("Fe", "Fe2O3", 2), ("P2O5", "Mg2P2O7", 1), ("KCl", "AgCl", 1), ("Al", "Al(C9H6NO)3", 1)):
            self.assertAlmostEqual(A.grav_factor(a, f)["F"], n * M(a) / M(f), places=12)
        with self.assertRaisesRegex(C.ChemError, "folgt nicht aus den Formeln"):
            A.grav_factor("Cu", "AgCl")
        self.assertAlmostEqual(A.grav_factor("Cl", "AgCl", "Ag^+ + Cl^- -> AgCl")["F"], M("Cl") / M("AgCl"), places=12)


class Evaluation(unittest.TestCase):
    def test_iodometry(self):
        r = A.evaluate(TITR)
        # 29.55 mL · 0.1 mol/L = 2.955 mmol in the aliquot, ten times that in the sample
        self.assertAlmostEqual(r["mean_n"], 29.55, places=10)
        self.assertAlmostEqual(r["mean"], 100 * 29.55e-3 * 63.546 / 2.5, places=10)
        self.assertEqual((r["quantity"], r["unit"], r["stats"]["n"]), ("w", "%", 3))
        self.assertAlmostEqual(r["stats"]["s"], 0.05 * 2.54184, places=9)                          # s(V) = 0.05 mL
        self.assertAlmostEqual(r["stats"]["ci"], 4.302653 * r["stats"]["s"] / math.sqrt(3), places=6)

    def test_titre_and_blank(self):
        r = A.evaluate({**TITR, "titer": "0,995", "blank": "0,05"})
        self.assertAlmostEqual(r["mean_n"], 10 * 0.0995 * 29.5, places=9)

    def test_volume_sample_and_no_sample(self):
        q = {"analyte": "HCl", "titrant": "NaOH", "equations": "HCl + NaOH -> NaCl + H2O", "c": 0.1, "runs": [{"V": 20}]}
        r = A.evaluate({**q, "V_sample": 25})
        self.assertEqual(r["quantity"], "c")
        self.assertAlmostEqual(r["mean"], 0.08)                                                    # 2 mmol / 25 mL
        self.assertAlmostEqual(r["mean_beta"], 0.08 * M("HCl"))
        n = A.evaluate(q)
        self.assertEqual((n["quantity"], n["unit"]), ("n", "mmol"))
        self.assertAlmostEqual(n["mean"], 2.0)

    def test_back_titration(self):
        q = {"method": "back", "analyte": "NH3", "excess": "H2SO4", "titrant": "NaOH", "equations": "NH3 + H2SO4 -> (NH4)2SO4",
             "equations_back": "H2SO4 + NaOH -> Na2SO4 + H2O", "c_excess": 0.05, "V_excess": 50, "c": 0.1, "m_sample": 1, "runs": [{"V": 20}]}
        r = A.evaluate(q)
        # 2.5 mmol H2SO4, 2.0 mmol NaOH take back 1.0 mmol; 1.5 mmol H2SO4 bound 3.0 mmol NH3
        self.assertAlmostEqual(r["mean_n"], 3.0, places=12)
        blank = A.evaluate({**q, "c_excess": "", "V_excess": "", "blank": 50})                     # 5 mmol NaOH = 2.5 mmol H2SO4
        self.assertAlmostEqual(blank["mean_n"], 3.0, places=12)
        both = A.evaluate({**q, "blank": 45})
        self.assertIn("Blindversuch", both["checks"][0]["text"])
        with self.assertRaisesRegex(C.ChemError, "verbraucht das ganze Reagenz"):
            A.evaluate({**q, "runs": [{"V": 50}]})
        with self.assertRaisesRegex(C.ChemError, "Konzentration und Volumen"):
            A.evaluate({**q, "c_excess": ""})

    def test_gravimetry(self):
        r = A.evaluate(GRAV)
        F = 58.693 / 288.917
        self.assertAlmostEqual(r["F"], F, places=12)
        self.assertAlmostEqual(r["runs"][0]["y"], 100 * 0.3 * F / 0.5, places=9)
        self.assertAlmostEqual(r["mean"], 100 * 0.305 * F / 0.5, places=9)
        b = A.evaluate({**GRAV, "blank_mg": 1})
        self.assertAlmostEqual(b["mean"], 100 * 0.304 * F / 0.5, places=9)

    def test_constant_mass(self):
        runs = [{"tare": "25,0000 25,0001", "gross": "25,3005; 25,3000"}, {"tare": 25, "gross": "25,3001 25,3000"}]
        r = A.evaluate({**GRAV, "runs": runs})
        self.assertEqual([x["constant"] for x in r["runs"]], [False, True])
        self.assertIn("Keine Massenkonstanz bei 1:", r["checks"][0]["text"])
        self.assertAlmostEqual(r["runs"][0]["x"], 0.2999, places=9)                                # the last weighing counts
        self.assertEqual(A.evaluate({**GRAV, "runs": runs, "tol_mg": 0.5})["checks"], [])

    def test_standardisation(self):
        eq = "IO3^- + I^- + H^+ -> I2 + H2O; I2 + S2O3^2- -> I^- + S4O6^2-"
        m = 0.5 * M("KIO3") / 1000                                                                 # 0.5 mmol KIO3 = 3 mmol S2O3
        q = {"kind": "standard", "analyte": "KIO3", "titrant": "Na2S2O3", "equations": eq, "c": 0.1, "runs": [{"V": 30.3, "m": m}]}
        r = A.evaluate(q)
        self.assertAlmostEqual(r["mean"], 3 / 30.3, places=12)
        self.assertAlmostEqual(r["titer"], 3 / 30.3 / 0.1, places=12)
        self.assertAlmostEqual(A.evaluate({**q, "purity": 99})["mean"], 0.99 * 3 / 30.3, places=12)
        sol = {**q, "c_sample": 0.02, "V_sample": 25, "runs": [{"V": 30.3}]}
        self.assertAlmostEqual(A.evaluate(sol)["mean"], 3 / 30.3, places=12)
        # the titre goes back into a determination
        self.assertAlmostEqual(A.evaluate({**TITR, "titer": r["titer"]})["mean_n"], 295.5 * 3 / 30.3, places=9)

    def test_excluded_runs(self):
        runs = [*TITR["runs"], {"V": 31, "off": True}]
        r = A.evaluate({**TITR, "runs": runs})
        self.assertAlmostEqual(r["mean_n"], 29.55, places=10)
        self.assertEqual(len(r["runs"]), 4)
        self.assertIn("Von Hand ausgeschlossen: 4", r["notes"][0])
        with self.assertRaisesRegex(C.ChemError, "Alle Bestimmungen"):
            A.evaluate({**TITR, "runs": [{"V": 30, "off": True}]})

    def test_outlier_is_marked_and_kept(self):
        r = A.evaluate({**TITR, "runs": [{"V": v} for v in (29.50, 29.60, 29.55, 31.0)]})
        self.assertTrue(r["outliers"]["grubbs"]["flag"] and r["outliers"]["dixon"]["flag"])
        self.assertIn("Bestimmung 4 ist nach Grubbs und Dixon ein Ausreisser", r["checks"][0]["text"])
        self.assertEqual(r["stats"]["n"], 4)

    def test_reference_value(self):
        d = A.evaluate({**TITR, "reference": 75})["reference"]
        self.assertAlmostEqual(d["recovery"], 100 * 75.111372 / 75, places=9)
        self.assertAlmostEqual(d["t"], 0.111372 / (0.05 * 2.54184 / math.sqrt(3)), places=6)
        self.assertTrue(d["agrees"])
        self.assertFalse(A.evaluate({**TITR, "reference": 70})["reference"]["agrees"])

    def test_reagent_excess(self):
        r = A.evaluate({**TITR, "reagents": [{"species": "KI", "value": 2, "unit": "g"}]})
        e = r["reagents"][0]
        self.assertAlmostEqual(e["need"], 2 * 2.96, places=10)                                     # 4 I⁻ per 2 Cu²⁺, largest run
        self.assertAlmostEqual(e["factor"], 2000 / M("KI") / 5.92, places=10)
        self.assertEqual((e["over"], r["checks"]), ([], []))

    def test_more_found_than_the_reagent_converts(self):
        """5 mmol KI turn over 2.5 mmol Cu²⁺; 2.95 to 2.96 mmol were found, so the content is too high and not too low."""
        q = {**TITR, "reagents": [{"species": "KI", "value": 10, "unit": "mL", "c": 0.5}]}
        for lang, high, low in (("de", "zu gross", "zu klein"), ("en", "too high", "too low")):
            t = A.evaluate(q, lang)["checks"][0]["text"]
            self.assertIn(high, t)
            self.assertNotIn(low, t)
            self.assertIn("1, 2, 3", t)
        # precipitate: 2 mmol DMG give 1 mmol complex = 0.2889 g; only the second run holds more, and it is named
        g = {**GRAV, "equations": "Ni^2+ + C4H8N2O2 -> Ni(C4H7N2O2)2 + H^+", "reagents": [{"species": "C4H8N2O2", "value": 2, "unit": "mmol"}],
             "runs": [{"name": "A", "gross": "0,2500"}, {"name": "B", "gross": "0,3000"}]}
        r = A.evaluate(g)
        self.assertEqual(r["reagents"][0]["over"], ["B"])
        self.assertTrue(any("Bestimmung B: gefunden ist mehr Ni" in c["text"] and "Feuchte" in c["text"] for c in r["checks"]))
        off = A.evaluate({**g, "runs": [g["runs"][0], {**g["runs"][1], "off": True}]})
        self.assertFalse([c for c in off["checks"] if "gefunden ist mehr" in c["text"]])            # only runs that count

    def test_reagent_that_is_hardly_enough(self):
        """A shortage shows as an excess close to 1 (the reagent limits what is found), or against the expected content."""
        r = A.evaluate({**TITR, "reagents": [{"species": "KI", "value": 5.95, "unit": "mmol"}]})
        self.assertIn("kaum Überschuss", r["checks"][0]["text"])
        r = A.evaluate({**TITR, "reference": 90, "reagents": [{"species": "KI", "value": 6.5, "unit": "mmol"}]})
        e = r["reagents"][0]
        self.assertAlmostEqual(e["need_ref"], 2 * 0.9 * 2.5 / M("Cu") * 1000 / 10, places=10)
        self.assertAlmostEqual(e["factor_ref"], 6.5 / e["need_ref"], places=12)
        self.assertTrue(any("reichen für den Sollwert nicht" in c["text"] and "zu klein" in c["text"] for c in r["checks"]))
        # the same amount for a concentration and for a bare amount
        base = {k: v for k, v in TITR.items() if k != "m_sample"}
        kI = [{"species": "KI", "value": 20, "unit": "mmol"}]
        self.assertAlmostEqual(A.evaluate({**base, "reference": 0.3, "V_sample": 100, "reagents": kI})["reagents"][0]["need_ref"], 2 * 0.3 * 100 / 10, places=12)
        self.assertAlmostEqual(A.evaluate({**base, "reference": 30, "reagents": kI})["reagents"][0]["need_ref"], 2 * 30 / 10, places=12)

    def test_wide_scatter(self):
        q = {**TITR, "runs": [{"V": 20}, {"V": 30}]}                                               # s_r = 100·√50/25 = 28.3 %
        t = A.evaluate(q)["checks"][0]["text"]
        for w in ("streuen stark", "28 %", "Grenze 2 %", "1,5fache", "Aus zwei Werten"):
            self.assertIn(w, t)
        self.assertIn("scatter widely", A.evaluate(q, "en")["checks"][0]["text"])
        self.assertEqual(A.evaluate({**q, "max_rsd": 30})["checks"], [])
        self.assertEqual(A.evaluate(TITR)["checks"], [])
        with self.assertRaisesRegex(C.ChemError, "Grenze der Streuung"):
            A.evaluate({**TITR, "max_rsd": 0})

    def test_digits_as_typed(self):
        for s, want in (("1,5", (2, 1)), ("1,50", (3, 2)), ("250", (3, 0)), ("0,0275", (3, 4)), ("246.81", (5, 2)), (" 2 ", (1, 0)), ("", None), (None, None), ("1e-3", None), (".", None)):
            self.assertEqual(A.typed(s), want, s)
        r = A.evaluate({**GRAV, "m_sample": "0,5", "runs": [{"name": "A", "tare": "25,1 25,12", "gross": "25,4201"}, {"gross": "0,31", "m": "0,50"}]})
        self.assertEqual(r["digits"]["m_s"], 1)
        self.assertEqual([x["digits"]["x"][1] for x in r["runs"]], [4, 2])
        self.assertEqual([x["digits"]["m_s"] for x in r["runs"]], [(1, 1), (2, 2)])
        self.assertEqual([x["name"] for x in r["runs"]], ["A", "2"])
        with self.assertRaisesRegex(C.ChemError, "Bestimmung A, Auswaage"):
            A.evaluate({**GRAV, "runs": [{"name": "A", "gross": "x"}]})

    def test_bad_input(self):
        for ch, msg in (({"c": ""}, "Konzentration des Titranten fehlt"), ({"c": -1}, "grösser als 0"), ({"c": "abc"}, "keine Zahl"), ({"runs": []}, "Noch keine Messwerte"),
                        ({"V_aliquot": ""}, "beide Volumen"), ({"V_aliquot": 300}, "grösser als die Probelösung"), ({"runs": [{"V": 1}], "blank": 2}, "nicht grösser als der Blindwert"),
                        ({"ratio": "x"}, "kein Verhältnis"), ({"ratio": "0"}, "grösser als 0"), ({"m_sample": "", "runs": [{"V": 20, "m": 1}, {"V": 20}]}, "Einwaage fehlt bei einem Teil")):
            with self.subTest(ch=ch), self.assertRaisesRegex(C.ChemError, msg):
                A.evaluate({**TITR, **ch})
        with self.assertRaisesRegex(C.ChemError, "nicht grösser als die Tara"):
            A.evaluate({**GRAV, "runs": [{"tare": 25, "gross": 24}]})
        self.assertIn("über 100", A.evaluate({**TITR, "m_sample": 1})["checks"][0]["text"])

    def test_manual_ratio(self):
        r = A.evaluate({**TITR, "equations": "", "ratio": "1/2"})
        self.assertEqual(r["ratio"]["how"], "manual")
        self.assertAlmostEqual(r["mean_n"], 29.55 / 2, places=10)

    def test_total(self):
        rs = [A.evaluate(TITR), A.evaluate({**GRAV, "m_sample": 0.25})]
        t = A.total(rs)
        self.assertAlmostEqual(t["sum"], rs[0]["mean"] + rs[1]["mean"])
        self.assertAlmostEqual(t["sum"] + t["rest"], 100)
        self.assertIsNone(A.total([rs[0], rs[0]]))                                                 # the same analyte twice is no sum
        self.assertIsNone(A.total([rs[0], {"error": "x"}]))


class Model(unittest.TestCase):
    """value() is the formula of the uncertainty budget: exact at the inputs, and with the right slopes."""

    def slopes(self, req):
        p = A.setup(req)
        x0 = {i["name"]: i["value"] for i in A.inputs(p)}
        y0 = A.value(p, x0)
        self.assertAlmostEqual(y0, A.evaluate(req)["mean"], places=10)
        out = {}
        for k, v in x0.items():
            h = 1e-6 * v
            out[k] = (A.value(p, {**x0, k: v + h}) - A.value(p, {**x0, k: v - h})) / (2 * h) * v / y0
        return out

    def test_relative_sensitivities(self):
        s = self.slopes({**TITR, "blank": 0.55})
        for k, w in {"c_T": 1, "V_s": 1, "V_a": -1, "m_s": -1, "V": 29.55 / 29.0, "V_b": -0.55 / 29.0}.items():
            self.assertAlmostEqual(s[k], w, places=6, msg=k)
        g = self.slopes({**GRAV, "runs": [{"tare": 25, "gross": 25.3}, {"tare": 24, "gross": 24.3}], "blank_mg": 1})
        for k, w in {"m_g": 24.8 / 0.299, "m_t": -24.5 / 0.299, "m_b": -0.001 / 0.299, "m_s": -1}.items():
            self.assertAlmostEqual(g[k], w, places=4, msg=k)


class Statistics(unittest.TestCase):
    def test_outliers_agree_with_the_tests(self):
        for xs in ([1.0, 1.1, 0.9, 5.0], [29.5, 29.6, 29.55, 29.52], [0.189, 0.167, 0.187, 0.183, 0.186, 0.182, 0.181, 0.184, 0.181, 0.177]):
            o = ST.outliers(xs)
            g, d = ST.grubbs(xs, iterate=False), ST.dixon(xs)
            self.assertEqual(o["grubbs"]["flag"], bool(g))
            self.assertEqual(o["dixon"]["flag"], bool(d))
            if g:
                self.assertEqual(o["grubbs"]["i"], g[0]["i"])
                self.assertAlmostEqual(o["grubbs"]["G"], g[0]["G"], places=12)
            if d:
                self.assertEqual((o["dixon"]["i"], o["dixon"]["crit"]), (d[0]["i"], d[0]["crit"]))

    def test_where_no_test_applies(self):
        self.assertEqual([ST.outliers(x)["grubbs"] for x in ([], [1, 2], [2, 2, 2, 2])], [None] * 3)
        self.assertIsNone(ST.outliers(list(range(11)))["dixon"])

    def test_note(self):
        self.assertEqual(ST.outlier_note(ST.outliers([1, 1.1, 0.9, 1.0]), "abcd"), "")
        self.assertIn("d is an outlier according to Grubbs and Dixon", ST.outlier_note(ST.outliers([1, 1.1, 0.9, 9]), "abcd", "en"))

    def test_scatter_note(self):
        st = ST.summary([20, 30])
        self.assertIn("1.5 times the smallest", ST.scatter_note(st, lang="en"))
        for x in (None, ST.summary([]), ST.summary([1]), ST.summary([1, 1]), ST.summary([1, 1.01]), ST.summary([-1, 1])):
            self.assertEqual(ST.scatter_note(x), "")
        self.assertNotIn("fache", ST.scatter_note(ST.summary([-1, 3])))
        checks = []
        TK._mark(checks, TK.stats([0.1, 0.12]), ["1", "2"], "de")                                  # the titration tool says the same
        self.assertIn("streuen stark", checks[0]["text"])

    def test_titration_runs_use_the_same_statistics(self):
        s = TK.stats([0.1, 0.11, 0.105])
        self.assertAlmostEqual(s["ci95"], ST.summary([0.1, 0.11, 0.105])["ci"], places=15)
        self.assertAlmostEqual(TK.t95(40), 2.021075, places=5)                                     # used to fall back to 1.96 from 31 on
        r = TK.endpoints_unknown("NaOH", 0.1, 25, [10, 10.1, 10.05, 14], pH_end=8.2)
        self.assertTrue(any("Endvolumen 4 (14,00 mL) ist nach Grubbs" in c["text"] for c in r["known"]["checks"]))


class Calculator(unittest.TestCase):
    def test_functions(self):
        ev = lambda s: float(E.evaluate(E.parse(s), E.Ctx()))                       # noqa: E731
        self.assertAlmostEqual(ev('gravfactor("Cl", "AgCl")'), M("Cl") / M("AgCl"), places=12)
        self.assertAlmostEqual(ev('29.5*eqratio("%s", "Cu", "Na2S2O3")' % IODO.replace("\n", "; ")), 29.5, places=12)
        with self.assertRaises(E.CalcError):                                        # only with formulas in quotation marks
            ev("gravfactor(1, 2)")


if __name__ == "__main__":
    unittest.main()