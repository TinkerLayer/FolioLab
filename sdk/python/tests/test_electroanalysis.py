"""EC-10 engines on synthetic data: voltammetry (Randles–Ševčík, Cottrell, Levich, Koutecký–Levich, CV peaks),
impedance (circuits and fit), cycler (capacities, efficiencies, fade, dQ/dV)."""
import math
import unittest

import numpy as np

from labcalc import cycler as CY
from labcalc import eis as EI
from labcalc import sources as S
from labcalc import voltammetry as VO


class VoltammetryTest(unittest.TestCase):
    def test_randles_sevcik_value_and_inverse(self):
        """1 mM ferrocyanide-like couple, D 7·10⁻⁶ cm²/s, 0.0707 cm², 100 mV/s: closed form at 298.15 K."""
        ip = VO.randles_sevcik(1, 0.0707, 7e-6, 1e-3, 0.1)
        ref = 0.4463 * VO.F * 0.0707 * 1e-6 * math.sqrt(VO.F * 0.1 * 7e-6 / (VO.R * 298.15))
        self.assertAlmostEqual(ip / ref, 1.0, places=12)
        self.assertAlmostEqual(ip * 1e6, 2.69e5 * 0.0707 * math.sqrt(7e-6) * 1e-6 * math.sqrt(0.1) * 1e6, delta=0.01 * ip * 1e6)  # 2.69·10⁵ form
        v = np.array([0.01, 0.02, 0.05, 0.1, 0.2, 0.5])
        r = VO.diffusion_from_scan_rates(v, [VO.randles_sevcik(1, 0.0707, 7e-6, 1e-3, x) for x in v], 1, 0.0707, 1e-3)
        self.assertAlmostEqual(r["D"] / 7e-6, 1.0, places=9)
        self.assertAlmostEqual(r["r2"], 1.0, places=12)
        r2 = VO.diffusion_from_scan_rates(v, [VO.randles_sevcik(1, 0.0707, 7e-6, 1e-3, x) + 1e-7 for x in v], 1, 0.0707, 1e-3, origin=False)
        self.assertAlmostEqual(r2["D"] / 7e-6, 1.0, places=6)
        self.assertAlmostEqual(r2["intercept"], 1e-7, delta=1e-12)

    def test_cottrell_levich_kl(self):
        t = np.linspace(0.05, 5, 60)
        i = VO.cottrell(1, 0.2, 1e-5, 2.0, t)
        self.assertAlmostEqual(VO.diffusion_from_cottrell(t, i, 1, 0.2, 2.0)["D"] / 1e-5, 1.0, places=9)
        w = VO.rpm_to_omega([400, 900, 1600, 2500])
        iL = VO.levich(2, 0.196, 2e-5, 1.0, w, nu=0.01)
        self.assertAlmostEqual(VO.diffusion_from_levich(w, iL, 2, 0.196, 1.0, 0.01)["D"] / 2e-5, 1.0, places=9)
        B = float(iL[0] / math.sqrt(w[0]))
        ik = 3e-4
        kl = VO.koutecky_levich(w, 1 / (1 / ik + 1 / (B * np.sqrt(w))))
        self.assertAlmostEqual(kl["i_k"] / ik, 1.0, places=9)
        self.assertAlmostEqual(kl["B"] / B, 1.0, places=9)
        with self.assertRaises(VO.VoltammetryError):
            VO.koutecky_levich(w, B * np.sqrt(w))                 # purely diffusion-limited: intercept 0

    def test_cv_peaks(self):
        """Triangle −0.2 → 0.5 → −0.2 V, sloping capacitive background, peaks at 0.200 V (+10 µA) and 0.140 V (−9 µA)."""
        Ef = np.round(np.arange(-0.2, 0.5 + 1e-9, 0.001), 6)
        E = np.concatenate([Ef, Ef[::-1][1:]])
        up = np.r_[np.ones(len(Ef)), -np.ones(len(Ef) - 1)]
        g = lambda x, c: np.exp(-((x - c) / 0.03) ** 2)              # noqa: E731
        i = 2e-6 * up + 1e-6 * E + np.where(up > 0, 10e-6 * g(E, 0.2), -9e-6 * g(E, 0.14))
        r = VO.cv_peaks(E, i)
        self.assertAlmostEqual(r["Epa"], 0.200, places=6)
        self.assertAlmostEqual(r["Epc"], 0.140, places=6)
        self.assertAlmostEqual(r["dEp"], 0.060, places=6)
        self.assertAlmostEqual(r["E_half"], 0.170, places=6)
        self.assertAlmostEqual(r["ipa"], 10e-6, delta=0.05e-6)
        self.assertAlmostEqual(r["ipc"], -9e-6, delta=0.05e-6)
        self.assertAlmostEqual(r["dEp_rev"], 0.0570, delta=0.0005)
        self.assertTrue(r["reversible"])
        r2 = VO.cv_peaks(-E, -i)                                       # point mirror: cathodic sweep first
        self.assertEqual(r2["direction"], "cathodic first")
        self.assertAlmostEqual(r2["Epc"], -0.200, places=6)
        self.assertAlmostEqual(r2["Epa"], -0.140, places=6)
        with self.assertRaises(VO.VoltammetryError):
            VO.cv_peaks(E[:10], i[:10])


class ImpedanceTest(unittest.TestCase):
    f = np.logspace(5, -1, 61)

    def test_parse_and_limits(self):
        tree = EI.parse("R0-p(R1-W1,Q1)")
        self.assertEqual(EI.param_names(tree), ["R0", "R1", "W1", "Q1", "Q1_alpha"])
        z = EI.impedance("R0-p(R1,C1)", [1e9, 1e-9], [10, 100, 1e-5])
        self.assertAlmostEqual(z[0].real, 10, places=3)
        self.assertAlmostEqual(z[1].real, 110, places=3)
        zq = EI.impedance("Q1", [1.0], [2e-5, 1.0])
        zc = EI.impedance("C1", [1.0], [2e-5])
        self.assertAlmostEqual(abs(zq[0] - zc[0]), 0, places=9)        # α = 1: a capacitor
        zw = EI.impedance("W1", [1 / (2 * math.pi)], [50])
        self.assertAlmostEqual(zw[0], 50 - 50j, places=9)
        for bad in ("", "R0-X1", "p(R1)", "R1-R1", "p(R1,C1"):
            with self.assertRaises(EI.EISError, msg=bad):
                EI.parse(bad)

    def test_fit_randles(self):
        true = [10, 100, 1e-5]
        Z = EI.impedance("R0-p(R1,C1)", self.f, true)
        r = EI.fit("R0-p(R1,C1)", self.f, Z)
        for n, x in zip(r["names"], true):
            self.assertAlmostEqual(r["params"][n] / x, 1.0, places=6, msg=n)
        self.assertLess(r["rel_res_max"], 1e-6)

    def test_fit_cpe_warburg_with_noise(self):
        true = {"R0": 15, "R1": 250, "W1": 40, "Q1": 2e-5, "Q1_alpha": 0.85}
        Z = EI.impedance("R0-p(R1-W1,Q1)", self.f, true)
        rng = np.random.default_rng(3)
        Zn = Z * (1 + 0.002 * (rng.standard_normal(len(Z)) + 1j * rng.standard_normal(len(Z))))
        r = EI.fit("R0-p(R1-W1,Q1)", self.f, np.c_[Zn.real, Zn.imag], p0={k: v * 1.6 for k, v in true.items() if k != "Q1_alpha"} | {"Q1_alpha": 0.7})
        for k, x in true.items():
            self.assertAlmostEqual(r["params"][k] / x, 1.0, delta=0.03, msg=k)
            self.assertLess(r["stderr"][k] / x, 0.05, k)
        fx = EI.fit("R0-p(R1-W1,Q1)", self.f, Z, p0=true, fixed={"R0": 15})
        self.assertEqual(fx["params"]["R0"], 15)
        self.assertEqual(fx["fixed"], ["R0"])

    def test_derived(self):
        self.assertAlmostEqual(EI.cpe_capacitance(2e-5, 1.0, 100), 2e-5, places=15)
        C = EI.cpe_capacitance(2e-5, 0.9, 100)
        self.assertAlmostEqual(C, (2e-5) ** (1 / 0.9) * 100 ** (0.1 / 0.9), places=15)
        i0 = EI.exchange_current(25.0, 0.5)
        self.assertAlmostEqual(i0["i0"] * 25.0, EI.R_GAS * 298.15 / EI.F, places=12)
        self.assertAlmostEqual(i0["j0"], i0["i0"] / 0.5, places=15)

    def test_sources(self):
        for k in EI.REFS + EI.REFS_CPE + EI.REFS_I0 + VO.REFS:
            self.assertIn(k, S.REFS)


class CyclerTest(unittest.TestCase):
    def record(self, ncyc=3, fade=0.01, dt=10.0):
        t, I, U, t0 = [], [], [], 0.0
        for k in range(ncyc):
            tdis = 3600 * (1 - fade * k)
            for ph, dur, cur, u0, u1 in (("c", 3600, 1.0, 3.0, 4.0), ("r", 600, 0.0, 4.0, 4.0), ("d", tdis, -1.0, 3.9, 3.0), ("r", 600, 0.0, 3.0, 3.0)):
                for s in np.arange(0, dur, dt):
                    t.append(t0 + s)
                    I.append(cur)
                    U.append(u0 + (u1 - u0) * s / dur)
                t0 += dur
        return np.array(t), np.array(I), np.array(U)

    def test_capacities_and_efficiency(self):
        t, I, U = self.record()
        r = CY.cycle_stats(t, I, U)
        self.assertEqual(r["n"], 3)
        for k, c in enumerate(r["cycles"]):
            self.assertAlmostEqual(c["Q_ch"], 1000.0, places=6)
            self.assertAlmostEqual(c["Q_dis"], 1000.0 * (1 - 0.01 * k), places=6)
            self.assertAlmostEqual(c["CE"], 1 - 0.01 * k, places=9)
            self.assertAlmostEqual(c["U_dis"], 3.45, delta=0.01)             # mean of 3.9 → 3.0
            self.assertAlmostEqual(c["E_ch"], 3.5, delta=0.01)               # 1 Ah at 3.5 V mean
        neg = CY.cycle_stats(t, -I, U, charge_positive=False)
        self.assertAlmostEqual(neg["cycles"][1]["Q_dis"], 990.0, places=6)
        cyc = CY.cycle_stats(t, I, U, cycle=np.repeat([1, 2, 3], len(t) // 3 + 1)[:len(t)])
        self.assertEqual(cyc["n"], 3)

    def test_fade(self):
        q = 1000 * (1 - 0.01 * np.arange(10))
        f = CY.fade(q)
        self.assertAlmostEqual(f["loss_pct_per_cycle"], 1.0, places=9)
        self.assertAlmostEqual(f["cycle_at_limit"], 21.0, places=9)
        self.assertTrue(f["extrapolated"])
        f2 = CY.fade(np.r_[q, 790.0], limit=0.8)
        self.assertEqual(f2["cycle_at_limit"], 11.0)
        self.assertFalse(f2["extrapolated"])

    def test_dqdv_peak(self):
        Ug = np.linspace(3.0, 4.0, 2001)
        Q = 500 * (Ug - 3.0) + 100 * np.tanh((Ug - 3.4) / 0.01)
        r = CY.dqdv(Ug, Q, dU=0.002, smooth=3)
        top = max(r["peaks"], key=lambda p: p["dQdV"])
        self.assertAlmostEqual(top["U"], 3.4, delta=0.002)
        self.assertAlmostEqual(top["dQdV"], 500 + 100 / 0.01, delta=0.05 * 10500)
        rd = CY.dqdv(Ug[::-1], (Q.max() - Q)[::-1], dU=0.002, smooth=3)     # discharge direction: still positive peak
        self.assertAlmostEqual(max(rd["peaks"], key=lambda p: p["dQdV"])["U"], 3.4, delta=0.002)


if __name__ == "__main__":
    unittest.main()
