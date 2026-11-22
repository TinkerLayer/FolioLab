"""ISO 6892-1 style values, series statistics, manual evaluation, break criteria; all on synthetic curves with a
known answer (Ramberg-Osgood: Rp0.2 = 250 MPa by construction)."""
import math
import unittest

import numpy as np

import zvsynth as Z
from flps import alloys as alloys_mod
from flps import analyse
from flps import iso6892 as iso
from flps.parser import parse_bytes


ALLOYS = alloys_mod.load_alloys()


def ro_curve(E=70000.0, rp=250.0, n=15.0, smax=330.0, pts=4000):
    s = np.linspace(0, smax, pts)
    eps = s / E + 0.002 * (s / rp) ** n
    return Z.with_break(eps, s)


class OffsetYield(unittest.TestCase):
    def test_rp02_matches_construction(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al")
        self.assertAlmostEqual(r.kv["Rp02"]["y"], 250.0, delta=1.5)
        self.assertFalse(r.kv["Rp02"]["apparent"])
        # the 2 % threshold is a different quantity and stays labelled as such
        self.assertLess(r.kv["yield"]["y"], 240)

    def test_rp_offset_setting(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al", cfgkw={"rp_offset_pct": 0.1})
        # Rp0.1 from the closed form: eps_pl = 0.001 -> sigma = 250 * 0.5**(1/15)
        self.assertAlmostEqual(r.kv["Rp02"]["y"], 250 * 0.5 ** (1 / 15), delta=1.5)

    def test_rt05(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al")
        # total strain 0.5 %: solve s/E + 0.002 (s/250)^15 = 0.005 on the curve itself
        s = np.linspace(0, 330, 200001)
        e = s / 70000 + 0.002 * (s / 250) ** 15
        want = float(np.interp(0.005, e, s))
        self.assertAlmostEqual(r.kv["Rt05"]["y"], want, delta=1.0)

    def test_crosshead_rp_is_marked_apparent(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al", geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0,
                                       "displacement_source": "traverse"})
        self.assertTrue(r.kv["Rp02"]["apparent"])

    def test_upper_lower_yield(self):
        eps, sig = Z.with_break(*Z.steel(6000))
        r = Z.run(eps, sig, "steel")
        yp = r.kv["ReH_ReL"]
        self.assertIsNotNone(yp)
        self.assertAlmostEqual(yp["ReH"], 300.0, delta=3.0)
        self.assertAlmostEqual(yp["ReL"], 280.0, delta=1.0)

    def test_no_yield_point_on_smooth_curve(self):
        eps, sig = ro_curve()
        self.assertIsNone(Z.run(eps, sig, "al").kv["ReH_ReL"])


class Ranking(unittest.TestCase):
    def test_true_material_is_not_downgraded(self):
        """A curve with the data base values of EN AW-6082-T6 (Rp0.2 260, Rm 310): the old 2 % threshold gave a ratio
        of 1.46 against 1.19 and ranked the correct material third as downgraded."""
        lst = alloys_mod.load_alloys()
        a = next(x for x in lst if x.name.startswith("EN AW-6082-T6"))
        eps, sig = ro_curve(rp=a.rp, n=20.0, smax=a.rm)
        raw, nm, c = Z.make(eps, sig, "6082")
        r = analyse.run(parse_bytes(raw, nm), analyse.Config.from_dict(c), lst)
        self.assertAlmostEqual(r.kv["Rp02"]["y"], a.rp, delta=2.0)
        row = next(x for x in r.comparison["rows"] if x["name"] == a.name)
        self.assertEqual(row["status"], "Kandidat")
        above = r.comparison["rows"][:row["rank"] - 1]          # only materials with the same Rm (tie) may rank above
        self.assertTrue(all(abs(x["d_rm_pct"]) < 0.5 for x in above))
        self.assertTrue(r.comparison["ratio_like"])

    def test_threshold_yield_does_not_downgrade(self):
        lst = alloys_mod.load_alloys()
        a = next(x for x in lst if x.name.startswith("EN AW-6082-T6"))
        eps, sig = ro_curve(rp=a.rp, n=20.0, smax=a.rm)
        raw, nm, c = Z.make(eps, sig, "6082", geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0,
                                                    "displacement_source": "traverse"})
        r = analyse.run(parse_bytes(raw, nm), analyse.Config.from_dict(c), lst)
        self.assertFalse(r.comparison["ratio_like"])
        self.assertNotIn("zurückgestuft (Verfestigungsverhältnis)", {x["status"] for x in r.comparison["rows"]})


class AfterFracture(unittest.TestCase):
    def test_z_and_lu(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al", cfgkw={"section": "rund", "a0_mm2": 20.0, "final_diameter_mm": 3.0, "lu_mm": 62.5})
        su = math.pi * 9 / 4
        self.assertAlmostEqual(r.kv["Z_pct"], (20.0 - su) / 20.0 * 100.0, places=9)
        self.assertAlmostEqual(r.kv["A_lu_pct"], 25.0, places=9)

    def test_z_needs_dimensions(self):
        eps, sig = ro_curve()
        self.assertIsNone(Z.run(eps, sig, "al").kv["Z_pct"])

    def test_n_value_of_a_power_law(self):
        # sigma_true = K * eps_pl_true^n exactly; stress rises monotonically, no necking
        K, n_true, E = 600.0, 0.2, 70000.0
        ep = np.linspace(1e-5, 0.25, 4000)
        st = K * ep ** n_true
        et = ep + st / E
        eps = np.expm1(et)
        sig = st / (1 + eps)
        r = Z.run(*Z.with_break(eps, sig), "pl")
        nv = r.kv["n_value"]
        self.assertIsNotNone(nv)
        self.assertAlmostEqual(nv["n"], n_true, delta=0.01)
        self.assertGreater(nv["r2"], 0.999)


class TrueCurveForPage(unittest.TestCase):
    def test_series_carries_the_true_curve_up_to_fmax(self):
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al")
        d = analyse.result_to_dict(r)
        self.assertEqual(len(d["series"]["true_stress"]), r.imax + 1)
        i = r.imax
        self.assertAlmostEqual(d["series"]["true_stress"][i], r.y[i] * (1 + r.strain[i]), places=6)      # σ(1 + ε)
        self.assertAlmostEqual(d["series"]["true_strain"][i], float(np.log1p(r.strain[i])), places=9)    # ln(1 + ε)


class Compliance(unittest.TestCase):
    def test_compliance_correction_restores_modulus(self):
        E, C_kn = 70000.0, 0.01                         # machine compliance 0.01 mm/kN
        s = np.linspace(0, 200, 3000)
        eps_true = s / E
        eps_app = eps_true + (s * 20.0) * (C_kn / 1000.0) / 50.0      # F = s*A0 in N, dL = F*C
        raw, nm, c = Z.make(*Z.with_break(eps_app, s), "c", geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0,
                                                                 "displacement_source": "traverse"})
        f = parse_bytes(raw, nm)
        r0 = analyse.run(f, analyse.Config.from_dict(c), [])
        r1 = analyse.run(f, analyse.Config.from_dict({**c, "compliance_mm_kn": C_kn}), [])
        self.assertAlmostEqual(r0.kv["E_fit"], 1 / (1 / E + 20.0 * (C_kn / 1000.0) / 50.0), delta=200)   # apparent
        self.assertAlmostEqual(r1.kv["E_fit"], E, delta=E * 0.005)


class BreakCriteria(unittest.TestCase):
    def _gradual(self):
        eps, sig = Z.steel(3000)
        e2 = np.append(eps, eps[-1] + np.linspace(0, 0.004, 50)[1:])
        s2 = np.append(sig, np.linspace(sig[-1], 0.05 * sig.max(), 50)[1:])
        return e2, s2

    def test_default_finds_no_break_without_a_collapse(self):
        r = Z.run(*self._gradual(), "g")
        self.assertIsNone(r.kv["break"])

    def test_fall_criterion_finds_it(self):
        e2, s2 = self._gradual()
        r = Z.run(e2, s2, "g", cfgkw={"break_fall_pct": 10})
        self.assertIsNotNone(r.kv["break"])
        self.assertIsNotNone(r.kv["At_pct"])
        self.assertIsNotNone(r.kv["A_pct"])
        i = r.kv["break"]["idx"]
        self.assertGreaterEqual(r.y[i], 0.10 * r.y.max())
        self.assertLess(r.y[i + 1], 0.10 * r.y.max())

    def test_manual_break(self):
        e2, s2 = self._gradual()
        i = 3010
        r = Z.run(e2, s2, "g", cfgkw={"ops": [{"op": "break", "idx": i}]})
        self.assertEqual(r.kv["break"]["idx"], i)
        self.assertAlmostEqual(r.kv["At_pct"], 100 * (e2[i] - e2[0]), delta=0.01)


class ManualEvaluation(unittest.TestCase):
    def test_manual_fit_window_sets_modulus(self):
        eps, sig = Z.with_break(*Z.steel(3000))
        r = Z.run(eps, sig, "s", cfgkw={"ops": [{"op": "fit", "idx": 2, "hi": 12}]})
        self.assertEqual((r.fit.lo, r.fit.hi), (2, 12))
        self.assertAlmostEqual(r.kv["E_fit"], Z.E, delta=Z.E * 1e-4)

    def test_trim_start_and_end(self):
        eps, sig = Z.with_break(*Z.steel(3000))
        base = Z.run(eps, sig, "s")
        r = Z.run(eps, sig, "s", cfgkw={"ops": [{"op": "trim_start", "idx": 100}, {"op": "trim_end", "idx": 2500}]})
        self.assertEqual(r.prep.offset, 100)
        self.assertEqual(r.prep.n_total, 2401)
        self.assertAlmostEqual(r.kv["max"]["y"], float(sig[100:2501].max()), places=1)
        self.assertNotEqual(r.kv["n_total"], base.kv["n_total"])

    def test_invalid_ops_are_dropped(self):
        c = analyse.Config.from_dict({"ops": [{"op": "nope", "idx": 1}, {"op": "fit", "idx": "x", "hi": 3},
                                              {"op": "break", "idx": -4}, {"op": "break", "idx": 7}]})
        self.assertEqual(c.ops, [{"op": "break", "idx": 7}])

    def test_defaults_do_not_appear_in_to_dict(self):
        d = analyse.Config().to_dict()
        for k in ("ops", "rp_offset_pct", "compliance_mm_kn", "modulus_method"):
            self.assertNotIn(k, d)
        self.assertIn("ops", analyse.Config.from_dict({"ops": [{"op": "break", "idx": 3}]}).to_dict())

    def test_modulus_stress_range_on_a_stiffening_curve(self):
        # polymer: initial modulus 3 GPa, saturating; chord 10-40 % of Rm is much closer to it than the steepest window
        E_p = 3000.0
        eps = np.linspace(0, 0.06, 3000)
        sig = 60 * np.tanh(E_p * eps / 60)
        eps, sig = np.append(eps, [0.0601, 0.0602]), np.append(sig, [0.2, 0.1])
        r = Z.run(eps, sig, "p", cfgkw={"modulus_method": "stress", "modulus_lo": 5, "modulus_hi": 15})
        self.assertAlmostEqual(r.kv["E_fit"], E_p, delta=E_p * 0.03)
        r2 = Z.run(eps, sig, "p", cfgkw={"modulus_method": "strain", "modulus_lo": 0.05, "modulus_hi": 0.25})
        self.assertAlmostEqual(r2.kv["E_fit"], E_p, delta=E_p * 0.03)


class CsvImport(unittest.TestCase):
    def _text(self, sep=";", dec=","):
        eps, sig = Z.with_break(*Z.steel(300))
        lines = ["Prüfprotokoll", "Querschnitt: 20 mm²", "Messlänge: 50 mm", "", sep.join(["Weg [mm]", "Kraft [N]", "Zeit [s]"])]
        t = np.arange(len(eps)) * 0.1
        for e, s, tt in zip(eps, sig, t):
            vals = [f"{e * 50:.5f}", f"{s * 20:.4f}", f"{tt:.2f}"]
            lines.append(sep.join(v.replace(".", dec) for v in vals))
        return "\n".join(lines).encode("cp1252"), eps, sig

    def test_semicolon_decimal_comma_file_to_evaluation(self):
        from flps import csvimport, dataset as ZD
        data, eps, sig = self._text()
        ds, info = csvimport.read(data, "maschine.csv")
        self.assertEqual(info["sep"], ";")
        self.assertTrue(info["dec_comma"])
        ci = ZD.columns_info(ds)
        self.assertEqual({c["name"]: c["q"] for c in ci["columns"]}, {"Weg": "length", "Kraft": "force", "Zeit": "time"})
        self.assertEqual(ci["guess"]["ext"], ds.columns[0]["key"])
        raw, nm, cfg = ZD.make_raw(ds, ci["guess"], {"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0,
                                                    "displacement_source": "probe"},
                                   {"share": None, "title": "maschine", "version": 1, "mode": "csv", "file": "maschine.csv",
                                    "created": "2026-01-01T00:00:00"})
        r = analyse.run(parse_bytes(raw, nm), analyse.Config.from_dict(cfg), [])
        self.assertAlmostEqual(r.kv["Rm"], float(sig.max()), delta=0.5)
        self.assertAlmostEqual(r.kv["At_pct"], 25.0, delta=0.05)
        self.assertEqual(r.device["origin"]["mode"], "csv")

    def test_tab_separated_with_point_and_unit_in_header(self):
        from flps import csvimport
        data, _e, _s = self._text("\t", ".")
        ds, info = csvimport.read(data, "x.txt")
        self.assertEqual(info["sep"], "\t")
        self.assertFalse(info["dec_comma"])
        self.assertEqual([c["unit"] for c in ds.columns], ["mm", "N", "s"])

    def test_no_table_is_a_readable_error(self):
        from flps import csvimport
        with self.assertRaises(ValueError):
            csvimport.read(b"nur Text\nkeine Zahlen\n", "x.csv")


class DataQuality(unittest.TestCase):
    def test_nan_force_is_dropped_with_warning(self):
        from datetime import timedelta
        eps, sig = Z.with_break(*Z.steel(300))
        raw, nm, c = Z.make(eps, sig, "n")
        f = parse_bytes(raw, nm)
        f.points[50].force = float("nan")
        r = analyse.run(f, analyse.Config.from_dict(c), [])
        self.assertTrue(math.isfinite(r.kv["max"]["y"]))
        self.assertIn("8.1", {w["code"] for w in r.warnings})

    def test_backwards_time_warns(self):
        from datetime import timedelta
        eps, sig = Z.with_break(*Z.steel(300))
        raw, nm, c = Z.make(eps, sig, "n")
        f = parse_bytes(raw, nm)
        f.points[100].timestamp = f.points[100].timestamp - timedelta(seconds=400)
        r = analyse.run(f, analyse.Config.from_dict(c), [])
        self.assertIn("8.2", {w["code"] for w in r.warnings})

    def test_too_few_points_is_a_clear_error(self):
        eps, sig = Z.with_break(*Z.steel(300))
        raw, nm, c = Z.make(eps, sig, "n")
        f = parse_bytes(raw, nm)
        f.points = f.points[:4]
        with self.assertRaises(ValueError) as cm:
            analyse.run(f, analyse.Config.from_dict(c), [])
        self.assertIn("mindestens", str(cm.exception))


class SeriesStatistics(unittest.TestCase):
    def test_mean_s_cv_ci(self):
        v = [310.0, 312.0, 308.0, 311.0, 309.0]
        st = iso.stats(v)
        self.assertEqual(st["n"], 5)
        self.assertAlmostEqual(st["mean"], 310.0)
        self.assertAlmostEqual(st["s"], math.sqrt(2.5))              # hand calculation: sum of squares 10, /4
        self.assertAlmostEqual(st["cv"], math.sqrt(2.5) / 310 * 100)
        self.assertAlmostEqual(st["ci"], 2.7764451 * math.sqrt(2.5) / math.sqrt(5), places=5)   # t(0.975, 4) = 2.7764451

    def test_grubbs_flags_the_outlier(self):
        # G = 1.7 would be below the critical value; 5 values with one far out are flagged
        vals = [200.0, 201.0, 199.0, 200.5, 250.0]
        self.assertEqual(iso.grubbs(vals), 4)
        self.assertIsNone(iso.grubbs([200.0, 201.0, 199.0, 200.5, 202.0]))
        self.assertIsNone(iso.grubbs([1.0, 2.0]))

    def test_exclusion_changes_the_mean_not_the_values(self):
        eps, sig = Z.with_break(*Z.steel(600))
        rs = [Z.run(eps, sig * f, f"p{i}") for i, f in enumerate((1.0, 1.01, 0.99, 0.5))]
        full = iso.series_stats(rs)
        ex = iso.series_stats(rs, exclude={3})
        rm = next(x for x in full["rows"] if x["key"] == "Rm")
        rm_ex = next(x for x in ex["rows"] if x["key"] == "Rm")
        self.assertEqual(rm["n"], 4)
        self.assertEqual(rm_ex["n"], 3)
        self.assertEqual(rm["values"], rm_ex["values"])
        self.assertAlmostEqual(rm_ex["mean"], float(np.mean(rm_ex["values"][:3])))
        self.assertEqual(rm["outlier"], 3)


class BundleContent(unittest.TestCase):
    @staticmethod
    def _files(bd, name):
        import base64
        return base64.b64decode(bd["files"][name]).decode()

    def _series(self, factors=(1.0, 1.01, 0.99), names=None, exclude=()):
        from flps import bundle
        eps, sig = ro_curve()
        rs = []
        for i, f in enumerate(factors):
            r = Z.run(eps, sig * f, "p", alloys=ALLOYS)
            r.name = (names or [f"Probe_{i + 1}" for i in range(len(factors))])[i]
            rs.append(r)
        items = [{"name": r.name, "config": {}, **({"exclude": True} if i in exclude else {})} for i, r in enumerate(rs)]
        return rs, bundle.build(rs, {}, {"items": items}, lang="de")

    def test_series_bundle_has_methods_statistics_and_unique_ids(self):
        rs, bd = self._series()
        text = self._files(bd, "text-methodik.tex")
        self.assertIn("Mittelwert", text)
        vals = self._files(bd, "values.tex")
        rm = [r.kv["Rm"] for r in rs]
        self.assertIn(r"{serie-Rm-n}{3}", vals)
        self.assertIn(r"serie-Rm-mean}{%d\,MPa}" % round(sum(rm) / 3), vals)
        self.assertIn("serie-E-mean", vals)               # E and A are in the series now
        self.assertIn("serie.tex", bd["files"])
        self.assertTrue(any(i.get("kind") == "text" for i in bd["items"]))

    def test_exclusion_is_applied_and_named(self):
        rs, bd = self._series((1.0, 1.01, 0.99, 0.6), exclude={3})
        vals = self._files(bd, "values.tex")
        mean3 = sum(r.kv["Rm"] for r in rs[:3]) / 3
        self.assertIn(r"serie-Rm-n}{3}", vals)
        self.assertIn(r"serie-Rm-mean}{%d\,MPa}" % round(mean3), vals)
        self.assertIn("ausgeschlossen", self._files(bd, "text-methodik.tex"))
        self.assertIn("*", self._files(bd, "vergleich.tex"))

    def test_long_names_with_same_prefix_keep_their_own_values(self):
        names = ["Zugversuch_Alu6082_T6_01", "Zugversuch_Alu6082_T6_02"]
        rs, bd = self._series((1.0, 1.1), names=names)
        vals = self._files(bd, "values.tex")
        import re
        got = dict(re.findall(r"\\labset\{[^}]*\}\{(zugversuch-alu6082-t[^}]*-max)\}\{([^}]*)\}", vals)) or \
            dict(re.findall(r"\{(zugversuch-alu6082-t[^}]*-max)\}\{([^}]*)\}", vals))
        self.assertEqual(len(got), 2)
        self.assertEqual(sorted(got.values()), sorted(f"{round(r.kv['max']['y'])}\\,MPa" for r in rs))

    def test_single_bundle_reports_new_values_only_when_measured(self):
        from flps import bundle
        eps, sig = ro_curve()
        r = Z.run(eps, sig, "al", alloys=ALLOYS)
        bd = bundle.build([r], {}, {"items": [{"name": "al", "config": {}}]}, lang="en")
        self.assertIn("{Rp02}", self._files(bd, "values.tex"))
        self.assertIn("proof strength", self._files(bd, "text-methodik.tex").lower())
        self.assertIn("not checked", self._files(bd, "refs.bib"))
        r2 = Z.run(eps, sig, "al", geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0, "displacement_source": "traverse"}, alloys=ALLOYS)
        bd2 = bundle.build([r2], {}, {"items": [{"name": "al", "config": {}}]}, lang="en")
        self.assertNotIn("{Rp02}", self._files(bd2, "values.tex"))

    def test_strict_ids(self):
        import labbundle
        from flps import bundle
        old = labbundle.Bundle.strict_ids
        labbundle.Bundle.strict_ids = True
        try:
            self._series((1.0, 1.01, 0.99), names=["Probe_A_Alu6082_T6_01", "Probe_A_Alu6082_T6_02", "Probe_A_Alu6082_T6_03"])
            eps, sig = ro_curve()
            bundle.build([Z.run(eps, sig, "al", alloys=ALLOYS)], {}, {"items": [{"name": "al", "config": {}}]}, lang="de")
        finally:
            labbundle.Bundle.strict_ids = old

    def test_protocol_is_named_in_the_methods(self):
        from flps import bundle
        e2, s2 = Z.steel(3000)
        r = Z.run(*Z.with_break(e2, s2), "s", cfgkw={"ops": [{"op": "trim_start", "idx": 10}], "compliance_mm_kn": 0.0}, alloys=ALLOYS)
        bd = bundle.build([r], {}, {"items": [{"name": "s", "config": {}}]}, lang="en")
        self.assertIn("trimmed", self._files(bd, "text-methodik.tex"))


if __name__ == "__main__":
    unittest.main()
