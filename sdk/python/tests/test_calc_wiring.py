"""Shared wiring: English wording of the equilibrium and thermochemistry messages (labmsg) and the uncertainty of an own
constant inside `labcalc.uncertainty` itself (evaluate, gum_rows, methods paragraph of to_report)."""
import math
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np                              # noqa: E402

import labbundle as LBN                          # noqa: E402
import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
import labmsg                                    # noqa: E402
from labcalc import equilibrium as EQ            # noqa: E402
from labcalc import materials as MT              # noqa: E402
from labcalc import substances as SB             # noqa: E402
from labcalc import thermo as TH                 # noqa: E402
from labcalc import uncertainty as UN            # noqa: E402
from labcalc import units as U                   # noqa: E402


class CalcMessages(unittest.TestCase):
    def test_equilibrium_messages(self):
        en = labmsg.calc_en
        self.assertEqual(en("Hinreaktion (Q < K)"), "forward reaction (Q < K)")
        self.assertEqual(en("Rückreaktion (Q > K)"), "reverse reaction (Q > K)")
        self.assertEqual(en("Gleichgewicht"), "equilibrium")
        self.assertEqual(en("Gleichgewicht ist erreicht"), "Gleichgewicht ist erreicht")      # only the exact word
        self.assertEqual(en(EQ.direction(0.0, 5.0)), "forward reaction (Q < K)")
        self.assertEqual(en(EQ.direction(5.0, 0.0)), "reverse reaction (Q > K)")
        self.assertEqual(en(EQ.direction(1.0, 1.0)), "equilibrium")

    def test_every_message_the_solver_gives_has_an_english_wording(self):
        sp = [{"name": "A", "nu": -1, "phase": "g", "n0": 1.0}, {"name": "B", "nu": 1, "phase": "g", "n0": 0.0}]
        for lnK in (60.0, -60.0):                                  # both boundary cases
            r = EQ.solve(sp, lnK)
            lim = r["diagnostics"]["limit"]
            self.assertNotEqual(labmsg.calc_en(lim), lim)
            self.assertFalse(any(w in labmsg.calc_en(lim) for w in ("vollständig", "Stoff")))
        mid = EQ.solve(sp, 0.0)
        self.assertEqual(labmsg.calc_en(mid["diagnostics"]["method"]), "bisection in ξ")
        self.assertTrue(labmsg.calc_en(mid["notes"][0]).startswith("Ideal behaviour is assumed"))
        for bad, want in (([{"name": "A", "nu": -1, "phase": "aq", "n0": 1.0}, {"name": "B", "nu": 1, "phase": "aq", "n0": 0.0}],
                           "Dissolved species: give the volume of the solution"),):
            with self.assertRaises(EQ.EquilibriumError) as c:
                EQ.solve(bad, 0.0)
            self.assertEqual(labmsg.calc_en(str(c.exception)), want)
        with self.assertRaises(EQ.EquilibriumError) as c:
            EQ.solve([{"name": "A", "nu": -1, "phase": "g", "n0": 0.0}, {"name": "B", "nu": 1, "phase": "g", "n0": 0.0}], 0.0)
        self.assertTrue(labmsg.calc_en(str(c.exception)).startswith("No feasible extent of reaction"))

    def test_thermo_messages(self):
        en = labmsg.calc_en
        self.assertEqual(en("Ion ohne Phasenangabe: aq angenommen"), "ion without phase: aq assumed")
        self.assertEqual(en("keine Bildungsdaten für XeF9 in den mitgelieferten Tabellen"),
                         "no formation data for XeF9 in the bundled tables")
        self.assertEqual(en("Für XeF9, Q fehlen Bildungsdaten"), "Formation data are missing for XeF9, Q")
        self.assertEqual(en("keine Daten für H2O in der Phase (g); vorhanden: cr, l"), "no data for H2O in phase (g); available: cr, l")
        de = ("Ergebnis beruht teilweise auf Schätzwerten (Benson-Gruppenadditivität, Domalski & Hearing 1993 bzw. Joback & Reid 1987, "
              "Gasphase) für C5H12; Schätzwerte sind deutlich unsicherer als Tabellenwerte.")
        self.assertEqual(en(de), "Result partly based on estimated values (Benson group additivity, Domalski & Hearing 1993 or "
                                 "Joback & Reid 1987, gas phase) for C5H12; estimated values are much less certain than tabulated values.")

    def test_a_real_thermo_error_is_translated(self):
        from labcalc import chem as C
        with self.assertRaises(TH.ThermoError) as c:
            TH.species_data(C.parse_species("e-"))
        self.assertIn("half-reactions", labmsg.calc_en(str(c.exception)))
        self.assertNotIn("Halbreaktionen", labmsg.calc_en(str(c.exception)))

    def test_shared_en_reaches_them_and_keeps_the_old_rules(self):
        self.assertEqual(labmsg.shared_en("Hinreaktion (Q < K)"), "forward reaction (Q < K)")
        self.assertEqual(labmsg.shared_en("Leerer Ausdruck"), "Empty expression")
        self.assertEqual(labmsg.shared_en("etwas ganz anderes"), "etwas ganz anderes")

    def test_no_number_is_touched(self):
        s = "Gleichgewicht nicht gefunden nach 200 Iterationen (Intervall 1.5e-3…2,5)"
        self.assertEqual(labmsg.calc_en(s), "Equilibrium not found after 200 iterations (interval 1.5e-3…2,5)")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(MT.set_user_materials, [])
        self.addCleanup(SB.set_user_store, None)
        self.addCleanup(setattr, LB, "_synced", (None, object()))
        self.lib = LB.Library.at(self.tmp.name)

    def constant(self, sym, value, unit, u=None):
        vals = {"value": [{"v": value}]}
        if u is not None:
            vals["u"] = [{"v": u}]
        self.lib.put("constant", LE.clean("constant", {"name": "Konstante " + sym, "sym": sym, "unit": unit, "values": vals,
                                                        "source": {"type": "misc", "title": "Datenblatt Testkonstante"}}))
        LB.sync_calc(self.lib)


class OwnConstantInEvaluate(Base):
    def test_there_is_no_wrapper_any_more(self):
        import labunc
        self.assertFalse(hasattr(UN.evaluate, "__wrapped__"))
        self.assertIs(labunc.own_constant_inputs, UN.own_constant_inputs)
        self.assertFalse(hasattr(labunc, "_install"))

    def test_evaluate_counts_it_without_labunc(self):
        self.constant("kx", 2, "mm", 0.01)
        a = {"name": "a", "value": 5, "parts": [{"kind": "u", "u": 0.1}]}
        r = UN.evaluate({"expr": "kx*a"}, [a], "gum")
        self.assertAlmostEqual(r["u"] / math.sqrt((5 * 1e-5) ** 2 + (0.002 * 0.1) ** 2), 1.0, places=9)    # GUM 5.1.2

    def test_methods_paragraph_names_the_constant_in_both_languages(self):
        self.constant("kx", 2, "mm", 0.01)
        a = {"name": "a", "value": 5, "parts": [{"kind": "u", "u": 0.1}]}
        for lang, word in (("de", "Eigene Konstanten"), ("en", "Own constants")):
            r = UN.evaluate({"expr": "kx*a"}, [a], "gum", lang=lang, name="y", label="y")
            b = LBN.Bundle(module="t", module_name="T", title="t", lang=lang)
            out = UN.to_report(b, [r], lang)
            self.assertIn(word, out["latex"])
            self.assertIn("kx", out["latex"])
            self.assertIn("0.01" if lang == "en" else "0,01", out["latex"])

    def test_a_result_without_an_own_constant_has_the_old_paragraph(self):
        self.constant("kx", 2, "mm")                                    # no u
        a = {"name": "a", "value": 5, "parts": [{"kind": "u", "u": 0.1}]}
        r = UN.evaluate({"expr": "kx*a"}, [a], "gum", name="y", label="y")
        out = UN.to_report(LBN.Bundle(module="t", module_name="T", title="t", lang="de"), [r], "de")
        self.assertNotIn("Eigene Konstanten", out["latex"])


class OwnConstantInGumRows(Base):
    def test_rows_count_the_constant(self):
        self.constant("kx", 2, "mm", 0.01)                              # SI: 0.002 m, u = 1e-5 m
        a = np.array([1.0, 2.0, 3.0])
        ua = np.array([0.1, 0.0, 0.2])
        r = UN.gum_rows("kx*a", {"a": a}, {"a": ua})
        ref = np.sqrt((a * 1e-5) ** 2 + (0.002 * ua) ** 2)               # u_c^2 = (a u_k)^2 + (k u_a)^2
        np.testing.assert_allclose(r["u"], ref, rtol=1e-6)
        np.testing.assert_allclose(r["value"], 0.002 * a, rtol=1e-12)
        self.assertEqual([c["name"] for c in r["own_constants"]], ["kx"])
        self.assertIn("kx", r["cu"])

    def test_without_u_the_rows_are_identical_to_the_old_call(self):
        self.constant("kx", 2, "mm")
        a, ua = np.array([1.0, 2.0, 3.0]), np.array([0.1, 0.0, 0.2])
        r = UN.gum_rows("kx*a", {"a": a}, {"a": ua})
        ref = UN.gum_rows("0.002*a", {"a": a}, {"a": ua})
        for k in ("value", "u"):
            self.assertTrue(np.array_equal(r[k], ref[k]), k)
        self.assertEqual(list(r["cu"]), ["a"])
        self.assertNotIn("own_constants", r)

    def test_a_function_model_names_its_constants(self):
        self.constant("kx", 2, "mm", 0.01)
        a = np.array([1.0, 2.0])
        f = lambda X: X["kx"] * X["a"]                                   # noqa: E731
        plain = UN.gum_rows(f, {"a": a, "kx": 0.002}, {"a": np.array([0.1, 0.1])})
        named = UN.gum_rows(f, {"a": a}, {"a": np.array([0.1, 0.1])}, own_constants=["kx"])
        np.testing.assert_allclose(named["u"], np.sqrt(plain["u"] ** 2 + (a * 1e-5) ** 2), rtol=1e-6)

    def test_a_column_of_the_same_name_wins(self):
        self.constant("kx", 2, "mm", 0.01)
        r = UN.gum_rows("kx*a", {"a": np.array([1.0]), "kx": np.array([3.0])}, {"a": np.array([0.1])})
        self.assertNotIn("own_constants", r)
        self.assertAlmostEqual(float(r["u"][0]), 0.3, places=6)


if __name__ == "__main__":
    unittest.main()
