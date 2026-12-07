"""Synthetic electrochemistry files for tests and demonstrations (no measurement data). Moved from the Werkstoffe tests
in 0.9.15 so that Werkstoffe and Elektrochemie test the same files.

``items()``: {iid: {"kind": "table", "name", "obj": text}} with
- ``e1`` CV in EC-Lab layout (two cycles, peaks at 0.20 / 0.14 V),
- ``e2`` impedance in Gamry layout (R0-p(R1,Q1): 12 Ω, 300 Ω, 3e-5, 0.88),
- ``e3`` cycler in Arbin layout (three cycles, 1 % fade per cycle),
- ``e4`` chronoamperogram in CHI layout (Cottrell, D = 1e-5 cm²/s),
- ``e5`` fuel-cell polarisation curve after Kim et al. (1995), 5 cm².
``CASES``: report sections for e1 … e4 as (tool, req).
"""
from __future__ import annotations

import numpy as np


def items() -> dict:
    from labcalc import eis as EI
    from labcalc import voltammetry as VO
    Ef = np.round(np.arange(-0.2, 0.5 + 1e-9, 0.002), 4)
    E1 = np.concatenate([Ef, Ef[::-1][1:]])
    up = np.r_[np.ones(len(Ef)), -np.ones(len(Ef) - 1)]
    g = lambda x, c: np.exp(-((x - c) / 0.03) ** 2)                      # noqa: E731
    lines = ["EC-Lab ASCII FILE", "Nb header lines : 5", "", "Cyclic Voltammetry", "time/s\tEwe/V\t<I>/mA\tcycle number"]
    t0 = 0.0
    for c, s in ((1, 1.0), (2, 0.95)):
        I1 = 2e-6 * up + 1e-6 * E1 + s * np.where(up > 0, 10e-6 * g(E1, 0.2), -9e-6 * g(E1, 0.14))
        for k, (e, i) in enumerate(zip(E1, I1)):
            lines.append(f"{t0 + 0.02 * k:.3f}\t{e:.4f}\t{i * 1e3:.6e}\t{c}")
        t0 += 0.02 * len(E1)
    cv = "\n".join(lines) + "\n"
    f = np.logspace(5, -1, 43)
    z = EI.impedance("R0-p(R1,Q1)", f, [12.0, 300.0, 3e-5, 0.88])
    eis = ["EXPLAIN", "TAG\tEISPOT", f"ZCURVE\tTABLE\t{len(f)}", "\tPt\tTime\tFreq\tZreal\tZimag\tZsig\tZmod\tZphz",
           "\t#\ts\tHz\tohm\tohm\tV\tohm\t°"]
    eis += [f"\t{k}\t{k}\t{ff:.6e}\t{zz.real:.6e}\t{zz.imag:.6e}\t1\t{abs(zz):.6e}\t0" for k, (ff, zz) in enumerate(zip(f, z))]
    cyc = ["Data_Point,Test_Time(s),Cycle_Index,Current(A),Voltage(V)"]
    t, k = 0.0, 0
    for c in (1, 2, 3):
        for cur, dur, u0, u1 in ((0.1, 36000, 3.0, 4.1), (0.0, 600, 4.1, 4.1), (-0.1, 36000 * (1 - 0.01 * (c - 1)), 4.0, 3.0), (0.0, 600, 3.0, 3.0)):
            for s in np.arange(0, dur, 60.0):
                x = (s / dur)
                u = u0 + (u1 - u0) * x - (np.sign(u1 - u0) * 0.04 * np.tanh((x - 0.5) / 0.05) if cur else 0)   # plateau → dQ/dV peak
                k += 1
                cyc.append(f"{k},{t + s:.1f},{c},{cur:.4f},{u:.5f}")
            t += dur
    tt = np.arange(0.01, 10.0, 0.01)
    ca = ["Nov. 5, 2026", "Chronoamperometry", "", "Time/sec, Current/A", ""] + [f"{a:.3f}, {b:.6e}" for a, b in zip(tt, VO.cottrell(1, 0.0707, 1e-5, 1e-3, tt))]
    jf = np.linspace(0.0, 1.4, 57)                                      # fuel cell after Kim et al. (1995), 5 cm²
    Uf = np.where(jf > 0, 0.98 - 0.06 * np.log10(np.maximum(jf, 1e-9)) - 0.18 * jf - 2e-4 * np.exp(5.5 * jf), 1.0)
    fc = "E (V);I (A)\n" + "\n".join(f"{u:.7f};{x * 5:.7f}" for u, x in zip(Uf, jf)) + "\n"
    return {"e1": {"kind": "table", "name": "cv.mpt", "obj": cv}, "e2": {"kind": "table", "name": "eis.DTA", "obj": "\n".join(eis) + "\n"},
            "e3": {"kind": "table", "name": "zyklen.csv", "obj": "\n".join(cyc) + "\n"},
            "e4": {"kind": "table", "name": "ca.txt", "obj": "\n".join(ca) + "\n"}, "e5": {"kind": "table", "name": "fc.csv", "obj": fc}}


CASES = [
    ("elektrochemie", {"item": "e1", "cycle": 1, "area": 0.0707, "n": 1, "T": 25, "C": 0.001,
                       "rs_rows": [{"v": 0.025, "ip": 5.0}, {"v": 0.05, "ip": 7.1}, {"v": 0.1, "ip": 10.0}, {"v": 0.2, "ip": 14.1}]}),
    ("elektrochemie", {"item": "e2", "circuit": "R0-p(R1,Q1)", "area": 0.5, "n": 1, "T": 25}),
    ("elektrochemie", {"item": "e3", "mass": 6000, "limit": 80, "dq_cycle": 1, "dU": 5, "smooth": 5}),
    ("elektrochemie", {"item": "e4", "n": 1, "area": 0.0707, "C": 0.001, "t_min": 0.1, "t_max": 8}),
]
POLAR = ("elektrochemie", {"item": "e5", "mode": "polar", "device": "fuelcell", "area": 5, "T": 80})


def ocp_item() -> dict:
    """``e6``: open-circuit potential over 15 min, as an Autolab NOVA export (time, WE potential; 0.9.24). The potential
    rises towards −0.250 V with a time constant of 120 s: drift in the last 60 s about 0.06 mV/min, stable."""
    t = np.arange(0.0, 900.0 + 1e-9, 1.0)
    E = -0.25 - 0.08 * np.exp(-t / 120.0)
    txt = "Time (s);WE(1).Potential (V)\n" + "\n".join(f"{a:.1f};{b:.6f}" for a, b in zip(t, E)) + "\n"
    return {"e6": {"kind": "table", "name": "M1 OCP.txt", "obj": txt}}


OCP = ("elektrochemie", {"item": "e6", "ocp_window": 60, "drift_limit": 1})


def rde_rows(D=1e-5, C=1e-3, n=1, A=0.196, nu=0.01, i_k=50e-6, rpm=(400, 900, 1600, 2500)) -> list[dict]:
    """Rotating-disk rows (0.9.16) from the Levich equation (i_L) and Koutecký–Levich with a kinetic current i_k (i),
    currents in µA as the page takes them."""
    from labcalc import voltammetry as VO
    out = []
    for r in rpm:
        w = VO.rpm_to_omega(r)
        iL = VO.levich(n, A, D, C, w, nu)
        out.append({"rpm": r, "iL": round(iL * 1e6, 6), "i": round(1e6 / (1 / i_k + 1 / iL), 6)})
    return out


RDE = ("elektrochemie", {"item": "e1", "cycle": 1, "area": 0.196, "n": 1, "T": 25, "C": 0.001, "nu": 0.01, "E_kl": 0.1,
                         "rde_rows": rde_rows()})
