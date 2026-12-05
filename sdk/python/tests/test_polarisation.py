"""labcalc.polarisation: synthetic OCP and polarisation curves (no measurement files)."""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from labcalc import polarisation as PZ  # noqa: E402


def synthetic_pdp(Ecorr=-0.25, icorr=0.5, ba=80.0, bc=120.0, E_pass=0.0, j_pass=2.0, E_b=0.35, E_end=1.0, step=0.01):
    """Butler-Volmer around E_corr, a passive plateau from E_pass, breakdown at E_b (current climbs 1 decade per 50 mV)."""
    E = np.arange(Ecorr - 0.3, E_end + 1e-9, step)
    eta = E - Ecorr
    j = icorr * (10 ** (eta / (ba / 1e3)) - 10 ** (-eta / (bc / 1e3)))
    j = np.where((E >= E_pass) & (E < E_b), j_pass, j)
    j = np.where(E >= E_b, j_pass * 10 ** ((E - E_b) / 0.05), j)
    return E, j


class OcpTest(unittest.TestCase):
    def test_final_value_and_drift(self):
        t = np.arange(0, 180.1, 0.1)
        E = -0.45 + 1e-5 * t                                   # 0.6 mV/min
        r = PZ.ocp_summary(t, E, 60, 1.0)
        self.assertAlmostEqual(r["drift"], 0.6, places=6)
        self.assertAlmostEqual(r["E_end"], float(E[t >= 120].mean()), places=9)
        self.assertEqual(r["n"], int((t >= 120).sum()))
        self.assertTrue(r["stable"])
        self.assertEqual(r["shape"], "ennobling")
        self.assertFalse(PZ.ocp_summary(t, -0.45 + 5e-5 * t, 60, 1.0)["stable"])     # 3 mV/min

    def test_short_record_uses_last_third_and_peak_shape(self):
        t = np.arange(0, 30.1, 0.1)
        E = -0.6 + 0.02 * np.exp(-((t - 10) / 4) ** 2)
        r = PZ.ocp_summary(t, E, 60, 1.0)
        self.assertAlmostEqual(r["window_s"], 10.0, places=6)
        self.assertEqual(r["shape"], "peak")


class PdpTest(unittest.TestCase):
    def test_passive_region_and_breakdown(self):
        E, j = synthetic_pdp()
        pas = PZ.passive_region(E, j, -0.25)
        self.assertIsNotNone(pas)
        self.assertAlmostEqual(pas["j_pass"], 2.0, places=9)
        self.assertLess(abs(pas["E0"] - 0.0), 0.02)
        self.assertLess(abs(pas["E1"] - 0.34), 0.02)
        self.assertLess(PZ.breakdown(E, j, -0.25, 100.0)["E_b"], 0.0)      # the active peak before passivation
        b = PZ.breakdown(E, j, -0.25, 100.0, E_from=pas["E0"])
        # j = 2·10^((E − 0.35)/0.05) = 100 → E = 0.35 + 0.05·lg 50 = 0.4349
        self.assertAlmostEqual(b["E_b"], 0.35 + 0.05 * np.log10(50), delta=0.003)

    def test_active_metal_has_no_passive_region(self):
        E, j = synthetic_pdp(E_pass=10, E_b=10, E_end=0.5)       # Butler-Volmer only
        self.assertIsNone(PZ.passive_region(E, j, -0.25))
        self.assertIsNotNone(PZ.breakdown(E, j, -0.25, 100.0))  # the anodic branch crosses 100 µA/cm²

    def test_current_limit_is_not_passivity(self):
        E = np.arange(-0.2, 1.0, 0.01)
        j = np.full(len(E), 3e5)                                 # 0.3 A/cm² flat: compliance, not a passive film
        self.assertIsNone(PZ.passive_region(E, j, -0.3))

    def test_control_check_and_transients(self):
        Ea = np.arange(0, 1.0, 0.1)
        Ew = Ea.copy()
        Ew[7:] -= 0.2
        self.assertEqual(PZ.control_check(Ea, Ew).sum(), 3)
        E = np.arange(0, 0.5, 0.01)
        j = np.ones(len(E))
        j[10] = 5; j[11] = 1                                     # one burst, drops by ×5
        j[30] = 3; j[31] = 1.2                                   # ×2.5
        self.assertEqual(PZ.transients(E, j, -0.1, 0.6), 2)
        self.assertEqual(PZ.transients(E, j, 0.2, 0.6), 1)
        m = PZ.transient_points(E, j, -0.1, 0.6)                # the mask marks the peak before each drop
        self.assertEqual(list(np.flatnonzero(m)), [10, 30])
        self.assertEqual(int(m.sum()), PZ.transients(E, j, -0.1, 0.6))


def synthetic_cyclic(E_prot=0.05, positive=True, vertex=0.6):
    """Forward scan of ``synthetic_pdp`` up to ``vertex``, then back down to −0.4 V. Positive loop: the reverse current
    is j_pass + j_pass·(10^((E − E_prot)/0.1) − 1) above E_prot (equal to the forward current at E_prot exactly) and
    drops below it underneath; negative loop: half the forward current all the way down."""
    Ef, jf = synthetic_pdp(E_end=vertex)
    Er = np.arange(vertex - 0.01, -0.4 - 1e-9, -0.01)
    jf_at = np.interp(Er, Ef, jf)
    if positive:
        jr = np.where(Er > E_prot, 2.0 * 10 ** ((Er - E_prot) / 0.1), 0.5 * jf_at)
        jr = np.where((Er <= E_prot) & (Er > -0.2), 1.0, jr)
    else:
        jr = 0.5 * jf_at
    return np.concatenate([Ef, Er]), np.concatenate([jf, jr])


class CyclicTest(unittest.TestCase):
    def test_split_scan(self):
        E, _ = synthetic_cyclic()
        s = PZ.split_scan(E)
        self.assertAlmostEqual(s["E_vertex"], 0.6, places=9)
        self.assertEqual(len(s["fwd"]) + len(s["rev"]) - 1, len(E))
        Ef, _ = synthetic_pdp()
        self.assertEqual(len(PZ.split_scan(Ef)["rev"]), 0)                # forward only: no reverse branch
        self.assertEqual(len(PZ.split_scan(Ef)["fwd"]), len(Ef))
        down = PZ.split_scan(Ef[::-1])                                     # a scan that only runs downwards
        self.assertEqual(len(down["rev"]), 0)
        self.assertEqual(len(down["fwd"]), len(Ef))
        self.assertIsNone(PZ.cyclic(*synthetic_pdp()))

    def test_positive_hysteresis_and_protection_potential(self):
        E, j = synthetic_cyclic(E_prot=0.05)
        r = PZ.cyclic(E, j, Ecorr=-0.25, Eb=0.43)
        self.assertEqual(r["hysteresis"], "positive")
        self.assertAlmostEqual(r["E_prot"], 0.05, delta=0.011)            # forward plateau 2.0 = reverse at E_prot
        self.assertGreater(r["area_decV"], 0)
        self.assertGreater(r["area_uAV"], 0)
        self.assertTrue(r["repassivates"])                                 # E_prot above E_corr
        self.assertAlmostEqual(r["Eb_minus_E_prot"], 0.43 - r["E_prot"], places=9)
        self.assertFalse(PZ.cyclic(E, j, Ecorr=0.2)["repassivates"])      # pits keep growing at open circuit

    def test_negative_hysteresis_has_no_protection_potential(self):
        E, j = synthetic_cyclic(positive=False)
        r = PZ.cyclic(E, j, Ecorr=-0.25)
        self.assertEqual(r["hysteresis"], "negative")
        self.assertIsNone(r["E_prot"])
        self.assertLess(r["area_decV"], 0)
        self.assertAlmostEqual(r["area_decV"], np.log10(0.5) * (0.59 - (-0.4)), delta=0.02)

    def test_second_corrosion_potential(self):
        E, j = synthetic_cyclic(positive=False)
        E = E.copy()
        j = j.copy()
        k = PZ.split_scan(E)["vertex"]
        j[k + 1:] = np.where(E[k + 1:] < -0.1, -1.0, j[k + 1:])             # cathodic below −0.1 V on the way down
        r = PZ.cyclic(E, j, Ecorr=-0.25)
        self.assertLess(abs(r["E_rcorr"] + 0.1), 0.011)

    def test_pren(self):
        self.assertAlmostEqual(PZ.pren(17, 2.1, 0.05)["PREN"], 17 + 3.3 * 2.1 + 16 * 0.05, places=9)   # 316: 24.73
        self.assertAlmostEqual(PZ.pren(22, 3.1, 0.17)["PREN"], 22 + 3.3 * 3.1 + 16 * 0.17, places=9)  # 2205: 34.95
        self.assertAlmostEqual(PZ.pren(25, 3.5, 0.25, form="N30")["PREN"], 25 + 3.3 * 3.5 + 30 * 0.25, places=9)
        self.assertAlmostEqual(PZ.pren(25, 3.5, 0.25, W=2.0, form="W")["PREN"], 25 + 3.3 * (3.5 + 0.5 * 2.0) + 16 * 0.25, places=9)
        with self.assertRaises(PZ.PolarisationError):
            PZ.pren(120)

    def test_cpt_from_ramp(self):
        t = np.arange(0, 3600, 5.0)
        T = 10 + t / 60                                                     # 1 °C/min from 10 °C
        j = np.where(T < 42, 1.0, 1.0 * 10 ** ((T - 42) / 1.0))             # sharp rise from 42 °C
        r = PZ.cpt_ramp(t, T, j, 100.0, 60.0)
        self.assertAlmostEqual(r["CPT"], 44.0, delta=0.1)                   # 10^((T−42)) = 100 at 44 °C
        j2 = j.copy()
        j2[(T > 20) & (T < 20.5)] = 500                                     # a 30-s spike is not the CPT
        self.assertAlmostEqual(PZ.cpt_ramp(t, T, j2, 100.0, 60.0)["CPT"], 44.0, delta=0.1)
        self.assertIsNone(PZ.cpt_ramp(t, T, np.ones(len(t))))


class IdentifyTest(unittest.TestCase):
    def test_stainless_signature_ranks_304_first(self):
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8},
                        "chloride", "sce", E_max=1.6)
        self.assertTrue(r["scale_known"])
        top = [c["id"] for c in r["candidates"][:2]]
        self.assertIn("ss_304", top)                             # nickel shares the window: the list says so
        self.assertEqual(r["note"], "ambiguous")
        c304 = next(c for c in r["candidates"] if c["id"] == "ss_304")
        self.assertEqual(c304["verdicts"]["Eb"], "ok")
        self.assertEqual(next(c for c in r["candidates"] if c["id"] == "titanium")["verdicts"]["Eb"], "no")
        self.assertIn(r["candidates"][-1]["id"], ("magnesium", "zinc", "steel_c"))    # an active metal comes last
        # each candidate carries a short bilingual name and the windows it was scored against (for the signature figure)
        self.assertEqual(c304["short"][1], "304/321")                  # EC-11: 304, 304L and 321 are one class
        self.assertEqual(len(c304["short"]), 2)
        w = c304["windows"]
        self.assertTrue({"Ecorr", "passive", "ipass", "Eb", "transients", "icorr"} <= set(w), w)
        self.assertLessEqual(w["Eb"][0], 0.20)
        self.assertGreaterEqual(w["Eb"][1], 0.20)                # the verdict "ok" means the observation lies inside
        self.assertEqual(next(c for c in r["candidates"] if c["id"] == "titanium")["windows"]["Eb"], "none")   # no breakdown expected: "no"

    def test_titanium_signature(self):
        r = PZ.identify({"Ecorr": -0.50, "passive": True, "ipass": 40.0, "Eb": 1.59, "transients": 0, "icorr": 0.5},
                        "chloride", "sce", E_max=2.0)
        self.assertTrue(r["transpassive"])                       # 1.59 V vs SCE is oxygen evolution, not breakdown
        self.assertEqual(r["candidates"][0]["id"], "titanium")

    def test_carbon_steel_signature(self):
        r = PZ.identify({"Ecorr": -0.70, "passive": False, "ipass": None, "Eb": -0.63, "transients": 0, "icorr": 23.0},
                        "chloride", "sce", E_max=2.0)
        self.assertEqual(r["candidates"][0]["id"], "steel_c")

    def test_reference_conversion_moves_the_windows(self):
        """−0.45 V vs Ag|AgCl(sat.) is −0.494 V vs SCE."""
        a = PZ.identify({"Ecorr": -0.45, "passive": True, "ipass": 40.0, "Eb": None, "transients": 0, "icorr": 0.5}, "chloride", "agcl_sat", 2.0)
        self.assertAlmostEqual(a["observed"]["Ecorr_sce"], -0.45 + 0.197 - 0.2412, places=6)

    def test_unknown_reference_scores_shape_only(self):
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.2, "transients": 4, "icorr": 0.8}, "chloride", None, 1.6)
        self.assertFalse(r["scale_known"])
        for c in r["candidates"]:
            self.assertEqual(c["verdicts"]["Ecorr"], "na")

    def test_every_source_key_is_listed(self):
        sig = PZ.signatures()
        keys = {k for c in sig["classes"] for k in c["src"]} | {k for r in sig["references"].values() for k in r["src"]}
        self.assertTrue(keys)
        for k in keys:
            self.assertRegex(k, r"^[a-z0-9_]+$")

    def test_chromium_steel_signature(self):
        """A ferritic/martensitic chromium steel: passive, breakdown below 0 V vs SCE (too early for 304)."""
        r = PZ.identify({"Ecorr": -0.30, "passive": True, "ipass": 5.0, "Eb": -0.08, "transients": 3, "icorr": 0.5},
                        "chloride", "sce", E_max=1.0)
        self.assertEqual(r["candidates"][0]["id"], "ss_cr")
        self.assertEqual(r["candidates"][0]["short"][1], "Cr steel")
        c304 = next(c for c in r["candidates"] if c["id"] == "ss_304")
        self.assertEqual(c304["verdicts"]["Eb"], "weak")                   # 0.08 V below the 304 window: at the edge

    def test_410_is_a_class_of_its_own(self):
        """EC-11: 410 breaks down below −0.1 V vs SCE, under the other chromium steels (Materials 17 (2024) 4060)."""
        r = PZ.identify({"Ecorr": -0.38, "passive": True, "ipass": 2.2, "Eb": -0.17, "transients": 3, "icorr": 1.1},
                        "chloride", "sce", E_max=1.0)
        self.assertEqual(r["candidates"][0]["id"], "ss_410")
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(by["ss_cr"]["verdicts"]["Eb"], "weak")             # 0.07 V below the 430/420/17-4PH window
        self.assertEqual(by["ss_304"]["verdicts"]["Eb"], "no")

    def test_high_alloy_class_without_breakdown(self):
        """EC-11: duplex, super-duplex, 254 SMO, 904L and 317L show no pitting below the transpassive range; titanium
        does the same, a typed composition (PREN 35) separates them."""
        obs = {"Ecorr": -0.10, "passive": True, "ipass": 2.0, "Eb": None, "transients": 0, "icorr": 0.2}
        r = PZ.identify({**obs, "pren": 35.0}, "chloride", "sce", E_max=1.2)
        self.assertEqual(r["candidates"][0]["id"], "duplex")
        self.assertEqual(r["candidates"][0]["short"][1], "High-alloy")
        self.assertEqual(r["candidates"][0]["verdicts"]["Eb"], "ok")
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(by["titanium"]["verdicts"]["pren"], "no")
        self.assertEqual(by["ss_316"]["verdicts"]["Eb"], "no")              # 316 would have pitted below +0.6 V

    def test_tafel_slopes_scored_only_where_a_class_has_windows(self):
        """EC-14: β_a/β_c against class windows; only the slopes a class has a window for; factor 1.5 at the edge."""
        own = {"id": "probe", "de": "Probe", "source": "synthetic test",
               "chloride": {"Ecorr": [-0.8, -0.6], "passive": "no", "icorr": [5, 50], "ba": [50, 100], "bc": [150, 300]}}
        self.assertEqual(PZ.validate_class(own)["chloride"]["ba"], [50.0, 100.0])
        obs = {"Ecorr": -0.68, "passive": False, "ipass": None, "Eb": None, "transients": 0, "icorr": 20}
        v = lambda **k: PZ._tafel_verdict(k, own["chloride"], 1.5)                     # noqa: E731
        self.assertEqual(v(ba=70, bc=200), "ok")
        self.assertEqual(v(ba=140, bc=200), "weak")                                    # 1.4 × the upper edge
        self.assertEqual(v(ba=70, bc=500), "no")                                       # beyond 1.5 × 300
        self.assertEqual(v(ba=70), "ok")                                               # only what was measured
        self.assertEqual(v(), "na")
        self.assertEqual(PZ._tafel_verdict({"ba": 70, "bc": 200}, {"bc": [100, 200]}, 1.5), "ok")   # β_a not compared
        r = PZ.identify({**obs, "ba": 70, "bc": 200}, "chloride", "sce", user_classes=[own])
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(by["user_probe"]["verdicts"]["tafel"], "ok")
        self.assertEqual(by["user_probe"]["windows"]["tafel"], {"ba": [50.0, 100.0], "bc": [150.0, 300.0]})
        self.assertIn("tafel", r["features"])
        r0 = PZ.identify({**obs, "ba": 70, "bc": 200}, "chloride", "sce", user_classes=[own], weights={"tafel": 0})
        self.assertEqual({c["id"]: c for c in r0["candidates"]}["user_probe"]["n"], by["user_probe"]["n"] - 1)
        with self.assertRaises(PZ.PolarisationError):
            PZ.validate_class({**own, "chloride": {**own["chloride"], "ba": [100, 50]}})

    def test_passive_width_only_without_reference(self):
        """EC-14: E_b − E_corr is scored against the window that follows from the class's E_corr and E_b windows, but
        only when the reference electrode is unknown (otherwise E_corr and E_b count themselves)."""
        sig = {c["id"]: c["chloride"] for c in PZ.signatures()["classes"]}
        s = sig["ss_304"]
        self.assertEqual(PZ._width_window(s), [max(0.0, s["Eb"][0] - s["Ecorr"][1]), s["Eb"][1] - s["Ecorr"][0]])
        self.assertIsNone(PZ._width_window(sig["steel_c"]))                # active metal: no E_b
        mid = (PZ._width_window(s)[0] + PZ._width_window(s)[1]) / 2
        obs = {"Ecorr": 0.0, "passive": True, "ipass": 1.0, "Eb": mid, "transients": 3, "icorr": 0.5}
        r = PZ.identify(obs, "chloride", None, E_max=1.2)                   # scale unknown
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(by["ss_304"]["verdicts"]["width"], "ok")
        self.assertEqual(by["ss_304"]["verdicts"]["Ecorr"], "na")
        self.assertEqual(by["steel_c"]["verdicts"]["width"], "na")
        self.assertIn("width", r["features"])
        rk = PZ.identify(obs, "chloride", "sce", E_max=1.2)                 # scale known: not scored
        self.assertTrue(all(c["verdicts"]["width"] == "na" for c in rk["candidates"]))
        self.assertNotIn("width", rk["features"])

    def test_pren_and_hysteresis_separate_304_from_nickel(self):
        """EC-14: the 304 observation of the first test is level with nickel; a typed composition and a positive loop
        put 304 first, the chromium steel stays close (verdict unsure) until PREN gets more weight."""
        obs = {"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8}
        base = PZ.identify(obs, "chloride", "sce", E_max=1.6)
        self.assertEqual(base["verdict"], "unsure")
        self.assertEqual(base["features"], list(PZ.FEATURES))              # no new column without new data
        pren = PZ.pren(19.7, 0, 0.05)["PREN"]                              # 20.5: inside 304, 1 above the Cr-steel window
        r = PZ.identify({**obs, "pren": pren, "hysteresis": "positive"}, "chloride", "sce", E_max=1.6)
        self.assertEqual(r["candidates"][0]["id"], "ss_304")
        self.assertEqual(r["candidates"][1]["id"], "ss_cr")
        self.assertEqual(r["verdict"], "unsure")
        self.assertEqual(r["features"], list(PZ.FEATURES) + ["hysteresis", "pren"])     # no slopes given: no "tafel"
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(by["ss_304"]["verdicts"]["pren"], "ok")
        self.assertEqual(by["ss_cr"]["verdicts"]["pren"], "weak")
        self.assertEqual(by["ss_316"]["verdicts"]["pren"], "weak")          # 2.5 below 23: inside the ±3 edge
        self.assertEqual(by["nickel"]["verdicts"]["pren"], "no")            # pure nickel: no Cr
        self.assertLess(by["nickel"]["score"], 1.0)
        rw = PZ.identify({**obs, "pren": pren, "hysteresis": "positive"}, "chloride", "sce", E_max=1.6, weights={"pren": 3})
        self.assertEqual(rw["verdict"], "clear")
        self.assertEqual(by["duplex"]["verdicts"]["hysteresis"], "no")      # no breakdown expected: negative loop
        self.assertEqual(by["steel_c"]["verdicts"]["hysteresis"], "na")     # active metal: no loop to compare
        self.assertIn("en10088_1", by["ss_304"]["src"])
        self.assertNotIn("en10088_1", by["nickel"]["src"])

    def test_weights(self):
        obs = {"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8}
        r0 = PZ.identify(obs, "chloride", "sce", E_max=1.6)
        r = PZ.identify(obs, "chloride", "sce", E_max=1.6, weights={"Ecorr": 0, "Eb": 3})
        c = next(x for x in r["candidates"] if x["id"] == "ss_cr")
        v = c["verdicts"]
        num = sum({"ok": 1, "weak": 0.5, "no": 0}[v[k]] * wt for k, wt in
                  (("passive", 1), ("ipass", 1), ("Eb", 3), ("transients", 1), ("icorr", 1)) if v[k] != "na")
        den = sum(wt for k, wt in (("passive", 1), ("ipass", 1), ("Eb", 3), ("transients", 1), ("icorr", 1)) if v[k] != "na")
        self.assertAlmostEqual(c["score"], round(num / den, 3), places=9)
        self.assertEqual(c["n"], next(x for x in r0["candidates"] if x["id"] == "ss_cr")["n"] - 1)   # E_corr left out
        for bad in ({"colour": 1}, {"Eb": -1}):
            with self.assertRaises(PZ.PolarisationError):
                PZ.identify(obs, "chloride", "sce", 1.6, bad)

    def test_every_window_has_a_source_with_a_check_entry(self):
        """EC-15: a class or electrode without a source, or a source without an entry in source_checks.json, fails."""
        import json
        from pathlib import Path
        checks = json.loads((Path(PZ.__file__).with_name("data") / "source_checks.json").read_text("utf-8"))["checks"]
        sig = PZ.signatures()
        rows = [(c["id"], c.get("src")) for c in sig["classes"]] + [(k, r.get("src")) for k, r in sig["references"].items()]
        rows += [(c["id"] + ".pren", c["pren"].get("src")) for c in sig["classes"] if c.get("pren")]
        for rid, src in rows:
            self.assertTrue(src, f"{rid}: no source")
            for k in src:
                self.assertIn(k, checks, f"{rid}: source {k} has no entry in source_checks.json")
        if sig["checked"] is True:                                           # 'true' only after a check against the printed source
            self.assertTrue(all(checks[k]["level"] == "values" for _, s in rows for k in s if k in checks))

    def test_every_window_carries_a_check_record(self):
        """Every class and reference electrode says when and against what it was compared (ticket EC-15)."""
        sig = PZ.signatures()
        self.assertEqual(sig["checked"], "accessible")                      # accessible sources; printed books not reached
        self.assertEqual(sig["check"]["date"], "2026-12-05")
        self.assertEqual(len(sig["classes"]), 13)                           # EC-11: 410 split off, zirconium added
        for c in sig["classes"]:                                            # EC-12: every further electrolyte block is checked too
            for el in sig["electrolytes"]:
                if el not in ("chloride", "other") and c.get(el):
                    chk = c[el]["check"]
                    self.assertEqual(chk["result"], "new", (c["id"], el))
                    self.assertTrue(chk["against"] and chk["date"], (c["id"], el))
        for c in sig["classes"]:
            chk = c["check"]
            self.assertIn(chk["result"], ("kept", "adjusted", "new"), c["id"])
            self.assertTrue(chk["against"] and chk["date"], c["id"])
            if chk["result"] == "adjusted":
                self.assertTrue(chk["was"], c["id"])
        for k, ref in sig["references"].items():
            if k != "she":
                self.assertTrue(ref["check"]["against"], k)
        r = PZ.identify({"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8}, "chloride", "sce", E_max=1.6)
        self.assertEqual(r["checked"], "accessible")
        self.assertEqual(r["check"]["date"], "2026-12-05")

    def test_zirconium_breaks_down_where_titanium_does_not(self):
        """EC-11: a passive metal near −0.6 V vs SCE that breaks down at +0.7 V is zirconium, not titanium (which shows
        no breakdown below 1 V). Numbers of the Zr reference foil of Jaworska et al. (2021), Table 7, on the SCE scale."""
        obs = {"Ecorr": -0.603, "passive": True, "ipass": 4.6, "Eb": 0.714, "transients": 0, "icorr": 0.061}
        r = PZ.identify(obs, "chloride", "sce", E_max=1.0)
        by = {c["id"]: c for c in r["candidates"]}
        self.assertEqual(r["candidates"][0]["id"], "zirconium")
        self.assertEqual(by["zirconium"]["verdicts"]["transients"], "na")   # no source reports them
        self.assertEqual(by["titanium"]["verdicts"]["Eb"], "no")
        self.assertEqual(r["verdict"], "clear")

    def test_other_electrolytes_score_only_their_classes(self):
        """EC-12: in 0.5 M H2SO4 and in physiological solution only the classes with a block of that set are ranked;
        empty features are not scored."""
        acid = PZ.identify({"Ecorr": -0.49, "passive": False, "ipass": None, "Eb": None, "transients": 0, "icorr": 250},
                           "sulfuric", "sce", E_max=-0.25)
        ids = [c["id"] for c in acid["candidates"]]
        self.assertEqual(set(ids), {"steel_c", "ss_304", "ss_316", "copper"})
        self.assertEqual(ids[0], "steel_c")
        s316 = {c["id"]: c for c in acid["candidates"]}["ss_316"]
        self.assertEqual([k for k in PZ.FEATURES if s316["verdicts"][k] != "na"], ["Ecorr", "icorr"])
        body = PZ.identify({"Ecorr": -0.40, "passive": True, "ipass": 3.0, "Eb": None, "transients": 0, "icorr": 0.2},
                           "physiological", "sce", E_max=1.5)
        self.assertEqual([c["id"] for c in body["candidates"]][0], "titanium")
        self.assertEqual({c["id"] for c in body["candidates"]}, {"titanium", "ss_316"})
        self.assertEqual(PZ.identify({"Ecorr": -0.5, "passive": False, "transients": 0, "icorr": 10}, "other", "sce")["candidates"], [])

    def test_concrete_pore_solution_with_chloride(self):
        """EC-12: corroding carbon steel in chloride-contaminated pore solution (the HR rebar of Materials 15 (2022) 7644,
        Table 3, pH 12.5, 0.6 M Cl-) fits the carbon-steel block; only E_corr and i_corr are scored there."""
        r = PZ.identify({"Ecorr": -0.506, "passive": True, "ipass": 4.6, "Eb": 0.178, "transients": 0, "icorr": 1.23},
                        "concrete_cl", "sce", E_max=0.4)
        self.assertEqual([c["id"] for c in r["candidates"]], ["steel_c"])
        c = r["candidates"][0]
        self.assertEqual(c["score"], 1.0)
        self.assertEqual([k for k in PZ.FEATURES if c["verdicts"][k] != "na"], ["Ecorr", "icorr"])
        self.assertIn("concrete_cl", PZ.electrolytes())

    def test_hg_hgo_reference_is_the_1m_value(self):
        """Hg|HgO in 1 M NaOH: 0.108 V vs SHE (Kawashima et al. 2023), not the 0.140 V of 0.1 M NaOH."""
        self.assertAlmostEqual(float(PZ.to_sce(0.0, "hgo_1m")), 0.108 - 0.2412, places=6)


MY_CLASS = {"id": "Probe A", "de": "Hausstahl A", "en": "House steel A", "metal": "Fe", "source": "eigene Messreihe 2026, 12 Proben",
            "chloride": {"Ecorr": [-0.20, -0.12], "passive": "yes", "ipass": [0.5, 2.0], "Eb": [0.15, 0.25],
                         "transients": "typical", "icorr": [0.3, 1.5]}}


class OwnClassTest(unittest.TestCase):
    """EC-13: own classes join the ranking, export/import, reference curves."""

    def test_own_class_ranks_and_is_flagged(self):
        obs = {"Ecorr": -0.16, "passive": True, "ipass": 1.0, "Eb": 0.20, "transients": 4, "icorr": 0.8}
        r = PZ.identify(obs, "chloride", "sce", E_max=1.6, user_classes=[MY_CLASS])
        top = next(c for c in r["candidates"] if c["id"] == "user_probe_a")
        self.assertEqual(top["score"], r["candidates"][0]["score"])          # tied with nickel; ties sort by id
        self.assertTrue(top["user"])
        self.assertEqual(top["source"], MY_CLASS["source"])
        self.assertEqual(top["src"], [])
        self.assertEqual(top["score"], 1.0)
        self.assertEqual(len(r["candidates"]), len(PZ.identify(obs, "chloride", "sce", E_max=1.6)["candidates"]) + 1)

    def test_validation(self):
        for bad in ({**MY_CLASS, "source": ""}, {**MY_CLASS, "de": ""},
                    {**MY_CLASS, "chloride": {**MY_CLASS["chloride"], "Ecorr": [0.1, -0.1]}},
                    {**MY_CLASS, "chloride": {**MY_CLASS["chloride"], "passive": "maybe"}},
                    {**MY_CLASS, "chloride": {**MY_CLASS["chloride"], "icorr": [0, 1]}},
                    {k: v for k, v in MY_CLASS.items() if k != "chloride"}):
            with self.assertRaises(PZ.PolarisationError):
                PZ.validate_class(bad)
        self.assertEqual(PZ.validate_class({**MY_CLASS, "chloride": {**MY_CLASS["chloride"], "Eb": "none"}})["chloride"]["Eb"], "none")

    def test_export_import_round_trip(self):
        txt = PZ.export_classes([MY_CLASS])
        back = PZ.import_classes(txt)
        self.assertEqual(back, [PZ.validate_class(MY_CLASS)])
        with self.assertRaises(PZ.PolarisationError):
            PZ.import_classes(PZ.export_classes([MY_CLASS, MY_CLASS]))       # duplicate id
        with self.assertRaises(PZ.PolarisationError):
            PZ.import_classes('{"format": "other", "classes": []}')
        with self.assertRaises(PZ.PolarisationError):
            PZ.import_classes("not json")

    def test_compare_reference(self):
        d = PZ.compare_reference({"Ecorr": -0.20, "icorr": 1.0, "Eb": 0.30}, {"Ecorr": -0.23, "icorr": 0.5, "Eb": 0.25})
        self.assertAlmostEqual(d["dEcorr"], 0.03, places=12)
        self.assertAlmostEqual(d["dlg_icorr"], np.log10(2), places=12)
        self.assertAlmostEqual(d["dEb"], 0.05, places=12)
        self.assertTrue(d["similar"])
        self.assertFalse(PZ.compare_reference({"Ecorr": -0.20, "icorr": 1.0, "Eb": 0.30}, {"Ecorr": -0.20, "icorr": 1.0})["similar"])
        self.assertFalse(PZ.compare_reference({"Ecorr": -0.40, "icorr": 1.0}, {"Ecorr": -0.20, "icorr": 1.0})["similar"])


class NovaTest(unittest.TestCase):
    def test_roles(self):
        pdp = ["Potential applied", "Time", "WE(1).Current", "WE(1).Potential", "Index", "Current range", "Overload"]
        r = PZ.nova_roles(pdp)
        self.assertEqual((r["kind"], r["E"], r["I"], r["Eappl"], r["over"]), ("nova_pdp", 3, 2, 0, 6))
        ocp = ["Time", "WE(1).Potential", "Corrected time", "Index", "dWE(1).Potential/dt", "OCP value"]
        r = PZ.nova_roles(ocp)
        self.assertEqual((r["kind"], r["t"], r["E"], r["ocp"]), ("nova_ocp", 0, 1, 5))
        self.assertEqual(PZ.nova_roles(["E", "i"])["kind"], "")


if __name__ == "__main__":
    unittest.main()
