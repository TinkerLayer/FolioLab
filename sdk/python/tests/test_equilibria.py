"""labcalc.equilibria: several metal ions and ligands with precipitates.

Independent references: closed solubility formulas, a nested bisection that shares no code with the solver, and the
conditions of equilibrium themselves (mass balances, SI = 0 for a solid that is present, SI <= 0 otherwise, amounts >= 0)
on random systems. All systems without the mark "srd46" are synthetic.
"""
import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labcalc import equilibria as EQ  # noqa: E402
from labcalc import substances as S  # noqa: E402

HAS = bool(S._srd())


def sp(nu, h, lgb, z=0):
    return {"nu": [float(x) for x in nu], "h": float(h), "lgb": float(lgb), "z": z}


def bisect(f, lo, hi, n=200):
    for _ in range(n):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if f(m) < 0 else (lo, m)
    return (lo + hi) / 2


class SolverTest(unittest.TestCase):
    def test_hydroxide_solubility_closed_form(self):
        # M + i H2O = M(OH)i + i H (i = 1..4), solid M(OH)2(s): S = K·H²·(1 + Σ *β_i/H^i) with K = 10^-lgb
        b = {0: 0.0, 1: -9.0, 2: -17.0, 3: -28.0, 4: -40.0}
        sv = EQ.Solver([sp([1], -i, v) for i, v in b.items()], [sp([1], -2, -12.5)], [0.01])
        for k in range(0, 57):
            pH = k * 0.25
            H = 10 ** -pH
            S_ = 10 ** 12.5 * H * H * sum(10 ** v / H ** i for i, v in b.items())
            r = sv.solve(pH)
            self.assertAlmostEqual(float(r["c"].sum()) / min(S_, 0.01), 1.0, places=9, msg=f"pH {pH}")
            self.assertAlmostEqual(float(r["n"][0]), max(0.0, 0.01 - S_), places=12)

    def test_amphoteric_solid_appears_and_dissolves(self):
        sv = EQ.Solver([sp([1], 0, 0), sp([1], -4, -40.5)], [sp([1], -2, -12.0)], [0.01])
        there = [k * 0.1 for k in range(141) if sv.solve(k * 0.1)["n"][0] > 0]
        # [M] = 10^12·H² = 0,01 -> pH 7; [M(OH)4] = 10^(12-40,5)/H² = 0,01 -> pH 13,25
        self.assertAlmostEqual(there[0], 7.1, places=6)
        self.assertAlmostEqual(there[-1], 13.2, places=6)
        self.assertEqual(len(there), 62)

    def test_two_metals_share_one_ligand(self):
        # A: lg K 8, 14; B: lg K 5; L nimmt ein Proton auf (pK 9). Bezug: Bisektion in lg[L], Metalle geschlossen
        TA, TB, TL = 0.01, 0.02, 0.025
        sv = EQ.Solver([sp([1, 0, 0], 0, 0), sp([0, 1, 0], 0, 0), sp([0, 0, 1], 0, 0), sp([0, 0, 1], 1, 9.0),
                        sp([1, 0, 1], 0, 8.0), sp([1, 0, 2], 0, 14.0), sp([0, 1, 1], 0, 5.0)], [], [TA, TB, TL])
        for pH in (2.0, 4.0, 6.0, 8.0, 10.0, 12.0):
            H = 10 ** -pH

            def parts(x):
                L = 10 ** x
                a = TA / (1 + 1e8 * L + 1e14 * L * L)
                b = TB / (1 + 1e5 * L)
                return L, a, b

            def rest(x):
                L, a, b = parts(x)
                return L * (1 + 1e9 * H) + a * (1e8 * L + 2e14 * L * L) + b * 1e5 * L - TL
            L, a, b = parts(bisect(rest, -30, 0))
            c = sv.solve(pH)["c"]
            for got, want in ((c[0], a), (c[1], b), (c[2], L), (c[4], a * 1e8 * L), (c[6], b * 1e5 * L)):
                self.assertAlmostEqual(float(got) / want, 1.0, places=8, msg=f"pH {pH}")

    def test_dimer(self):
        # 2 M = M2 (lg K 3): [M] = (−1 + sqrt(1 + 8·K·T))/(4·K)
        c = EQ.Solver([sp([1], 0, 0), sp([2], 0, 3.0)], [], [0.01]).solve(7)["c"]
        want = (-1 + math.sqrt(1 + 8e3 * 0.01)) / 4e3
        self.assertAlmostEqual(float(c[0]), want, places=14)
        self.assertAlmostEqual(float(c[0] + 2 * c[1]), 0.01, places=15)

    def test_phase_rule_one_metal_two_solids(self):
        # MX(s) und MY(s) liegen nebeneinander vor, solange beide Anionen reichen; zwei Formen von M(OH)2 nie
        s = [sp([1, 0, 0], 0, 0), sp([0, 1, 0], 0, 0), sp([0, 0, 1], 0, 0)]
        r = EQ.Solver(s, [sp([1, 1, 0], 0, 8), sp([1, 0, 1], 0, 7)], [0.03, 0.01, 0.01]).solve(7)
        self.assertTrue((r["n"] > 0.0099).all())
        r = EQ.Solver([sp([1], 0, 0)], [sp([1], -2, -12.0), sp([1], -2, -11.0)], [0.01]).solve(9)
        self.assertEqual(float(r["n"][0]), 0.0)
        self.assertGreater(float(r["n"][1]), 0.0099)
        self.assertAlmostEqual(float(r["SI"][0]), -1.0, places=9)

    def test_random_systems_fulfil_the_equilibrium_conditions(self):
        rnd = random.Random(46)
        for trial in range(60):
            nm, nl = rnd.randint(1, 4), rnd.randint(0, 3)
            n = nm + nl
            e = lambda **k: [k.get(f"c{i}", 0) for i in range(n)]                # noqa: E731
            spc, sol = [sp(e(**{f"c{i}": 1}), 0, 0) for i in range(n)], []
            for m in range(nm):
                a = rnd.uniform(-12, -2)
                spc += [sp(e(**{f"c{m}": 1}), -j, a * j - j * (j - 1)) for j in range(1, 5)]
                spc.append(sp(e(**{f"c{m}": 2}), -2, 2 * a + 4))
                sol.append(sp(e(**{f"c{m}": 1}), -2, 2 * a + rnd.uniform(2, 8)))
                for x in range(nm, n):
                    k = rnd.uniform(1, 20)
                    spc += [sp(e(**{f"c{m}": 1, f"c{x}": 1}), 0, k), sp(e(**{f"c{m}": 1, f"c{x}": 2}), 0, 1.7 * k), sp(e(**{f"c{m}": 2, f"c{x}": 2}), -1, 2 * k - 2)]
                    if rnd.random() < 0.5:
                        sol.append(sp(e(**{f"c{m}": 1, f"c{x}": 2}), 0, 1.7 * k + rnd.uniform(1, 7)))
            for x in range(nm, n):
                spc += [sp(e(**{f"c{x}": 1}), 1, rnd.uniform(3, 11)), sp(e(**{f"c{x}": 1}), 2, rnd.uniform(11, 14))]
            T = [10 ** rnd.uniform(-6, 0) for _ in range(n)]
            sv = EQ.Solver(spc, sol, T)
            for pH in (0.0, 3.3, 7.0, 10.6, 14.0):
                r = sv.solve(pH)
                with self.subTest(trial=trial, pH=pH):
                    self.assertLess(float(abs(r["residual"]).max()), 1e-9)
                    self.assertGreaterEqual(float(r["n"].min()), 0.0)
                    self.assertLess(float(r["SI"].max()), 1e-8)
                    for amount, si in zip(r["n"], r["SI"]):
                        if amount > 0:
                            self.assertAlmostEqual(float(si), 0.0, places=8)

    def test_start_point_does_not_matter(self):
        s = [sp([1, 0], 0, 0), sp([0, 1], 0, 0), sp([1, 2], 0, 19.0), sp([0, 1], 1, 10.5)]
        so = [sp([1, 2], 0, 23.0), sp([1, 0], -2, -13.0)]
        up, down = EQ.Solver(s, so, [0.005, 0.02]), EQ.Solver(s, so, [0.005, 0.02])
        a = [up.solve(k * 0.5)["c"] for k in range(29)]
        b = [down.solve(k * 0.5)["c"] for k in reversed(range(29))][::-1]
        for x, y in zip(a, b):
            for u, v in zip(x, y):
                self.assertAlmostEqual(float(u / v), 1.0, places=7)

    def test_bad_input(self):
        with self.assertRaises(EQ.EquilibriumError):
            EQ.Solver([sp([1], 0, 0)], [], [0.0])


class Reading(unittest.TestCase):
    def test_lists(self):
        for t in ("0,01 M Cu2+; 5 mM Ni2+", "Cu2+ 0.01; Ni2+ 5e-3", "Cu2+: 0,01 M\nNi2+ = 5 mmol/L", "0.01 Cu2+; 5000 µM Ni2+"):
            got = EQ.parse_list(t)
            self.assertEqual([n for n, _ in got], ["Cu2+", "Ni2+"], t)
            self.assertAlmostEqual(got[0][1], 0.01)
            self.assertAlmostEqual(got[1][1], 0.005)
        self.assertEqual(EQ.parse_list(""), [])
        with self.assertRaises(EQ.EquilibriumError):
            EQ.parse_list("Cu2+")

    def test_own_constants(self):
        o = EQ.parse_own("Ni2+ | H2DMG | 1 2 0 | 23,3 | s\nCu2+ | | 1 0 -1 | -7.5")
        self.assertEqual([(x["metal"], x["ligand"], x["lgb"], x["solid"]) for x in o], [("Ni2+", "H2DMG", 23.3, True), ("Cu2+", "", -7.5, False)])
        for bad in ("x", "a | b | 1 1 | 3", "a | b | 0 0 1 | 3", "a | b | 1 1 0 | z"):
            with self.assertRaises(EQ.EquilibriumError):
                EQ.parse_own(bad)

    def test_names(self):
        n = EQ.species_name
        self.assertEqual(n("Cu", "L", 1, 0, -2), "Cu(OH)₂")
        self.assertEqual(n("Cu", "L", 2, 2, -1), "Cu₂H₋₁(L)₂")
        self.assertEqual(n("Cu", "L", 1, 1, 1), "CuH(L)")
        self.assertEqual(n(None, "L", 0, 1, 2), "H₂(L)")
        self.assertEqual([EQ._lig_symbol(x) for x in ("Cl-", "SO4^2-", "NH3", "tartrate", "CO3²⁻")], ["Cl", "SO4", "NH3", "tartrate", "CO3"])


@unittest.skipUnless(HAS, "NIST SRD 46 not installed")
class WithSrd46(unittest.TestCase):
    def test_constants_are_brought_to_the_components(self):
        s = EQ.build([("Cu2+", 0.01)], [("tartrate", 0.1)], I=1.0)
        b = {x["name"]: x for x in s["species"]}
        # bei I = 1,0: lg K(ML) 2,65; [M₂L₂]/[ML]² 3,34; Deprotonierung 4,4
        self.assertAlmostEqual(b["Cu₂(tartrate)₂"]["lgb"], 2 * 2.65 + 3.34, places=9)
        self.assertAlmostEqual(b["Cu₂H₋₁(tartrate)₂"]["lgb"], 2 * 2.65 + 3.34 - 4.4, places=9)
        self.assertEqual(b["Cu₂(tartrate)₂"]["z"], 0)
        self.assertEqual(b["Cu₂H₋₁(tartrate)₂"]["z"], -1)
        self.assertEqual(b["Cu₂(tartrate)₂"]["src"][0]["def"], "[M₂L₂]/[ML]²")

    def test_nickel_hydroxide(self):
        r = EQ.run("0,01 M Ni2+", I=0.0)
        s = r["solids"][0]
        self.assertEqual((s["name"], len(r["solids"])), ("Ni(OH)₂", 1))
        self.assertAlmostEqual(s["lgb"], 15.2 - 2 * r["pKw"], places=9)                 # lg Ksp −15,2 bei I = 0
        onset = r["summary"][0]["onset"][0]
        # ohne Hydroxokomplexe: [OH⁻] = sqrt(Ksp/c); die Komplexe verschieben den Beginn nur wenig
        self.assertAlmostEqual(onset[0], r["pKw"] + (-15.2 - math.log10(0.01)) / 2, delta=0.02)
        self.assertTrue(onset[3])

    def test_oxides_and_fresh_hydroxides(self):
        names = {m: [x["name"] for x in EQ.build([("Zn2+", 0.01)], [], solids=m)["solids"]] for m in EQ.SOLIDS}
        self.assertEqual(names, {"fresh": ["Zn(OH)₂"], "stable": ["ZnO"], "none": []})
        self.assertEqual(EQ.build([("Fe3+", 0.01)], [], solids="stable")["solids"][0]["name"], "Fe₂O₃")

    def test_masking_and_separation_window(self):
        r = EQ.run("0,01 M Cu2+; 0,005 M Ni2+", "0,1 M tartrate; 0,02 M DMG", I=0.1, pH_at=8)
        cu, ni = r["summary"]
        self.assertEqual(cu["onset"], [])                                               # maskiert
        self.assertTrue(cu["onset_bare"])
        self.assertGreater(cu["masking"], 1e3)
        self.assertLess(ni["masking"], 1e-2)                                            # Niederschlag mit Dimethylglyoxim
        w = {(x["precipitate"], x["dissolved"]): x["ranges"] for x in r["windows"]}
        self.assertEqual(w[("Cu2+", "Ni2+")], [])
        (lo, hi, lo_edge, hi_edge), = w[("Ni2+", "Cu2+")]
        self.assertTrue(2.3 < lo < 7 and hi > 12 and not lo_edge, (lo, hi, hi_edge))
        strict = EQ.run("0,01 M Cu2+; 0,005 M Ni2+", "0,1 M tartrate; 0,02 M DMG", I=0.1, pH_at=8, precipitated=0.9995)
        self.assertGreater({x["precipitate"]: x["ranges"] for x in strict["windows"]}["Ni2+"][0][0], lo)
        for p in r["points"]:
            self.assertLess(p["residual"], 1e-9)
            for m in p["metals"]:
                self.assertAlmostEqual(m["f_dissolved"] + m["f_precipitated"], 1.0, places=8)

    def test_charge_balance_gives_the_pH(self):
        r = EQ.run("0,01 M Zn2+", "0,02 M EDTA", I=0.1, ligand_form="salt", c_acid=0.01)
        h = r["at"]
        self.assertEqual(h["mode"], "charge")
        self.assertAlmostEqual(h["charge_rest"] + h["counter"], 0.0, places=9)
        # derselbe pH vorgegeben: die nötige Base ist null
        s = EQ.run("0,01 M Zn2+", "0,02 M EDTA", I=0.1, ligand_form="salt", c_acid=0.01, pH_at=h["pH"])
        self.assertAlmostEqual(s["at"]["charge_needed"], 0.0, places=8)
        # Base, die pH 9 einstellt, gibt beim Rechnen aus der Ladungsbilanz wieder pH 9
        t = EQ.run("0,01 M Cu2+", "0,1 M NH3", I=0.1, pH_at=9)
        need = t["at"]["charge_needed"]
        u = EQ.run("0,01 M Cu2+", "0,1 M NH3", I=0.1, **({"c_base": need} if need > 0 else {"c_acid": -need}))
        self.assertAlmostEqual(u["at"]["pH"], 9.0, places=6)

    def test_iron_hydrolysis_baes_mesmer(self):
        # lg *beta1 = -2,19 bei I = 0 (Baes & Mesmer 1976): [FeOH] = [Fe] bei pH 2,19
        r = EQ.run("1e-6 M Fe3+", "", 0, 5, 101, I=0.0, solids="none")
        n = [s["name"] for s in r["species"]]
        i, j = n.index("Fe3+"), n.index("Fe(OH)")
        d = [(p["pH"], math.log10(p["c"][j] / p["c"][i])) for p in r["points"]]
        x = next(a[0] - a[1] * (b[0] - a[0]) / (b[1] - a[1]) for a, b in zip(d, d[1:]) if a[1] <= 0 < b[1])
        self.assertAlmostEqual(x, 2.19, delta=0.03)

    def test_pH_of_a_weak_base_closed_form(self):
        # fast kein Metall: 0,1 mol/L NH3, x²/(0,1 − x) = Kb
        r = EQ.run("1e-9 M Na+", "0,1 M NH3", I=0.1)
        kb = 10 ** (r["ligands"][0]["pka"][1] - r["pKw"])
        x = (-kb + math.sqrt(kb * kb + 0.4 * kb)) / 2
        self.assertAlmostEqual(r["at"]["pH"], r["pKw"] + math.log10(x), places=5)

    def test_agrees_with_the_single_metal_speciation(self):
        # gleiche Spezies (nur MLₙ) wie speciation: über eigene Konstanten sind die übrigen ausgeschaltet
        from labcalc import speciation as SP
        a = SP.distribution("Ca2+", "EDTA", 0.001, 0.0011, 4, 12, 17, I=0.1)
        b = EQ.run("0,001 M Ca2+", "0,0011 M EDTA", 4, 12, 17, I=0.1, solids="none", own="Ca2+ | | 1 0 -1 | -99")
        i = [s["name"] for s in b["species"]].index("Ca(EDTA)")
        for p, q in zip(a["points"], b["points"]):
            self.assertAlmostEqual(p["rows"][1]["frac"], q["c"][i] / 0.001, places=3)

    def test_conditional_constant(self):
        r = EQ.run("0,001 M Ca2+", "0,01 M EDTA", I=0.1, pH_at=10)
        e = next(x for x in r["at"]["conditional"] if x["species"] == "Ca(EDTA)")
        c = dict(zip([s["name"] for s in r["species"]], r["at"]["c"]))
        m = c["Ca2+"] + sum(v for k, v in c.items() if k.startswith("Ca(OH)"))
        self.assertAlmostEqual(e["value"], math.log10(c["Ca(EDTA)"] / (m * r["at"]["ligands"][0]["unbound"])), places=8)

    def test_own_constant_replaces_the_table_value(self):
        r = EQ.run("0,01 M Zn2+", own="Zn2+ | | 1 0 -2 | -11 | s")
        self.assertEqual([(s["name"], s["lgb"]) for s in r["solids"]], [("Zn(OH)₂", -11.0)])
        with self.assertRaises(EQ.EquilibriumError):
            EQ.run("0,01 M Zn2+", own="Cu2+ | | 1 0 -2 | -11 | s")

    def test_messages(self):
        for args, k in ((("",), {}), (("0,01 M Cl-",), {}), (("0,01 M Cu2+; 1 M Cu2+",), {}), (("0 M Cu2+",), {}), (("0,01 M Cu2+", "1 M blabla"), {}),
                        (("0,01 M Cu2+",), {"pH_from": 9, "pH_to": 3}), (("0,01 M Cu2+",), {"pH_at": 40}), (("0,01 M Cu2+",), {"I": -1}),
                        (("0,01 M Cu2+",), {"solids": "x"}), (("0,01 M Cu2+",), {"precipitated": 1.2}), (("0,01 M Cu2+",), {"c_acid": -1}),
                        (("0,01 M Cu2+",), {"c_acid": 900})):
            with self.subTest(args=args, k=k), self.assertRaises(EQ.EquilibriumError):
                EQ.run(*args, **k)
        r = EQ.run("0,01 M Na+", "0,01 M DMG; 0,1 M OH-")
        self.assertTrue(any("kein Komplex im Modell: Na+/DMG" in n for n in r["notes"]))
        self.assertTrue(any("OH⁻ ist immer im Modell" in n for n in r["notes"]))

    def test_two_oxidation_states(self):
        s = EQ.build([("Fe2+", 0.01), ("Fe3+", 0.01)], [("EDTA", 0.01)])
        self.assertEqual([m["sym"] for m in s["metals"]], ["Fe(II)", "Fe(III)"])
        self.assertEqual(len({x["name"] for x in s["species"]}), len(s["species"]))


if __name__ == "__main__":
    unittest.main()