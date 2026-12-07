"""Electrochemistry tool (EC-10): cyclic voltammetry, impedance, cycling data, chronoamperometry and polarisation
curves from one data file (BioLogic, Gamry, CHI, PalmSens, Arbin, Neware, NOVA or a table). The computation is in
labcalc (voltammetry, eis, cycler, polcurve, echem_files); here inputs, choices and the shape of the result.

Lifted from Werkstoffe (werk/echem.py) in 0.9.14; used by Werkstoffe (interim tool) and the module Elektrochemie.
``elektrochemie(req, ctx)``: ``ctx.get(item, "table")`` returns the loaded file {"name", "obj"}.
"""
from __future__ import annotations

import math

import numpy as np

import labsection as LS
from labsection import ToolError, field, thin

MODES = ("cv", "eis", "zyklen", "ca", "polar", "ocp")
AUTO = {"eis": "eis", "cycler": "zyklen", "cv": "cv", "lsv": "cv", "ca": "ca", "ocp": "ocp"}


def _err(e):
    return ToolError(str(e))


def _file(req, ctx):
    from labcalc import echem_files as EF
    if not req.get("item"):
        raise ToolError("Messdatei fehlt")
    it = ctx.get(req["item"], "table")
    try:
        f = EF.read(it["obj"], it["name"])
    except EF.EchemFileError as e:
        raise ToolError(f"{it['name']}: {e}") from None
    return f, EF.arrays(f), it["name"]


def elektrochemie(req: dict, ctx) -> dict:
    f, a, name = _file(req, ctx)
    mode = req.get("mode") or "auto"
    if mode == "auto":
        mode = AUTO.get(f["kind"], "")
    en = req.get("lang") == "en"
    if mode not in MODES:
        raise ToolError("Technique not recognised: choose cyclic voltammetry, impedance, cycling, chronoamperometry, "
                        "polarisation curve or open-circuit potential" if en else
                        "Technik nicht erkannt: CV, Impedanz, Zyklen, Chronoamperometrie, Polarisationskurve oder Ruhepotential wählen")
    need = {"cv": ("E", "I"), "eis": ("f", "Zre", "Zim"), "zyklen": ("t", "I", "E"), "ca": ("t", "I"), "polar": ("E", "I"),
            "ocp": ("t", "E")}[mode]
    miss = [r for r in need if a.get(r) is None]
    if miss:
        raise ToolError(f"{name}: " + ("columns missing for this technique: " if en else "Spalten fehlen für diese Technik: ")
                        + ", ".join(miss))
    out = {"file": {"name": name, "format": f["format"], "kind": f["kind"], "n": f["n"], "technique": f["meta"].get("technique") or f["meta"].get("TAG") or ""},
           "mode": mode}
    try:
        keys = {"cv": _cv, "eis": _eis, "zyklen": _zyklen, "ca": _ca, "polar": _polar, "ocp": _ocp}[mode](req, a, out)
    except (ValueError, ArithmeticError, IndexError, np.linalg.LinAlgError) as e:
        if isinstance(e, ToolError):
            raise
        raise _err(e) from None
    out["refs"] = LS.ref_listing(sorted(set(keys)), req.get("lang", "de"))
    return out


def _T(req):
    return field(req.get("T"), "T", -50, 300, 25.0) + 273.15


def _ok(*xs):
    m = np.ones(len(xs[0]), bool)
    for x in xs:
        m &= np.isfinite(x)
    return m


# ----------------------------------------------------------------------------- OCP (0.9.24)
OCP_REFS = ["astmg59", "iso17475"]


def _ocp(req, a, out):
    """Open-circuit potential over time (an OCP record, e.g. Autolab NOVA): final value as the mean over the last
    ``ocp_window`` seconds, drift from a line over the same window against ``drift_limit`` (labcalc.polarisation, the
    same evaluation as the OCP of the Korrosion tool in Werkstoffe). ``ref``: reference electrode, if known."""
    from labcalc import polarisation as PZ
    t, E = a["t"], a["E"]
    m = _ok(t, E)
    if m.sum() < 5:
        raise ToolError("OCP: weniger als 5 Punkte mit Zeit und Potential")
    t, E = t[m], E[m]
    try:
        o = PZ.ocp_summary(t, E, field(req.get("ocp_window"), "OCP-Fenster", 1, 36000, 60),
                           field(req.get("drift_limit"), "Driftgrenze", 0, 1000, 1.0))
    except PZ.PolarisationError as e:
        raise ToolError(str(e)) from None
    ref = req.get("ref") if req.get("ref") in PZ.references() else None
    x, y = thin(t, E, n=2000)
    o.update(curve={"t": x, "E": y}, ref=ref, n_all=int(len(t)))
    out["ocp"] = o
    return OCP_REFS


# ----------------------------------------------------------------------------- CV
def _cv(req, a, out):
    from labcalc import voltammetry as VO
    E, I = a["E"], a["I"]
    t = a.get("t")
    m = _ok(E, I) if t is None else _ok(E, I, t)
    cyc = a.get("cycle")
    cycles = sorted({int(c) for c in cyc[m & np.isfinite(cyc)]}) if cyc is not None else []
    k = int(field(req.get("cycle"), "Zyklus", 1, 10000, cycles[0] if cycles else 1))
    if cycles:
        if k not in cycles:
            raise ToolError(f"Zyklus {k} nicht in der Datei ({cycles[0]} … {cycles[-1]})")
        m &= cyc == k
    E, I = E[m], I[m]
    t = t[m] if t is not None else None
    A = field(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = field(req.get("n"), "n", 0.1, 10, 1)
    Tk = _T(req)
    pk = VO.cv_peaks(E, I, field(req.get("foot"), "Fussbereich", 0.03, 0.4, 0.15), n, Tk)
    v = req.get("v")
    if v in (None, "") and t is not None and len(t) > 3:
        dt, dE = np.diff(t), np.abs(np.diff(E))
        ok = dt > 0
        vv = float(np.median(dE[ok] / dt[ok])) if ok.any() else None
        out["v_file"] = vv
        v = vv
    v = field(v, "Vorschub", 1e-6, 1e4) if v not in (None, "") else None
    out.update(cycle=k if cycles else None, cycles=cycles, area=A, n=n, T=Tk, v=v, peaks=pk)
    x, y = thin(E, I)
    out["curve"] = {"E": x, "I": y}
    C = req.get("C")
    if C not in (None, "") and v and pk.get("ipa"):
        C = field(C, "c", 1e-9, 20)
        D = (pk["ipa"] / (0.4463 * n * VO.F * A * C / 1000.0)) ** 2 * VO.R * Tk / (n * VO.F * v)
        out["D_peak"] = {"D": D, "C": C, "ip": pk["ipa"]}
    rows = [r for r in (req.get("rs_rows") or []) if r.get("v") not in (None, "") and r.get("ip") not in (None, "")]
    if len(rows) >= 2:
        if req.get("C") in (None, ""):
            raise ToolError("Konzentration c für die Randles–Ševčík-Auswertung angeben")
        vs = [field(r["v"], "v", 1e-6, 1e4) for r in rows]
        ips = [field(r["ip"], "i_p", -1e9, 1e9) * 1e-6 for r in rows]          # µA → A
        out["rs"] = {**VO.diffusion_from_scan_rates(vs, ips, n, A, field(req.get("C"), "c", 1e-9, 20), Tk, origin=not req.get("rs_intercept")),
                     "v": vs, "ip": [abs(x) for x in ips]}
    rde = _rde(req, n, A)
    if rde:
        out["rde"] = rde
    return VO.REFS


# Below this share of 1/i (at the largest current) the intercept 1/i_k is taken as zero: the currents are diffusion
# limited and i_k is not determinable. A rule of this tool (0.9.16), not from a standard.
KL_MIN_SHARE = 0.02


def _rde(req, n, A):
    """Rotating disk (0.9.16): rows {rpm, iL [µA], i [µA]}. Levich: D from the limiting currents i_L against ω^½ (needs c).
    Koutecký–Levich: 1/i against ω^−½ for the currents i at one potential in the mixed region (at least three rows);
    i_k from the intercept, B from the slope. Returns None without rows."""
    from labcalc import voltammetry as VO
    num = lambda r, k: r.get(k) not in (None, "")                       # noqa: E731
    rows = [r for r in (req.get("rde_rows") or []) if num(r, "rpm") and (num(r, "iL") or num(r, "i"))]
    if not rows:
        return None
    if len(rows) < 2:
        raise ToolError("Rotierende Scheibe: mindestens zwei Drehzahlen angeben")
    nu = field(req.get("nu"), "ν", 1e-4, 1.0, 0.01)
    out = {"nu": nu, "rpm": [], "iL": [], "i": []}
    for r in rows:
        out["rpm"].append(field(r["rpm"], "Drehzahl", 1, 1e5))
        out["iL"].append(abs(field(r["iL"], "i_L", -1e9, 1e9)) * 1e-6 if num(r, "iL") else None)       # µA → A
        out["i"].append(abs(field(r["i"], "i", -1e9, 1e9)) * 1e-6 if num(r, "i") else None)
    out["omega"] = [float(w) for w in VO.rpm_to_omega(out["rpm"])]
    if len(set(out["rpm"])) < len(out["rpm"]):
        raise ToolError("Rotierende Scheibe: jede Drehzahl nur einmal")
    lv = [(w, x) for w, x in zip(out["omega"], out["iL"]) if x is not None]
    if len(lv) >= 2:
        if req.get("C") in (None, ""):
            raise ToolError("Konzentration c für die Levich-Auswertung angeben")
        try:
            out["levich"] = {**VO.diffusion_from_levich([w for w, _ in lv], [x for _, x in lv], n, A, field(req.get("C"), "c", 1e-9, 20), nu,
                                                        origin=not req.get("rde_intercept")), "omega": [w for w, _ in lv], "iL": [x for _, x in lv]}
        except VO.VoltammetryError as e:
            raise ToolError(f"Levich: {e}") from None
    kl = [(w, x) for w, x in zip(out["omega"], out["i"]) if x is not None]
    if len(kl) >= 3:
        try:
            fit = VO.koutecky_levich([w for w, _ in kl], [x for _, x in kl])
            share = fit["intercept"] * max(x for _, x in kl)              # 1/i_k as a share of 1/i at the largest current
            if share < KL_MIN_SHARE:
                raise VO.VoltammetryError(f"kinetischer Anteil 1/i_k nur {100 * share:.2g} % von 1/i: praktisch rein diffusionsbegrenzt, i_k nicht bestimmbar")
            out["kl"] = {**fit, "share": share, "omega": [w for w, _ in kl], "i": [x for _, x in kl]}
        except VO.VoltammetryError as e:
            out["kl_error"] = str(e)                                       # shown on the page, not an error of the whole tool
        if req.get("E_kl") not in (None, ""):
            out["E_kl"] = field(req.get("E_kl"), "E", -10, 10)
    elif kl:
        out["kl_error"] = "Koutecký–Levich: mindestens drei Ströme i angeben"
    if "levich" not in out and "kl" not in out and "kl_error" not in out:
        raise ToolError("Rotierende Scheibe: Grenzströme i_L (Levich) oder Ströme i bei einem Potential (Koutecký–Levich) angeben")
    return out


# ----------------------------------------------------------------------------- Impedanz
def _parallel_pairs(tree):
    """(R-Name, C/Q-Name) je Parallelschaltung aus genau einem R und einem C oder Q als Zweigen."""
    out = []
    if tree[0] == "p":
        el = [b for b in tree[1] if b[0] == "e"]
        rs = [b[2] for b in el if b[1] == "R"]
        cs = [(b[1], b[2]) for b in el if b[1] in ("C", "Q")]
        if len(tree[1]) == 2 and len(rs) == 1 and len(cs) == 1:
            out.append((rs[0], cs[0]))
        elif len(cs) == 1:                                       # Randles: p(R1-W1, Q1) → R1 ist R_ct
            for b in tree[1]:
                if b[0] == "s" and b[1][0][0] == "e" and b[1][0][1] == "R":
                    out.append((b[1][0][2], cs[0]))
    if tree[0] in ("s", "p"):
        for b in tree[1]:
            out += _parallel_pairs(b)
    return out


def _eis(req, a, out):
    from labcalc import eis as EI
    m = _ok(a["f"], a["Zre"], a["Zim"]) & (a["f"] > 0)
    f, Z = a["f"][m], a["Zre"][m] + 1j * a["Zim"][m]
    fmin = req.get("fmin")
    fmax = req.get("fmax")
    if fmin not in (None, ""):
        keep = f >= field(fmin, "f min", 0)
        f, Z = f[keep], Z[keep]
    if fmax not in (None, ""):
        keep = f <= field(fmax, "f max", 0)
        f, Z = f[keep], Z[keep]
    circuit = str(req.get("circuit") or "R0-p(R1,Q1)")
    tree = EI.parse(circuit)
    fit = EI.fit(circuit, f, Z)
    A = field(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = field(req.get("n"), "n", 0.1, 10, 1)
    Tk = _T(req)
    p = fit["params"]
    der = []
    for rn, (kind, cn) in _parallel_pairs(tree):
        d = {"R": rn, "el": cn, "kind": kind, "Rct": p[rn]}
        if kind == "Q":
            d["C"] = EI.cpe_capacitance(p[cn], p[cn + "_alpha"], p[rn])
            d["alpha"] = p[cn + "_alpha"]
            d["Q"] = p[cn]
        else:
            d["C"] = p[cn]
        d["C_area"] = d["C"] / A
        d["f_peak"] = 1 / (2 * math.pi * p[rn] * d["C"])
        d.update(EI.exchange_current(p[rn], A, n, Tk))
        zp = EI.impedance(tree, [d["f_peak"]], p)[0]
        d["Z_peak"] = [float(zp.real), float(zp.imag)]           # Punkt des Modells bei der Scheitelfrequenz
        der.append(d)
    o = np.argsort(-f)
    out.update(circuit=circuit, names=fit["names"], params=p, stderr=fit["stderr"], chi2=fit["chi2"], chi2_red=fit["chi2_red"],
               converged=fit["converged"], rel_res_max=fit["rel_res_max"], derived=der, area=A, n=n, T=Tk,
               data={"f": f[o].tolist(), "Zre": Z.real[o].tolist(), "Zim": Z.imag[o].tolist()},
               model={"f": f[o].tolist(), "Zre": fit["Z_fit"].real[o].tolist(), "Zim": fit["Z_fit"].imag[o].tolist()},
               n_points=int(len(f)))
    return EI.REFS + (EI.REFS_CPE if any(d["kind"] == "Q" for d in der) else []) + (EI.REFS_I0 if der else [])


# ----------------------------------------------------------------------------- Zyklen
def _zyklen(req, a, out):
    from labcalc import cycler as CY
    m = _ok(a["t"], a["I"], a["E"])
    t, I, U = a["t"][m], a["I"][m], a["E"][m]
    cyc = a.get("cycle")
    cyc = cyc[m] if cyc is not None and np.all(np.isfinite(cyc[m])) and not req.get("own_cycles") else None
    pos = req.get("charge_positive", True) is not False
    st = CY.cycle_stats(t, I, U, cyc, pos)
    mass = req.get("mass")
    mass = field(mass, "Aktivmasse", 1e-6, 1e6) if mass not in (None, "") else None
    rows = st["cycles"]
    if mass:
        for r in rows:
            r["q_ch"], r["q_dis"] = r["Q_ch"] / (mass / 1000.0), r["Q_dis"] / (mass / 1000.0)   # mAh/g aus mg
    full = [r for r in rows if r["Q_dis"] > 0 and r["Q_ch"] > 0]
    lim = field(req.get("limit"), "Grenze", 1, 99.9, 80) / 100.0
    if len(full) >= 2:
        out["fade"] = CY.fade([r["Q_dis"] for r in full], lim, [r["cycle"] for r in full])
    k = int(field(req.get("dq_cycle"), "Zyklus für dQ/dV", 1, 1e6, full[0]["cycle"] if full else 1))
    dU = field(req.get("dU"), "dU", 0.1, 200, 5.0) / 1000.0
    sm = int(field(req.get("smooth"), "Glättung", 1, 101, 5))
    segs = [s for s in st["segments"] if s.get("cycle") == k and s["kind"] in ("charge", "discharge")]
    dq = {}
    for kind in ("charge", "discharge"):
        ss = [s for s in segs if s["kind"] == kind]
        if not ss:
            continue
        s = max(ss, key=lambda s: s["i1"] - s["i0"])
        tt, ii, uu = t[s["i0"]:s["i1"] + 1], np.abs(I[s["i0"]:s["i1"] + 1]), U[s["i0"]:s["i1"] + 1]
        if len(tt) < 6:
            continue
        q = np.concatenate([[0.0], np.cumsum((ii[1:] + ii[:-1]) / 2 * np.diff(tt))]) / 3.6
        try:
            dq[kind] = CY.dqdv(uu, q, dU, sm)
        except CY.CyclerError:
            continue
    out.update(cycles=rows, n_cycles=st["n"], mass=mass, charge_positive=pos, limit=lim, dq_cycle=k, dU=dU, smooth=sm, dqdv=dq)
    x, y, z = thin(t, U, I)
    out["curve"] = {"t": x, "U": y, "I": z}
    return []


# ----------------------------------------------------------------------------- Chronoamperometrie
def _ca(req, a, out):
    from labcalc import voltammetry as VO
    m = _ok(a["t"], a["I"])
    t, I = a["t"][m], a["I"][m]
    if len(t) < 3:
        raise ToolError("zu wenige Punkte")
    # die Zeit der Datei zählt ab dem Potentialsprung (Gamry, CHI, BioLogic: Beginn der Technik)
    t0 = field(req.get("t_min"), "t min", 0, 1e6, 0.1)
    t1 = req.get("t_max")
    keep = t > max(t0, 0)
    if t1 not in (None, ""):
        keep &= t <= field(t1, "t max", 0)
    if keep.sum() < 3:
        raise ToolError("zu wenige Punkte im Zeitfenster")
    A = field(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = field(req.get("n"), "n", 0.1, 10, 1)
    out.update(area=A, n=n, t_min=t0, window=[float(t[keep][0]), float(t[keep][-1])], n_fit=int(keep.sum()))
    C = req.get("C")
    if C not in (None, ""):
        out["cottrell"] = VO.diffusion_from_cottrell(t[keep], I[keep], n, A, field(C, "c", 1e-9, 20), origin=not req.get("intercept"))
        out["cottrell"]["C"] = float(C)
    x, y = thin(t, I)
    out["curve"] = {"t": x, "I": y}
    out["fitpts"] = {"x": (t[keep] ** -0.5).tolist(), "y": np.abs(I[keep]).tolist()}
    return VO.REFS


# ----------------------------------------------------------------------------- Polarisationskurve
def _polar(req, a, out):
    """Polarisationskurve einer Wasserstoff-Brennstoffzelle oder eines Wasser-Elektrolyseurs: Spalte E ist die
    Zellspannung, der Betrag des Stroms durch die Fläche die Stromdichte (labcalc.polcurve)."""
    from labcalc import polcurve as PC
    m = _ok(a["E"], a["I"])
    U, I = a["E"][m], np.abs(a["I"][m])
    A = field(req.get("area"), "Fläche", 1e-6, 1e5, 1.0)
    dev = req.get("device") or "fuelcell"
    if dev not in ("fuelcell", "electrolyser"):
        raise ToolError("Gerät: Brennstoffzelle oder Elektrolyseur")
    Tk = _T(req)
    try:
        w = PC.water_voltages(Tk)
        fit = PC.fit_fuelcell(I / A, U) if dev == "fuelcell" else PC.fit_electrolyser(I / A, U)
        pw = PC.power(I / A, U) if dev == "fuelcell" else None
    except PC.PolCurveError as e:
        raise ToolError(str(e)) from None
    ii, uu, uf = (np.asarray(fit.pop(k), float) for k in ("i", "U", "U_fit"))
    fit.pop("refs", None)
    i_at = req.get("i_at")
    if i_at in (None, ""):
        if pw:
            i_at, src = pw["i_Pmax"], "pmax"
        elif ii[0] <= 1.0 <= ii[-1]:
            i_at, src = 1.0, "one"
        else:
            i_at, src = float(ii[-1]), "max"
    else:
        i_at, src = field(i_at, "Bezugsstromdichte", 1e-9, 100), "input"
    U_at = PC.at_current(ii, uu, i_at)
    if U_at is None:
        raise ToolError(f"Bezugsstromdichte {i_at:g} A/cm² ausserhalb der Messung ({ii[0]:g} … {ii[-1]:g} A/cm²)")
    if dev == "fuelcell":
        eff = {"hhv": U_at / w["E_tn"], "rev": U_at / w["E_rev"]}
    else:
        eff = {"hhv": w["E_tn"] / U_at, "rev": w["E_rev"] / U_at}
    x, y, z = thin(ii, uu, uf)
    out.update(device=dev, area=A, T=Tk, water={k: w[k] for k in ("E_rev", "E_tn", "dH", "dS", "dG", "S")}, fit=fit,
               power={k: pw[k] for k in ("P_max", "i_Pmax", "U_Pmax", "at_end")} if pw else None,
               i0=PC.exchange_current(fit, w["E_rev"]), i_at=float(i_at), at_src=src, U_at=U_at, eff=eff,
               i_range=[float(ii[0]), float(ii[-1])], n_fit=int(len(ii)),
               curve={"i": np.asarray(x, float).tolist(), "U": np.asarray(y, float).tolist(), "U_fit": np.asarray(z, float).tolist()})
    if pw:
        out["curve"]["P"] = (np.asarray(x, float) * np.asarray(y, float)).tolist()
    return PC.REFS + PC.REFS_THERMO


run = elektrochemie
