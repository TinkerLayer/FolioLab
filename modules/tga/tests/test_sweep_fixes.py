"""Regression tests for the full-sweep fixes (wrong results, data loss, report truth). Reference values are built
independently of the module: from the construction of the synthetic curves, not from the code under test."""
from __future__ import annotations

import base64
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from tga import bundle as B  # noqa: E402
from tga import composition as CO  # noqa: E402
from tga import kinetics as KI  # noqa: E402
from tga import process as PR  # noqa: E402
from tga import readers as RD  # noqa: E402
from tga import steps as ST  # noqa: E402
from tga import synth as SY  # noqa: E402
from tga.readers import Run  # noqa: E402


def bfile(b, name):
    return base64.b64decode(b["files"].get(name, "")).decode("utf-8")


def methods_text(b):
    return bfile(b, "text-methodik.tex")


# ----------------------------------------------------------------------------- A3: round trip keeps the extra columns
class CsvRoundTrip(unittest.TestCase):
    def test_extra_columns_and_notes_survive(self):
        t = np.arange(0, 40, 0.1)
        T = 25 + 10 * t
        gas = (t > 20).astype(float)
        run = Run("S", T, 10 - 0.01 * t, "mg", t, 10.0,
                  {"rate": 10.0, "gas": "N₂", "gas_names": ["N₂", "Luft"], "hf_unit": "mW", "origin": "A minus Leerkurve B",
                   "derived": "A minus Leerkurve B", "m0_from": "erster Messwert", "read_notes": ["Temperatur als Kelvin gelesen."],
                   "ref_mg": 9.9, "ref": "Bezugsmasse: Masse bei 120 °C"},
                  {"Tprog": T + 1.5, "gas": gas, "hf": np.sin(t), "seg": (t > 10).astype(float) + 1.0})
        r2 = RD.load_bytes(RD.to_csv(run).encode("utf-8"), "x.csv")[0]
        self.assertEqual(sorted(r2.extra), ["Tprog", "gas", "hf", "seg"])
        np.testing.assert_allclose(r2.extra["Tprog"], T + 1.5, atol=1e-3)
        np.testing.assert_allclose(r2.extra["hf"], np.sin(t), atol=1e-5)
        self.assertEqual(PR.gas_switch(r2), PR.gas_switch(run))
        self.assertEqual(r2.meta["gas_names"], ["N₂", "Luft"])
        self.assertEqual(r2.meta["hf_unit"], "mW")
        self.assertEqual(r2.meta["origin"], "A minus Leerkurve B")
        self.assertEqual(r2.meta["derived"], "A minus Leerkurve B")
        self.assertEqual(r2.meta["m0_from"], "erster Messwert")
        self.assertEqual(r2.meta["read_notes"], ["Temperatur als Kelvin gelesen."])
        self.assertAlmostEqual(r2.meta["ref_mg"], 9.9, places=5)
        self.assertEqual(r2.meta["ref"], "Bezugsmasse: Masse bei 120 °C")
        self.assertAlmostEqual(r2.meta["rate"], 10.0)

    def test_percent_with_reference_mass_is_not_rescaled(self):
        t = np.arange(0, 30, 0.1)
        run = Run("P", 25 + 10 * t, 100 - 0.2 * t, "%", t, 10.0, {"ref_mg": 9.5, "ref": "x"})
        r2 = RD.load_bytes(RD.to_csv(run).encode("utf-8"), "x.csv")[0]
        self.assertEqual(r2.unit, "%")
        np.testing.assert_allclose(r2.m, run.m, atol=1e-4)
        self.assertAlmostEqual(r2.mg()[0], 9.5, places=3)         # 100 % = reference mass, not the sample mass


class DerivedRuns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tga import server as S
        cls.S = S
        cls.tmp = TemporaryDirectory()
        S.STATE = S.State(Path(cls.tmp.name))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_export_folder_has_characteristic_values_and_composition(self):
        S = self.S
        iid = S.load_file(*SY.make("oxalat")[0])[0]["id"]
        out = S.export({"id": iid, "state": {"composition": {"preset": "free", "params": {"bounds": [300.0]}}}, "overwrite": True})
        self.assertTrue({"tg_dtg.png", "lauf.csv", "stufen.csv", "kennwerte.csv", "zusammensetzung.csv", "protokoll.txt"} <= set(out["files"]))
        txt = (Path(out["folder"]) / "kennwerte.csv").read_text(encoding="utf-8-sig")
        self.assertIn("Rueckstand_%", txt)
        # residue of the synthetic oxalate: 100 - (12.33 + 19.17 + 30.12) = 38.38 %, written with a decimal comma
        self.assertIn("38,3", txt)

    def test_blank_correction_keeps_gas_and_reports_the_blank(self):
        S = self.S
        raw, name = SY.make("elastomer")[0]
        base = S.load_file(raw, name)[0]
        t, T, m, gas = SY.filled_polymer()
        blank_m = 15.0 + 0.0005 * (T - T[0])               # slow apparent mass gain of the empty pan
        blank_raw = SY.csv_text("Leerkurve Test", t, T, blank_m, 15.0, 20).encode("utf-8")
        blank = S.load_file(blank_raw, "blank.csv")[0]
        out = S.derive({"op": "blank", "ids": [base["id"], blank["id"]], "axis": "T"})[0]
        r = S.item(out["id"]).run
        self.assertIn("gas", r.extra)                      # was lost in the CSV round trip before
        self.assertIsNotNone(PR.gas_switch(r))
        self.assertIn("Leerkurve", r.meta["derived"])
        # independent reference: sample mass minus the blank's apparent gain at the same temperature (below 600 °C)
        orig = S.item(base["id"]).run
        k = int(np.nonzero(orig.T >= 400)[0][0])
        j = int(np.nonzero(r.T >= 400)[0][0])
        self.assertAlmostEqual(r.m[j], orig.m[k] - 0.0005 * (orig.T[k] - T[0]), delta=0.002)
        # the composition keeps the soot/ash separation, and the report states that a blank was subtracted
        comp = CO.compose(r, "e1131")
        self.assertTrue(any("Brennbares" in x["name"] for x in comp["rows"]), comp["warnings"])
        raw_d = S.STATE.items[out["id"]].raw
        for lang in ("de", "en"):
            b = B.build([(raw_d, "derived.csv", None, {"composition": {"preset": "e1131"}})], {"items": [{"name": "derived.csv"}]}, lang=lang)
            self.assertIn("Leerkurve" if lang == "de" else "Leerkurve", methods_text(b))


# ----------------------------------------------------------------------------- A2: D7582 hold
def d7582_run(hold1=30.0):
    """3 % moisture lost during the hold at 107 °C, 20 % volatiles on the ramp to 950 °C (then held), 10 % fixed carbon
    burnt in the air hold; 67 % ash (as determined)."""
    prog = [("ramp", 107, 10), ("iso", hold1), ("ramp", 950, 20), ("iso", 30), ("iso", 30)]
    t, T = SY.program(prog)
    i107 = int(np.nonzero(T >= 107 - 1e-9)[0][0])
    t_h0 = t[i107]
    i950 = int(np.nonzero(T >= 950 - 1e-9)[0][0])
    t_split = t[i950] + 30.0
    moist = np.where(t > t_h0, 3.0 * (1 - np.exp(-(t - t_h0) / 4.0)), 0.0)
    vol = 20.0 / (1 + np.exp(-(T - 450.0) / 25.0))
    fc = np.where(t > t_split + 0.1, 10.0 * (1 - np.exp(-(t - t_split - 0.1) / 4.0)), 0.0)   # burning starts just after the switch
    pct = 100.0 - moist - vol - fc
    gas = (t > t_split).astype(float)
    return Run("D7582", T, pct / 10.0, "mg", t, 10.0, {"gas_names": ["N₂", "Luft"], "gas": "N₂"}, {"gas": gas}), (3.0, 20.0, 67.0, 10.0)


class D7582Hold(unittest.TestCase):
    def rows(self, run):
        c = CO.compose(run, "d7582")
        return {r["name"]: r for r in c["rows"]}, c

    def test_moisture_and_volatiles_read_after_the_hold(self):
        run, (moist, vol, ash, fc) = d7582_run()
        rows, c = self.rows(run)
        self.assertAlmostEqual(rows["Feuchte"]["pct"], moist, delta=0.05)
        self.assertAlmostEqual(rows["Flüchtige Bestandteile"]["pct"], vol, delta=0.1)
        self.assertAlmostEqual(rows["Asche"]["pct"], ash, delta=0.1)
        self.assertAlmostEqual(rows["Fixer Kohlenstoff (Differenz)"]["pct"], fc, delta=0.1)
        self.assertTrue(c["hold"]["T1"])
        self.assertFalse(any("Kein isothermer" in w for w in c["warnings"]))

    def test_without_hold_the_value_is_read_on_arrival_and_warned(self):
        t, T = SY.program([("ramp", 950, 10), ("iso", 5)])
        m = 10.0 - 0.003 * np.clip(T - 25, 0, None) / 10
        run = Run("noiso", T, m, "mg", t, 10.0, {})
        c = CO.compose(run, "d7582")
        self.assertFalse(c["hold"]["T1"])
        self.assertTrue(any("Kein isothermer" in w for w in c["warnings"]))

    def test_report_names_the_reading_point(self):
        run, _ = d7582_run()
        # the report text is built from the stored CSV of the run
        raw = RD.to_csv(run).encode("utf-8")
        for lang, key in (("de", "Haltestufe"), ("en", "isothermal hold")):
            b = B.build([(raw, "d.csv", None, {"composition": {"preset": "d7582"}})], {"items": [{"name": "d.csv"}]}, lang=lang)
            self.assertIn(key, methods_text(b))


# ----------------------------------------------------------------------------- A4 / A10: reference mass
class ReferenceMass(unittest.TestCase):
    def run_with_ref(self):
        T = np.arange(25.0, 700.0, 0.2)
        t = (T - 25.0) / 10.0
        m = 10.0 - 0.01 * (T - 25.0)                       # mg, linear loss of 0.01 mg/K
        return Run("L", T, m, "mg", t, 10.0, {"rate": 10.0})

    def test_residue_mg_uses_the_reference_mass(self):
        run = self.run_with_ref()
        proc = PR.apply(run, [{"op": "ref_mass", "mode": "at_T", "T": 120}]).run
        ref = float(run.m[np.nonzero(run.T >= 120)[0][0]])
        self.assertAlmostEqual(proc.meta["ref_mg"], ref, places=6)
        c = CO.compose(proc, "free", {"bounds": [300.0]})
        res = next(r for r in c["rows"] if r["name"] == "Rückstand")
        end_mg = float(np.median(run.m[-3:]))               # independent of the code: raw end mass in mg
        self.assertAlmostEqual(res["mg"], end_mg, delta=1e-6)
        self.assertAlmostEqual(ST.residue(proc)["end_mg"], end_mg, delta=1e-6)

    def test_buoyancy_in_percent_refers_to_the_reference_mass(self):
        run = self.run_with_ref()
        proc = PR.apply(run, [{"op": "ref_mass", "mode": "at_T", "T": 120}]).run
        ref = proc.meta["ref_mg"]
        corrected = PR.apply_step(proc, {"op": "buoyancy", "c": 10.0, "T0": 25})      # 10 µg/K = 0.01 mg/K
        j = int(np.nonzero(proc.T >= 400)[0][0])
        expected = proc.m[j] - 0.010 * (proc.T[j] - 25.0) / ref * 100.0
        self.assertAlmostEqual(corrected.m[j], expected, delta=1e-9)

    def test_tx_percent_uses_100_percent_of_the_reference_mass(self):
        run = self.run_with_ref()
        proc = PR.apply(run, [{"op": "ref_mass", "mode": "at_T", "T": 120}]).run
        ref = float(run.m[np.nonzero(run.T >= 120)[0][0]])
        target_mg = 0.95 * ref                              # 5 % of the reference mass lost
        T5_true = 25.0 + (10.0 - target_mg) / 0.01
        got = ST.loss_temperatures(proc)["5"]["T"]
        self.assertAlmostEqual(got, T5_true, delta=0.3)


# ----------------------------------------------------------------------------- A6 / B3: kinetics
def csv_runs(rates, header_rates=None, replicates=1):
    A = SY.A_for_peak(180.0, 450.0, 10.0)
    runs = []
    for i, b in enumerate(rates):
        for rep in range(replicates):
            t, T = SY.program([("ramp", 700, b)], dt=min(0.05, 0.5 / b))
            m = SY.simulate([dict(frac=0.97, Ea=180.0, A=A, n=1.0)], t, T, 8.0, noise=0.0003, seed=int(b) * 10 + rep)
            hr = (header_rates or rates)[i]
            raw = SY.csv_text(f"P {b:g}-{rep}", t, T, m, 8.0, hr).encode("utf-8")
            runs.append(RD.load_bytes(raw, f"p{b:g}_{rep}.csv")[0])
    return runs


class KineticsRates(unittest.TestCase):
    def test_wrong_header_rate_is_replaced_by_the_measured_one(self):
        runs = csv_runs((5, 10, 20), header_rates=(5, 20, 40))
        res = KI.run_all(runs, 300, 600)
        self.assertEqual([round(r["beta"]) for r in res["runs"]], [5, 10, 20])
        for m in ("friedman", "ofw", "kas"):
            self.assertAlmostEqual(res["iso"]["summary"][m]["mean"], 180.0, delta=6.0, msg=m)
        self.assertTrue(any("weicht" in w for w in res["iso"]["warnings"]))

    def test_matching_header_rate_gives_no_warning(self):
        res = KI.run_all(csv_runs((5, 10, 20)), 300, 600)
        self.assertFalse(any("weicht" in w for w in res["iso"]["warnings"]))

    def test_replicates_at_one_rate_are_averaged(self):
        runs = csv_runs((5, 10, 20), replicates=2)
        res = KI.run_all(runs, 300, 600)                    # raised "same heating rate" before
        self.assertEqual(len(res["runs"]), 6)
        self.assertEqual([g["n"] for g in res["replicates"]], [2, 2, 2])
        self.assertEqual(len(res["iso"]["betas"]), 3)
        self.assertAlmostEqual(res["iso"]["summary"]["friedman"]["mean"], 180.0, delta=6.0)
        self.assertAlmostEqual(res["kissinger"]["E"], 180.0, delta=6.0)

    def test_two_distinct_rates_still_fail(self):
        with self.assertRaises(KI.KinError):
            KI.run_all(csv_runs((5, 10), replicates=2), 300, 600)

    def test_report_survives_replicates_and_too_few_rates(self):
        runs = csv_runs((5, 10, 20), replicates=2)
        items = []
        for i, r in enumerate(runs):
            items.append((RD.to_csv(r).encode("utf-8"), f"r{i}.csv", None, {}))
        req = {"items": [{"name": x[1]} for x in items], "kinetics": {"T_lo": 300, "T_hi": 600}}
        b = B.build(items, req, lang="de")
        txt = methods_text(b)
        self.assertIn("gemittelt", txt)
        self.assertIn("tga-doyle", bfile(b, "refs.bib"))     # Doyle is named in the text, so it is in the bibliography
        self.assertNotIn("ICTAC 2011, 2020", txt)
        two = [x for x in items if "r0" in x[1] or "r1" in x[1] or "r2" in x[1] or "r3" in x[1]]
        req2 = {"items": [{"name": x[1]} for x in two], "kinetics": {"T_lo": 300, "T_hi": 600}}
        b2 = B.build(two, req2, lang="en")                  # 4 runs, 2 rates: the report is built without kinetics
        self.assertIn("kinetics were not calculated", methods_text(b2))


# ----------------------------------------------------------------------------- B1 / B2: step detection
def two_step_run(noise, seed, gain=False):
    t, T = SY.program([("ramp", 700, 10)], dt=0.05)
    steps = [dict(frac=0.10, Ea=150, A=SY.A_for_peak(150, 300, 10)), dict(frac=-0.08 if gain else 0.05, Ea=200, A=SY.A_for_peak(200, 500, 10))]
    m = SY.simulate(steps, t, T, 10.0, noise=noise, seed=seed)
    return Run("N", T, m, "mg", t, 10.0, {"rate": 10.0})


class StepDetection(unittest.TestCase):
    def test_clean_curve_two_steps(self):
        st = ST.analyse(two_step_run(0.0, 0))["steps"]
        self.assertEqual(len(st), 2)
        self.assertAlmostEqual(st[0]["loss"], 10.0, delta=0.4)
        self.assertAlmostEqual(st[1]["loss"], 5.0, delta=0.3)

    def test_noise_does_not_split_steps(self):
        # 0.02 % of the sample mass (2 µg on 10 mg): 6 to 12 fragments before, two steps now
        for seed in range(4):
            res = ST.analyse(two_step_run(0.002, seed))
            st = res["steps"]
            self.assertEqual(len(st), 2, (seed, [round(s["loss"], 2) for s in st]))
            self.assertAlmostEqual(st[0]["loss"], 10.0, delta=0.5)
            self.assertAlmostEqual(st[1]["loss"], 5.0, delta=0.5)

    def test_mass_gain_is_a_signed_step(self):
        res = ST.analyse(two_step_run(0.0, 0, gain=True))
        st = res["steps"]
        self.assertEqual(len(st), 2)
        self.assertFalse(st[0]["gain"])
        self.assertTrue(st[1]["gain"])
        self.assertAlmostEqual(st[1]["loss"], -8.0, delta=0.5)               # 8 % gain, built into the curve
        self.assertGreater(st[1]["T_peak"], 450)
        self.assertLess(st[1]["T_peak"], 550)

    def test_very_noisy_curve_is_flagged(self):
        res = ST.analyse(two_step_run(0.15, 1))
        self.assertTrue(res["noisy"] or res["width"] > 4.0)

    def test_noise_estimate_matches_the_added_noise(self):
        rng = np.random.default_rng(3)
        m = 100 - np.linspace(0, 30, 4000) + rng.normal(0, 0.05, 4000)
        self.assertAlmostEqual(ST.mass_noise(m), 0.05, delta=0.005)


# ----------------------------------------------------------------------------- report truth
class ReportTruth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = SY.make("oxalat")[0]

    def test_guessed_sample_mass_is_not_called_weighed(self):
        raw = b"\n".join(x for x in self.raw.split(b"\n") if not x.startswith(b"# Einwaage"))
        run = RD.load_bytes(raw, "a.csv")[0]
        self.assertEqual(run.meta.get("m0_from"), "erster Messwert")
        b = B.build([(raw, "a.csv", None, {})], {"items": [{"name": "a.csv"}]}, lang="en")
        self.assertIn("assumed from the first reading", methods_text(b))
        b = B.build([(raw, "a.csv", None, {})], {"items": [{"name": "a.csv"}]}, lang="de")
        self.assertIn("angenommen", methods_text(b))

    def test_mean_row_only_for_marked_replicates(self):
        items = [(self.raw, "a.csv", None, {}), (self.raw.replace(b"Calciumoxalat", b"Zweite Probe"), "b.csv", None, {})]
        b = B.build(items, {"items": [{"name": "a.csv"}, {"name": "b.csv"}]}, lang="en")
        self.assertNotIn("Mean", bfile(b, "vergleich.tex"))
        b = B.build(items, {"items": [{"name": "a.csv"}, {"name": "b.csv"}], "unc_replicates": True}, lang="en")
        self.assertIn("Mean", bfile(b, "vergleich.tex"))

    def test_comparison_describes_every_run(self):
        t, T = SY.program([("ramp", 900, 20)], dt=0.05)
        m = SY.simulate([dict(frac=0.3, Ea=150, A=SY.A_for_peak(150, 400, 20))], t, T, 8.0, noise=0.0003)
        raw2 = SY.csv_text("Zweite Probe", t, T, m, 8.0, 20).encode("utf-8")
        items = [(self.raw, "a.csv", None, {}), (raw2, "b.csv", None, {"pipeline": [{"op": "smooth", "method": "sg", "points": 21, "order": 2}]})]
        b = B.build(items, {"items": [{"name": "a.csv"}, {"name": "b.csv"}]}, lang="en")
        txt = methods_text(b)
        self.assertIn("For Zweite Probe", txt)
        self.assertIn("heating rate 20.0", txt)             # the conditions of the second run, not only the first
        self.assertIn("Savitzky", txt)
        same = [(self.raw, "a.csv", None, {}), (self.raw.replace(b"Calciumoxalat", b"Zweite Probe"), "b.csv", None, {})]
        b = B.build(same, {"items": [{"name": "a.csv"}, {"name": "b.csv"}]}, lang="en")
        self.assertIn("same processing", methods_text(b))


GERMAN = ("nicht", "Kein ", "Heizrate", "Messrauschen", "Haltestufe", "Spalte", "Masse ", "Stufen ", "wurde", "Läufe")


class Bilingual(unittest.TestCase):
    """An English report or page response has no German warnings, notes or row names."""

    def assertNoGerman(self, text):
        for w in GERMAN:
            self.assertNotIn(w, text, text)

    def test_composition_warnings_and_rows(self):
        run, _ = d7582_run()
        t, T = SY.program([("ramp", 950, 10), ("iso", 5)])
        flat = Run("noiso", T, 10.0 - 0.003 * np.clip(T - 25, 0, None) / 10, "mg", t, 10.0, {})
        c = CO.compose(flat, "d7582", lang="en")
        self.assertTrue(c["warnings"])
        self.assertNoGerman(" ".join(c["warnings"]))
        self.assertEqual(c["rows"][0]["name"], "Moisture")
        self.assertEqual(CO.compose(run, "d7582", lang="en")["label"][:9], "Proximate")

    def test_step_and_kinetics_warnings(self):
        res = ST.analyse(two_step_run(0.15, 1), lang="en")
        self.assertTrue(res["warnings"])
        self.assertNoGerman(" ".join(res["warnings"]))
        runs = csv_runs((5, 10, 20), header_rates=(5, 20, 40))
        k = KI.run_all(runs, 300, 600, lang="en")
        warn = " ".join(k["iso"]["warnings"])
        self.assertIn("differs", warn)
        self.assertNoGerman(warn)

    def test_read_notes_are_pairs_and_the_report_picks_one(self):
        from tga.lang import one
        csv = (b"# Probe: K\n# Einwaage: 10 mg\nTemperatur;Zeit/min;Masse/mg\n" + b"\n".join(
            f"{300 + 10 * i};{i};{10 - 0.01 * i}".encode() for i in range(60)) + b"\n")
        run = RD.load_bytes(csv, "k.csv")[0]
        notes = run.meta.get("read_notes") or []
        self.assertTrue(notes and " ‖ " in notes[0], notes)
        self.assertIn("Kelvin", one(notes[0], "de"))
        self.assertIn("kelvin", one(notes[0], "en"))
        b = B.build([(csv, "k.csv", None, {})], {"items": [{"name": "k.csv"}]}, lang="en")
        txt = methods_text(b)
        self.assertIn("read as kelvin", txt)
        self.assertNotIn("Kelvin gelesen", txt)

    def test_backwards_time_is_reported_not_hidden(self):
        from tga.lang import one
        rows = [f"{300 + 10 * i};{i if i < 30 else i - 30};{10 - 0.01 * i}" for i in range(60)]
        csv = ("# Einwaage: 10 mg\nTemperatur/°C;Zeit/min;Masse/mg\n" + "\n".join(rows) + "\n").encode()
        notes = RD.load_bytes(csv, "z.csv")[0].meta.get("read_notes") or []
        self.assertTrue(any("nicht monoton" in one(n, "de") for n in notes), notes)
        self.assertTrue(any("not monotonic" in one(n, "en") for n in notes), notes)

    def test_report_rows_follow_the_language(self):
        run, _ = d7582_run()
        raw = RD.to_csv(run).encode("utf-8")
        b = B.build([(raw, "d.csv", None, {"composition": {"preset": "d7582"}})], {"items": [{"name": "d.csv"}]}, lang="en")
        tab = bfile(b, "zusammensetzung.tex")
        self.assertIn("Moisture", tab)
        self.assertNotIn("Feuchte", tab)

    def test_meta_has_english_labels(self):
        from tga import server as S
        with TemporaryDirectory() as tmp:
            S.STATE = S.State(Path(tmp))
            m = S.meta_payload()
        self.assertTrue(all("label_en" in p for d in m["ops"].values() for p in d["params"]))
        self.assertEqual(m["presets"]["e1131"]["label_en"][:11], "Composition")
        self.assertTrue(all("label_en" in r for r in m["reactions"]))
        self.assertEqual(set(m["models_en"]), set(m["models"]))


class SharedScripts(unittest.TestCase):
    """The page loads the shared SDK scripts; the module server must serve every one of them."""

    @classmethod
    def setUpClass(cls):
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from tga import server as S
        cls.tmp = TemporaryDirectory()
        S.STATE = S.State(Path(cls.tmp.name))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.get = staticmethod(lambda p: urllib.request.urlopen(cls.base + p, timeout=20).read().decode("utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def test_scripts_in_the_page_are_served_in_order(self):
        import re
        page = self.get("/")
        srcs = re.findall(r'<script src="([^"]+)"', page)
        order = [x for x in srcs if x.startswith("lab")]
        self.assertEqual(order[:7], ["labref.js", "labcore.js", "labui.js", "labdialog.js", "labtabs.js", "labtable.js", "labfile.js"])
        for name in order:
            self.assertIn("function", self.get("/" + name), name)
        for gone in ("local copy of $", 'id="dlg"', 'id="jsonFile"', "navigator.clipboard", "confirm(`", 'confirm("'):
            self.assertNotIn(gone, page)


if __name__ == "__main__":
    unittest.main()
