"""Werkzeug Elektrochemie (EC-10): Zyklovoltammetrie, Impedanz, Zyklierdaten und Chronoamperometrie aus einer
Messdatei (BioLogic, Gamry, CHI, PalmSens, Arbin, Neware, NOVA oder Tabelle). Die Rechnung steht in der SDK
(labcalc.voltammetry, labcalc.eis, labcalc.cycler, labcalc.echem_files); hier Eingaben, Auswahl und Ergebnisform.

Vorläufig ein Werkzeug der Werkstoffe; das eigene Modul `elektrochemie` (Ticket EC-10) folgt.
"""
from __future__ import annotations

import math

import numpy as np

MODES = ("cv", "eis", "zyklen", "ca", "polar")
AUTO = {"eis": "eis", "cycler": "zyklen", "cv": "cv", "lsv": "cv", "ca": "ca"}


def _tools():
    from . import tools as T
    return T


def _err(e):
    return _tools().ToolError(str(e))


def _file(req, ctx):
    from labcalc import echem_files as EF
    T = _tools()
    if not req.get("item"):
        raise T.ToolError("Messdatei fehlt")
    it = ctx.get(req["item"], "table")
    try:
        f = EF.read(it["obj"], it["name"])
    except EF.EchemFileError as e:
        raise T.ToolError(f"{it['name']}: {e}") from None
    return f, EF.arrays(f), it["name"]


def elektrochemie(req: dict, ctx) -> dict:
    from . import refs as RF
    T = _tools()
    f, a, name = _file(req, ctx)
    mode = req.get("mode") or "auto"
    if mode == "auto":
        mode = AUTO.get(f["kind"], "")
    if mode not in MODES:
        raise T.ToolError("Technik nicht erkannt: CV, Impedanz, Zyklen, Chronoamperometrie oder Polarisationskurve wählen")
    need = {"cv": ("E", "I"), "eis": ("f", "Zre", "Zim"), "zyklen": ("t", "I", "E"), "ca": ("t", "I"), "polar": ("E", "I")}[mode]
    miss = [r for r in need if a.get(r) is None]
    if miss:
        raise T.ToolError(f"{name}: Spalten fehlen für diese Technik: {', '.join(miss)}")
    out = {"file": {"name": name, "format": f["format"], "kind": f["kind"], "n": f["n"], "technique": f["meta"].get("technique") or f["meta"].get("TAG") or ""},
           "mode": mode}
    try:
        keys = {"cv": _cv, "eis": _eis, "zyklen": _zyklen, "ca": _ca, "polar": _polar}[mode](req, a, out)
    except (ValueError, ArithmeticError, IndexError, np.linalg.LinAlgError) as e:
        if isinstance(e, T.ToolError):
            raise
        raise _err(e) from None
    out["refs"] = RF.listing(sorted(set(keys)), req.get("lang", "de"))
    return out


def _T(req):
    return _tools()._f(req.get("T"), "T", -50, 300, 25.0) + 273.15


def _ok(*xs):
    m = np.ones(len(xs[0]), bool)
    for x in xs:
        m &= np.isfinite(x)
    return m


# ----------------------------------------------------------------------------- CV
def _cv(req, a, out):
    from labcalc import voltammetry as VO
    T = _tools()
    E, I = a["E"], a["I"]
    t = a.get("t")
    m = _ok(E, I) if t is None else _ok(E, I, t)
    cyc = a.get("cycle")
    cycles = sorted({int(c) for c in cyc[m & np.isfinite(cyc)]}) if cyc is not None else []
    k = int(_tools()._f(req.get("cycle"), "Zyklus", 1, 10000, cycles[0] if cycles else 1))
    if cycles:
        if k not in cycles:
            raise T.ToolError(f"Zyklus {k} nicht in der Datei ({cycles[0]} … {cycles[-1]})")
        m &= cyc == k
    E, I = E[m], I[m]
    t = t[m] if t is not None else None
    A = T._f(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = T._f(req.get("n"), "n", 0.1, 10, 1)
    Tk = _T(req)
    pk = VO.cv_peaks(E, I, T._f(req.get("foot"), "Fussbereich", 0.03, 0.4, 0.15), n, Tk)
    v = req.get("v")
    if v in (None, "") and t is not None and len(t) > 3:
        dt, dE = np.diff(t), np.abs(np.diff(E))
        ok = dt > 0
        vv = float(np.median(dE[ok] / dt[ok])) if ok.any() else None
        out["v_file"] = vv
        v = vv
    v = T._f(v, "Vorschub", 1e-6, 1e4) if v not in (None, "") else None
    out.update(cycle=k if cycles else None, cycles=cycles, area=A, n=n, T=Tk, v=v, peaks=pk)
    x, y = T.thin(E, I)
    out["curve"] = {"E": x, "I": y}
    C = req.get("C")
    if C not in (None, "") and v and pk.get("ipa"):
        C = T._f(C, "c", 1e-9, 20)
        D = (pk["ipa"] / (0.4463 * n * VO.F * A * C / 1000.0)) ** 2 * VO.R * Tk / (n * VO.F * v)
        out["D_peak"] = {"D": D, "C": C, "ip": pk["ipa"]}
    rows = [r for r in (req.get("rs_rows") or []) if r.get("v") not in (None, "") and r.get("ip") not in (None, "")]
    if len(rows) >= 2:
        if req.get("C") in (None, ""):
            raise T.ToolError("Konzentration c für die Randles–Ševčík-Auswertung angeben")
        vs = [T._f(r["v"], "v", 1e-6, 1e4) for r in rows]
        ips = [T._f(r["ip"], "i_p", -1e9, 1e9) * 1e-6 for r in rows]          # µA → A
        out["rs"] = {**VO.diffusion_from_scan_rates(vs, ips, n, A, T._f(req.get("C"), "c", 1e-9, 20), Tk, origin=not req.get("rs_intercept")),
                     "v": vs, "ip": [abs(x) for x in ips]}
    return VO.REFS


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
    T = _tools()
    m = _ok(a["f"], a["Zre"], a["Zim"]) & (a["f"] > 0)
    f, Z = a["f"][m], a["Zre"][m] + 1j * a["Zim"][m]
    fmin = req.get("fmin")
    fmax = req.get("fmax")
    if fmin not in (None, ""):
        keep = f >= T._f(fmin, "f min", 0)
        f, Z = f[keep], Z[keep]
    if fmax not in (None, ""):
        keep = f <= T._f(fmax, "f max", 0)
        f, Z = f[keep], Z[keep]
    circuit = str(req.get("circuit") or "R0-p(R1,Q1)")
    tree = EI.parse(circuit)
    fit = EI.fit(circuit, f, Z)
    A = T._f(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = T._f(req.get("n"), "n", 0.1, 10, 1)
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
    T = _tools()
    m = _ok(a["t"], a["I"], a["E"])
    t, I, U = a["t"][m], a["I"][m], a["E"][m]
    cyc = a.get("cycle")
    cyc = cyc[m] if cyc is not None and np.all(np.isfinite(cyc[m])) and not req.get("own_cycles") else None
    pos = req.get("charge_positive", True) is not False
    st = CY.cycle_stats(t, I, U, cyc, pos)
    mass = req.get("mass")
    mass = T._f(mass, "Aktivmasse", 1e-6, 1e6) if mass not in (None, "") else None
    rows = st["cycles"]
    if mass:
        for r in rows:
            r["q_ch"], r["q_dis"] = r["Q_ch"] / (mass / 1000.0), r["Q_dis"] / (mass / 1000.0)   # mAh/g aus mg
    full = [r for r in rows if r["Q_dis"] > 0 and r["Q_ch"] > 0]
    lim = T._f(req.get("limit"), "Grenze", 1, 99.9, 80) / 100.0
    if len(full) >= 2:
        out["fade"] = CY.fade([r["Q_dis"] for r in full], lim, [r["cycle"] for r in full])
    k = int(T._f(req.get("dq_cycle"), "Zyklus für dQ/dV", 1, 1e6, full[0]["cycle"] if full else 1))
    dU = T._f(req.get("dU"), "dU", 0.1, 200, 5.0) / 1000.0
    sm = int(T._f(req.get("smooth"), "Glättung", 1, 101, 5))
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
    x, y, z = T.thin(t, U, I)
    out["curve"] = {"t": x, "U": y, "I": z}
    return []


# ----------------------------------------------------------------------------- Chronoamperometrie
def _ca(req, a, out):
    from labcalc import voltammetry as VO
    T = _tools()
    m = _ok(a["t"], a["I"])
    t, I = a["t"][m], a["I"][m]
    if len(t) < 3:
        raise T.ToolError("zu wenige Punkte")
    # die Zeit der Datei zählt ab dem Potentialsprung (Gamry, CHI, BioLogic: Beginn der Technik)
    t0 = T._f(req.get("t_min"), "t min", 0, 1e6, 0.1)
    t1 = req.get("t_max")
    keep = t > max(t0, 0)
    if t1 not in (None, ""):
        keep &= t <= T._f(t1, "t max", 0)
    if keep.sum() < 3:
        raise T.ToolError("zu wenige Punkte im Zeitfenster")
    A = T._f(req.get("area"), "Fläche", 1e-6, 1e4, 1.0)
    n = T._f(req.get("n"), "n", 0.1, 10, 1)
    out.update(area=A, n=n, t_min=t0, window=[float(t[keep][0]), float(t[keep][-1])], n_fit=int(keep.sum()))
    C = req.get("C")
    if C not in (None, ""):
        out["cottrell"] = VO.diffusion_from_cottrell(t[keep], I[keep], n, A, T._f(C, "c", 1e-9, 20), origin=not req.get("intercept"))
        out["cottrell"]["C"] = float(C)
    x, y = T.thin(t, I)
    out["curve"] = {"t": x, "I": y}
    out["fitpts"] = {"x": (t[keep] ** -0.5).tolist(), "y": np.abs(I[keep]).tolist()}
    return VO.REFS


# ----------------------------------------------------------------------------- Polarisationskurve
def _polar(req, a, out):
    """Polarisationskurve einer Wasserstoff-Brennstoffzelle oder eines Wasser-Elektrolyseurs: Spalte E ist die
    Zellspannung, der Betrag des Stroms durch die Fläche die Stromdichte (labcalc.polcurve)."""
    from labcalc import polcurve as PC
    T = _tools()
    m = _ok(a["E"], a["I"])
    U, I = a["E"][m], np.abs(a["I"][m])
    A = T._f(req.get("area"), "Fläche", 1e-6, 1e5, 1.0)
    dev = req.get("device") or "fuelcell"
    if dev not in ("fuelcell", "electrolyser"):
        raise T.ToolError("Gerät: Brennstoffzelle oder Elektrolyseur")
    Tk = _T(req)
    try:
        w = PC.water_voltages(Tk)
        fit = PC.fit_fuelcell(I / A, U) if dev == "fuelcell" else PC.fit_electrolyser(I / A, U)
        pw = PC.power(I / A, U) if dev == "fuelcell" else None
    except PC.PolCurveError as e:
        raise T.ToolError(str(e)) from None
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
        i_at, src = T._f(i_at, "Bezugsstromdichte", 1e-9, 100), "input"
    U_at = PC.at_current(ii, uu, i_at)
    if U_at is None:
        raise T.ToolError(f"Bezugsstromdichte {i_at:g} A/cm² ausserhalb der Messung ({ii[0]:g} … {ii[-1]:g} A/cm²)")
    if dev == "fuelcell":
        eff = {"hhv": U_at / w["E_tn"], "rev": U_at / w["E_rev"]}
    else:
        eff = {"hhv": w["E_tn"] / U_at, "rev": w["E_rev"] / U_at}
    x, y, z = T.thin(ii, uu, uf)
    out.update(device=dev, area=A, T=Tk, water={k: w[k] for k in ("E_rev", "E_tn", "dH", "dS", "dG", "S")}, fit=fit,
               power={k: pw[k] for k in ("P_max", "i_Pmax", "U_Pmax", "at_end")} if pw else None,
               i0=PC.exchange_current(fit, w["E_rev"]), i_at=float(i_at), at_src=src, U_at=U_at, eff=eff,
               i_range=[float(ii[0]), float(ii[-1])], n_fit=int(len(ii)),
               curve={"i": np.asarray(x, float).tolist(), "U": np.asarray(y, float).tolist(), "U_fit": np.asarray(z, float).tolist()})
    if pw:
        out["curve"]["P"] = (np.asarray(x, float) * np.asarray(y, float)).tolist()
    return PC.REFS + PC.REFS_THERMO
