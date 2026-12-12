"""EC-3: reference electrodes, scale conversion, standard potentials, Nernst and cell potentials."""
import math
import unittest

from labcalc import expr as E
from labcalc import polarisation as PZ
from labcalc import potentials as P
from labcalc import sources as S

S25 = math.log(10) * P.R * 298.15 / P.F          # 0.05916 V


class ReferenceTest(unittest.TestCase):
    def test_conversion_between_scales(self):
        self.assertAlmostEqual(P.convert(0.0, "agcl_sat", "sce")["E"], 0.197 - 0.2412, places=12)
        self.assertAlmostEqual(P.convert(0.5, "sce", "she")["E"], 0.7412, places=12)
        # round trip
        x = P.convert(P.convert(0.3, "hgo_1m", "mse_sat")["E"], "mse_sat", "hgo_1m")["E"]
        self.assertAlmostEqual(x, 0.3, places=12)

    def test_rhe_needs_ph(self):
        self.assertAlmostEqual(P.convert(1.0, "rhe", "she", pH=14)["E"], 1.0 - 14 * S25, places=9)
        with self.assertRaises(P.PotentialError):
            P.ref_potential("rhe")

    def test_temperature_coefficient_only_where_tabulated(self):
        r = P.ref_potential("sce", 308.15)
        self.assertAlmostEqual(r["E"], 0.2412 - 0.67e-3 * 10, places=9)
        self.assertTrue(r["T_corrected"])
        m = P.ref_potential("mse_sat", 308.15)
        self.assertAlmostEqual(m["E"], 0.640, places=12)
        self.assertFalse(m["T_corrected"])

    def test_shared_electrodes_agree_with_the_corrosion_table(self):
        """The Werkstoffe Korrosion tool and the Rechner must use the same potentials."""
        for k, r in PZ.references().items():
            self.assertIn(k, P.electrodes(), k)
            self.assertAlmostEqual(P.electrodes()[k]["E"], r["E_vs_SHE"], places=6, msg=k)

    def test_every_source_is_in_the_bibliography(self):
        keys = {k for r in P.electrodes().values() for k in r.get("src", [])} | {c["src"] for c in P.couples().values()}
        self.assertEqual(sorted(k for k in keys if k not in S.REFS), [])


class StandardPotentialTest(unittest.TestCase):
    def test_lookup_accepts_common_spellings(self):
        for s in ("Cu2+/Cu", "Cu^2+/Cu", "Cu²⁺/Cu", "cu2+/cu"):
            self.assertAlmostEqual(P.standard(s)["E0"], 0.339, places=12)
        with self.assertRaises(P.PotentialError):
            P.standard("Xx+/Xx")

    def test_temperature_shift(self):
        self.assertAlmostEqual(P.standard("Fe3+/Fe2+", 318.15)["E0"], 0.771 + 1.175e-3 * 20, places=12)
        self.assertFalse(P.standard("Fe3+/Fe", 318.15)["T_corrected"])     # CRC value without dE°/dT

    def test_nernst_activity_and_ph_terms(self):
        self.assertAlmostEqual(P.nernst("Fe3+/Fe2+", 1.0, 0.1)["E"], 0.771 + S25, places=9)
        # the acidic and alkaline forms of the oxygen couple give the same potential at any pH
        for pH in (0, 7, 14):
            a = P.nernst("O2/H2O", pH=pH)["E"]
            b = P.nernst("O2/OH-", pH=pH)["E"]
            self.assertAlmostEqual(a, b, delta=0.002, msg=pH)
        self.assertAlmostEqual(P.nernst("H+/H2", pH=7)["E"], -7 * S25, places=9)
        self.assertAlmostEqual(P.nernst("HgO/Hg", pH=14)["E"], 0.0977, places=9)   # cf. Hg|HgO in 1 M base

    def test_nernst_uses_the_stoichiometric_numbers(self):
        # Cl₂ + 2e⁻ → 2Cl⁻: ln a(Cl⁻)²/2 = ln a(Cl⁻), one full decade step per decade of Cl⁻
        self.assertAlmostEqual(P.nernst("Cl2/Cl-", 1.0, 0.1)["E"], 1.3604 + S25, places=9)
        self.assertAlmostEqual(P.nernst("S4O6^2-/S2O3^2-", 1.0, 0.01)["E"], 0.024 + 2 * S25, places=9)
        self.assertAlmostEqual(P.nernst("I3-/I-", 1.0, 0.1)["E"], 0.535 + 1.5 * S25, places=9)
        # a(H⁺) entered as activity or as pH: same potential
        self.assertAlmostEqual(P.nernst("H+/H2", 0.001)["E"], P.nernst("H+/H2", pH=3)["E"], places=12)
        self.assertAlmostEqual(P.cell_from_notation("Pt|H2(1)|H+(0.1)||H+(1)|H2(1)|Pt")["E"], S25, places=9)

    def test_nitrogen_couples_are_consistent(self):
        # Hess: n·E° adds up along NO₃⁻ → HNO₂ → NO and NO₃⁻ → N₂O → N₂ (Bratsch rounds to 1 mV)
        E0 = lambda c: P.standard(c)["E0"]   # noqa: E731
        self.assertAlmostEqual((2 * E0("NO3-/HNO2") + E0("HNO2/NO")) / 3, E0("NO3-/NO"), delta=0.0015)
        self.assertAlmostEqual((8 * E0("NO3-/N2O") + 2 * E0("N2O/N2")) / 10, E0("NO3-/N2"), delta=0.0015)

    def test_daniell_cell(self):
        c = P.cell("Cu2+/Cu", "Zn2+/Zn")
        self.assertAlmostEqual(c["E"], 1.101, places=9)
        self.assertEqual(c["n"], 2)
        self.assertAlmostEqual(c["dG_kJ"], -2 * P.F * 1.101 / 1000, places=9)
        self.assertTrue(c["spontaneous"])
        self.assertEqual(P.cell("Ag+/Ag", "Cu2+/Cu")["n"], 2)


class RechnerTest(unittest.TestCase):
    def call(self, name, *a):
        return E.STRFUNCS[name][0](None, *a)

    def test_functions_registered(self):
        self.assertAlmostEqual(self.call("Eref", "sce"), 0.2412, places=12)
        self.assertAlmostEqual(self.call("Econv", "agcl_sat", "sce", 0.1), 0.1 + 0.197 - 0.2412, places=12)
        self.assertAlmostEqual(self.call("E0c", "Zn2+/Zn"), -0.762, places=12)
        self.assertAlmostEqual(self.call("Enernst", "Fe3+/Fe2+", 1.0, 0.1), 0.771 + S25, places=9)
        self.assertAlmostEqual(self.call("Ecell", "Cu2+/Cu", "Zn2+/Zn"), 1.101, places=9)
        with self.assertRaises(ValueError):
            self.call("E0c", 3.0)

    def test_formula_evaluation(self):
        v = E.evaluate(E.parse('Econv("agcl_sat", "sce", 0.2) + Ecell("Cu2+/Cu", "Zn2+/Zn")'), E.Ctx())
        self.assertAlmostEqual(float(v), 0.2 + 0.197 - 0.2412 + 1.101, places=9)

    def test_report_cites_the_values_used(self):
        self.assertEqual(P.cite_sources('x = Econv("agcl_sat", "sce", 0.1 V) + E0c("Fe3+/Fe")'),
                         ["metrohm_anec002", "horiba_ref", "kawashima2023", "vanysek_crc"])
        self.assertEqual(P.cite_sources("y = 2*E0c('Cu^2+/Cu')"), ["bratsch1989"])
        self.assertEqual(P.cite_sources("z = sin(1)"), [])


class CellNotationTest(unittest.TestCase):
    def test_daniell_cell_from_the_diagram(self):
        a = P.cell_from_notation("Zn(s)|Zn2+(aq)||Cu2+(aq)|Cu(s)")
        self.assertAlmostEqual(a["E"], P.cell("Cu2+/Cu", "Zn2+/Zn")["E"], places=12)
        self.assertEqual((a["left"]["couple"], a["right"]["couple"]), ("Zn2+/Zn", "Cu2+/Cu"))
        b = P.cell_from_notation("Zn|Zn2+(0.01)‖Cu2+(1)|Cu")
        s = math.log(10) * P.R * P.T0 / P.F
        self.assertAlmostEqual(b["E"] - a["E"], s / 2 * 2, places=9)         # a(Zn2+) 0.01: two decades, n = 2
        self.assertEqual(b["n"], 2)
        self.assertAlmostEqual(b["dG_kJ"], -2 * P.F * b["E"] / 1000, places=9)

    def test_inert_electrode_and_two_species_in_one_phase(self):
        r = P.cell_from_notation("Pt|Fe3+(0.1),Fe2+(1)||Ag+|Ag")
        s = math.log(10) * P.R * P.T0 / P.F
        exp = P.standard("Ag+/Ag")["E0"] - (P.standard("Fe3+/Fe2+")["E0"] - s * 1)   # a_red/a_ox = 10
        self.assertAlmostEqual(r["E"], exp, places=9)
        self.assertEqual(r["left"]["couple"], "Fe3+/Fe2+")

    def test_errors_and_citations(self):
        for bad in ("Zn|Zn2+|Cu2+|Cu", "Zn|Zn2+||Unob|Ob", "Zn|Zn2+(0)||Cu2+|Cu", "||"):
            with self.assertRaises(P.PotentialError):
                P.cell_from_notation(bad)
        keys = P.cite_sources('x = Ecelln("Zn|Zn2+||Cu2+|Cu", 298.15)')
        self.assertTrue(keys)
        self.assertTrue(set(keys) <= {P.couples()[k]["src"] for k in ("Zn2+/Zn", "Cu2+/Cu")})

    def test_rechner_function(self):
        v = E.evaluate(E.parse('Ecelln("Zn|Zn2+(0.01)||Cu2+|Cu", 298.15)'), E.Ctx())
        self.assertAlmostEqual(float(v), P.cell_from_notation("Zn|Zn2+(0.01)||Cu2+|Cu")["E"], places=9)


if __name__ == "__main__":
    unittest.main()
