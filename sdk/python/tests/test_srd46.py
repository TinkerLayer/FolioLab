"""NIST SRD 46: definitions of the constants, ionic strength, ligand names.

Parser and conversion run on hand-written definitions; the lookup tests need the optional table stability.json.
"""
import unittest
from fractions import Fraction as F

from labcalc import chem as C
from labcalc import expr as E
from labcalc import srd46 as N
from labcalc import substances as S

HAS = bool(C._json("stability.json"))


class Definitions(unittest.TestCase):
    def reaction(self, text, oh=False):
        return {(tuple(int(x) if x.denominator == 1 else x for x in s), ph): n for s, ph, n in N.parse_def(text, oh)}

    def test_complexes(self):
        self.assertEqual(self.reaction("[ML₂]/[M][L]²"), {((1, 2, 0), ""): 1, ((1, 0, 0), ""): -1, ((0, 1, 0), ""): -2})
        self.assertEqual(self.reaction("[M₂L₂]/[ML]²"), {((2, 2, 0), ""): 1, ((1, 1, 0), ""): -2})
        self.assertEqual(self.reaction("[MHL]/[M][HL]"), {((1, 1, 1), ""): 1, ((1, 0, 0), ""): -1, ((0, 1, 1), ""): -1})
        # M(OH)L₂ = ML₂(H₂O) − H⁺
        self.assertEqual(self.reaction("[ML₂]/[M(OH)L₂][H]"), {((1, 2, 0), ""): 1, ((1, 2, -1), ""): -1, ((0, 0, 1), ""): -1})
        self.assertEqual(self.reaction("[M₂(H-₁L)L]/[M₂(H-₁L)₂][H]"),
                         {((2, 2, -1), ""): 1, ((2, 2, -2), ""): -1, ((0, 0, 1), ""): -1})

    def test_solids(self):
        self.assertEqual(self.reaction("[M][L]²/[ML₂(s)]"), {((1, 0, 0), ""): 1, ((0, 1, 0), ""): 2, ((1, 2, 0), "s"): -1})
        self.assertEqual(self.reaction("[M][L]²/ML₂(H₂O)(s)"), self.reaction("[M][L]²/[ML₂(s)]"))   # bracket missing in the table
        self.assertIsNone(N.parse_def("[M][L]²/[MO(s)]"))
        self.assertEqual(self.reaction("[M][L]²/[MO(s)]", oh=True), {((1, 0, 0), ""): 1, ((0, 0, -1), ""): 2, ((1, 0, -2), "s"): -1})

    def test_unreadable(self):
        for t in ("", "[M", "[ML₃][H]²/[M(OH)₄][H₂L]3", "[V₄O₁₂]/[H₂L]⁴", "[ML]/[M]", "[M₂HL]/[ML₂][H]", "[ML]/[L]/[M]"):
            self.assertIsNone(N.parse_def(t), t)

    def test_delta_z2(self):
        self.assertEqual(N.dz2(N.parse_def("[ML]/[M][L]"), 2, -2), -8)            # 0 − 4 − 4
        self.assertEqual(N.dz2(N.parse_def("[M][L]²/[ML₂(s)]"), 2, -1), 6)        # 4 + 2·1, the solid counts nothing
        self.assertEqual(N.dz2(N.parse_def("[ML]/[M][L]"), 1, 0), 0)


class IonicStrength(unittest.TestCase):
    def test_davies_shift_by_hand(self):
        # D(0.1) = 0.5092·(0.31623/1.31623 − 0.03) = 0.1071 at 25 °C; Δz² = −8: lg K falls by 0.857
        self.assertAlmostEqual(N.shift(5.0, -8, 0.0, 0.1), 5.0 - 8 * 0.1071, delta=0.004)
        self.assertAlmostEqual(N.shift(N.shift(5.0, -8, 0.0, 0.1), -8, 0.1, 0.0), 5.0, places=12)
        self.assertEqual(N.shift(5.0, 0, 0.0, 0.5), 5.0)

    def vals(self, *pairs):
        return [{"value": v, "I": i, "T_C": 25.0, "dz2": -8.0} for i, v in pairs]

    def test_choice(self):
        r = N.at_ionic_strength(self.vals((0.0, 5.0), (0.1, 4.2), (1.0, 3.9)), 0.1)
        self.assertEqual((r["value"], r["I_mode"]), (4.2, "measured"))
        r = N.at_ionic_strength(self.vals((0.0, 5.0), (1.0, 3.9)), 0.1)
        self.assertEqual((r["I_mode"], r["value_src"], r["I"]), ("converted", 5.0, 0.0))
        self.assertAlmostEqual(r["value"], 4.143, delta=0.004)
        r = N.at_ionic_strength(self.vals((0.0, 5.0), (1.0, 3.9)), 2.0)           # above 0.5 mol/L nothing is converted
        self.assertEqual((r["value"], r["I_mode"], r["I"]), (3.9, "nearest", 1.0))
        r = N.at_ionic_strength(self.vals((1.0, 3.9)), 0.1)
        self.assertEqual((r["value"], r["I_mode"]), (3.9, "nearest"))
        self.assertIsNone(N.at_ionic_strength([], 0.1))

    def test_temperature_first(self):
        v = self.vals((0.1, 4.2)) + [{"value": 9.9, "I": 0.5, "T_C": 60.0, "dz2": -8.0}]
        self.assertEqual(N.at_ionic_strength(v, 0.5)["value_src"], 4.2)


@unittest.skipUnless(HAS, "NIST SRD 46 not installed")
class Ligands(unittest.TestCase):
    def test_names_link_to_the_right_ligand(self):
        d = S._srd()["ligands"]
        for lid, key, names, *_ in C._json("ligands.json")["srd46"]:
            self.assertIn(lid, d)
            for n in names:
                self.assertEqual(S._ligand_ids(n), [lid], n)
            if key:
                self.assertIsNotNone(S.get(key), names[0])
        self.assertEqual(S._ligand_ids("L-tartaric acid"), S._ligand_ids("tartrate"))
        self.assertNotEqual(S._ligand_ids("mesotartaric acid"), S._ligand_ids("tartrate"))

    def test_tartrate_and_thiosulfate(self):
        self.assertTrue(S.logk_values("Cu2+", "tartrate")["values"])
        self.assertAlmostEqual(S.logk("Cu2+", "tartrate", 1, I=1.0)["value"], 2.65)
        self.assertAlmostEqual(S.logk("Ni2+", "S2O3^2-")["value"], 2.06)
        t = S.ligand_system("thiosulfate")
        self.assertEqual((t["zL"], t["steps"]), (-2, {}))
        self.assertTrue(any("nicht protoniert" in n for n in t["notes"]))
        self.assertEqual(S.ligand_system("sulfate")["zL"], -2)
        self.assertIsNone(S.ligand_system("kein Ligand"))

    def test_constants_at_the_ionic_strength(self):
        t = S.ligand_system("tartrate", I=0.1)["steps"]
        self.assertEqual([t[j]["value"] for j in (1, 2)], [3.97, 2.82])
        self.assertEqual({v["I_mode"] for v in t.values()}, {"measured"})
        # converted against measured: Ni²⁺ + 2 HDMG⁻, 17.84 (I = 0) → 17.24 measured at 0.1
        v = next(x for x in S.logk_values("Ni2+", "DMG")["values"] if x["n"] == 2 and x["I"] == 0)
        self.assertAlmostEqual(N.shift(v["value"], v["dz2"], 0.0, 0.1), 17.24, delta=0.1)

    def test_solids_with_dimethylglyoxime(self):
        self.assertAlmostEqual(S.ksp("Ni(C4H7N2O2)2")["value"], -23.83)
        self.assertAlmostEqual(S.ksp("Ni(C4H7N2O2)2", I=0.1)["value"], -23.26)
        self.assertAlmostEqual(S.ksp("dimethylglyoxime")["value"], -12.93)        # the acid itself

    def test_no_constants_of_other_substances(self):
        # „…iminodi(2-propanol)“ and „…bis(2-aminopropanoic acid)“ are not 2-propanol and alanine
        for q in ("2-propanol", "DL-alanine"):
            self.assertEqual([v for v in S.pka_values(q)["values"] if v["source"] == "srd46"], [], q)
        self.assertEqual(len(S._ligands_for(S.resolve("succinic acid"))), 1)

    def test_calculator_functions(self):
        S.register_calc_functions()
        ev = lambda s: float(E.evaluate(E.parse(s), E.Ctx()))                       # noqa: E731
        self.assertAlmostEqual(ev('lgK("Cu2+", "tartrate", 1, 1.0)'), 2.65)
        self.assertAlmostEqual(ev('lgK("Cu2+", "NH3", 4)'), S.logk("Cu2+", "NH3", 4)["value"])
        self.assertAlmostEqual(ev('pKa("tartaric acid", 2, 0.1)'), 3.97)
        self.assertAlmostEqual(ev('pKsp("Ni(C4H7N2O2)2", 0.1)'), 23.26)


if __name__ == "__main__":
    unittest.main()
