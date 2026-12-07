"""What an electrochemistry section writes into a report (figures, methods, results, values), lifted from Werkstoffe
(werk/bundle.py) in 0.9.14. ``w_elektrochemie(s, res, req)`` with ``s`` a labsection.Sec."""
from __future__ import annotations

from labbundle import num, tex_escape
from labsection import Sec, tx
from labsection import draw as _draw
from labsection import file_cite as _file_cite
from labsection import sci as _sci

from . import figures as CH
from . import parts as FP


def _amp(v: float, lang: str) -> tuple[str, float]:
    """Strom in der Einheit, in der er zwischen 1 und 1000 liegt: (Einheit, Faktor)."""
    f, u = CH._iscale([v])
    return u, f


def _pts(s: Sec, id: str, cols, columns, de: str, en: str, labels: dict, marks: bool = False):
    """IN-4: the points a figure draws, as a data item next to it (CSV in the export, re-plottable in Diagramme)."""
    plot = {"x": cols[0], "y": cols[1]}
    if marks:
        plot["style"] = "marks"
    s.curve(id, cols, columns, s.L(de, en), labels=labels, plot=plot)


def w_elektrochemie(s: Sec, res: dict, req: dict):
    """Elektrochemie (EC-10): je Messart Abbildungen, Methodentext und Werte."""
    fc = _file_cite(s, s.ctx.get(req["item"])) if req.get("item") else ""
    fl = res["file"]
    what = {"cv": ("Zyklovoltammetrie", "Cyclic voltammetry"), "eis": ("Impedanzspektrum", "Impedance spectrum"),
            "zyklen": ("Zyklierdaten", "Cycling data"), "ca": ("Chronoamperometrie", "Chronoamperometry"),
            "polar": ("Polarisationskurve", "Polarisation curve"), "ocp": ("Ruhepotential", "Open-circuit potential")}[res["mode"]]
    s.m.append(s.L(f"Messdatei {tex_escape(fl['name'])}{fc} ({tex_escape(fl['format'])}, {fl['n']} Zeilen), ausgewertet als {what[0]}.",
                   f"Data file {tex_escape(fl['name'])}{fc} ({tex_escape(fl['format'])}, {fl['n']} rows), evaluated as {what[1].lower()}."))
    {"cv": _ec_cv, "eis": _ec_eis, "zyklen": _ec_zyklen, "ca": _ec_ca, "polar": _ec_polar, "ocp": _ec_ocp}[res["mode"]](s, res, req)
    if res.get("rde"):
        _ec_rde(s, res, req)


def _ec_ocp(s: Sec, res: dict, req: dict):
    """Open-circuit potential over time (0.9.24): figure and data as the Korrosion tool of Werkstoffe draws them."""
    o = res["ocp"]
    rn = CH.ref_short(o.get("ref"), s.lang)
    s.fig(_draw(CH.fig_ocp, o, s.lang), "ocp", tx(s.L("Ruhepotential über der Zeit", "Open-circuit potential over time")) + "{parts}.",
          cites=["astmg59"], width="0.65", **FP.ocp(o, s.lang, s.pid))
    c = o.get("curve") or {}
    _pts(s, "ocp-daten", ("t_s", "E_V"), (c.get("t") or [], c.get("E") or []),
         "Ruhepotential über der Zeit, Messpunkte (ausgedünnt)", "Open-circuit potential over time, measured points (thinned)",
         {"t_s": r"$t$ [s]", "E_V": tx(f"E vs. {rn} [V]" if rn else "E [V]")})
    w = num(o["window_s"], 0, s.lang)
    s.m.append(s.L(f"Ruhepotential als Mittel über die letzten {w}\\,s der Aufzeichnung, Drift als Steigung einer Geraden über dasselbe "
                   f"Fenster, stabil bei $|\\dot E| \\le$ {num(o['drift_limit'], 1, s.lang)}\\,mV/min (Regel dieses Werkzeugs; "
                   f"ASTM G59{s.c('astmg59')} misst das Ruhepotential nach 5 und 55\\,min)" + ("; Potentiale gegen " + tx(rn) if rn else "") + ".",
                   f"Open-circuit potential as the mean over the last {w}\\,s of the record, drift as the slope of a straight line over the "
                   f"same window, stable at $|\\dot E| \\le$ {num(o['drift_limit'], 1, s.lang)}\\,mV/min (a rule of this tool; "
                   f"ASTM G59{s.c('astmg59')} reads the open-circuit potential after 5 and 55\\,min)" + ("; potentials against " + tx(rn) if rn else "") + "."))
    ve = s.val("ocpE", s.L("Ruhepotential", "Open-circuit potential"), o["E_end"] * 1e3, 1, "mV")
    vd = s.val("ocpDrift", s.L("Drift des Ruhepotentials", "Drift of the open-circuit potential"), o["drift"], 2, "mV/min")
    shape = CH._SHAPE.get(o.get("shape") or "flat", CH._SHAPE["flat"])
    stab = s.L("stabil", "stable") if o["stable"] else s.L("nicht stabil", "not stable")
    s.r.append(s.L(f"Ruhepotential nach {num(o['t_total'], 0, s.lang)}\\,s: {ve}, Drift {vd} ({stab}, {o['n']} Punkte im Fenster); "
                   f"der Verlauf {shape[0]}.",
                   f"Open-circuit potential after {num(o['t_total'], 0, s.lang)}\\,s: {ve}, drift {vd} ({stab}, {o['n']} points in the window); "
                   f"the record {shape[1]}."))


def _ec_rde(s: Sec, res: dict, req: dict):
    """Rotating disk (0.9.16): Levich and Koutecký–Levich from the typed rows."""
    rde = res["rde"]
    nu = num(rde["nu"], 4, s.lang)
    rpm = ", ".join(num(r, 0, s.lang) for r in rde["rpm"])
    s.m.append(s.L(f"Rotierende Scheibenelektrode bei {rpm}\\,min$^{{-1}}$ ($\\omega = 2\\pi \\cdot$ Drehzahl/60), kinematische Viskosität "
                   f"$\\nu$ = {nu}\\,cm$^2$/s{s.c('bard')}.",
                   f"Rotating disk electrode at {rpm}\\,min$^{{-1}}$ ($\\omega = 2\\pi \\cdot$ rate/60), kinematic viscosity "
                   f"$\\nu$ = {nu}\\,cm$^2$/s{s.c('bard')}."))
    lv = rde.get("levich")
    if lv:
        s.fig(_draw(CH.fig_levich, res, s.lang), "levich", tx(s.L("Grenzströme über der Wurzel der Winkelgeschwindigkeit (Levich)",
                                                                  "Limiting currents against the square root of the angular velocity (Levich)")) + "{parts}.",
              cites=["bard"], width="0.6", **FP.levich(res, s.lang, s.pid))
        _pts(s, "levich-daten", ("omega_rad_s", "iL_A"), (lv["omega"], lv["iL"]),
             "Grenzströme je Winkelgeschwindigkeit (Levich)", "Limiting currents per angular velocity (Levich)",
             {"omega_rad_s": r"$\omega$ [rad/s]", "iL_A": r"$i_L$ [A]"}, marks=True)
        s.m.append(s.L("Gerade der Grenzströme $i_L$ über $\\sqrt{\\omega}$" + (" durch den Ursprung" if not req.get("rde_intercept") else "")
                       + ", $D = (s/(0{,}620\\,nFA\\,\\nu^{-1/6}\\,c))^{3/2}$" + s.c("bard") + ".",
                       "Line of the limiting currents $i_L$ against $\\sqrt{\\omega}$" + (" through the origin" if not req.get("rde_intercept") else "")
                       + ", $D = (s/(0.620\\,nFA\\,\\nu^{-1/6}\\,c))^{3/2}$" + s.c("bard") + "."))
        vd = f"{_sci(lv['D'], s.lang)}\\,cm$^2$/s"
        g = _given(s, res, req, T=False, nu=rde.get("nu"))
        s.r.append(s.L(f"Levich: $D$ = {vd}{g}, $R^2$ = {num(lv['r2'], 4, s.lang)}.", f"Levich: $D$ = {vd}{g}, $R^2$ = {num(lv['r2'], 4, s.lang)}."))
    kl = rde.get("kl")
    if kl:
        E = rde.get("E_kl")
        at = (s.L(f" bei $E$ = {num(E, 3, s.lang)}\\,V", f" at $E$ = {num(E, 3, s.lang)}\\,V") if E is not None else "")
        s.fig(_draw(CH.fig_kl, res, s.lang), "kl", tx(s.L("Koutecký–Levich-Auftragung", "Koutecký–Levich plot")) + at + "{parts}.",
              cites=["bard"], width="0.6", **FP.kl(res, s.lang, s.pid))
        _pts(s, "kl-daten", ("omega_rad_s", "i_A"), (kl["omega"], kl["i"]),
             "Ströme je Winkelgeschwindigkeit (Koutecký–Levich)", "Currents per angular velocity (Koutecký–Levich)",
             {"omega_rad_s": r"$\omega$ [rad/s]", "i_A": r"$i$ [A]"}, marks=True)
        s.m.append(s.L(f"Koutecký–Levich: Gerade $1/i$ über $\\omega^{{-1/2}}$ für die Ströme{at}, $1/i = 1/i_k + (1/B)\\,\\omega^{{-1/2}}${s.c('bard')}.",
                       f"Koutecký–Levich: line $1/i$ against $\\omega^{{-1/2}}$ for the currents{at}, $1/i = 1/i_k + (1/B)\\,\\omega^{{-1/2}}${s.c('bard')}."))
        u, f = _amp(kl["i_k"], s.lang)
        ut = u.replace("µ", "$\\mu$")                                       # no raw µ in the LaTeX text
        vk = f"{num(kl['i_k'] * f, 3, s.lang)}\\,{ut}"
        s.r.append(s.L(f"Koutecký–Levich: $i_k$ = {vk}, $R^2$ = {num(kl['r2'], 4, s.lang)}.",
                       f"Koutecký–Levich: $i_k$ = {vk}, $R^2$ = {num(kl['r2'], 4, s.lang)}."))
    elif rde.get("kl_error"):
        s.r.append(s.L("Koutecký–Levich nicht ausgewertet: ", "Koutecký–Levich not evaluated: ") + tex_escape(rde["kl_error"]) + ".")


def _given(s: Sec, res: dict, req: dict, c: bool = True, T: bool = True, nu=None) -> str:
    """C-9: the inputs a diffusion coefficient or exchange current rests on, written next to it."""
    out = []
    if c and req.get("C") not in (None, ""):
        try:
            out.append(f"$c$ = {num(float(req['C']), 4, s.lang)}\\,mol/L")
        except (TypeError, ValueError):
            pass
    if res.get("area") is not None:
        out.append(f"$A$ = {num(res['area'], 4, s.lang)}\\,cm$^2$")
    if res.get("n") is not None:
        out.append(f"$n$ = {num(res['n'], 0, s.lang)}")
    if T and res.get("T") is not None:
        out.append(f"$T$ = {num(res['T'], 2, s.lang)}\\,K")
    if nu is not None:
        out.append(f"$\\nu$ = {num(nu, 4, s.lang)}\\,cm$^2$/s")
    return (s.L(" (mit ", " (with ") + ", ".join(out) + ")") if out else ""


def _ec_cv(s: Sec, res: dict, req: dict):
    pk = res["peaks"]
    cyc = f", {s.L('Zyklus', 'cycle')} {res['cycle']}" if res.get("cycle") else ""
    s.fig(_draw(CH.fig_cv, res, s.lang), "cv", tx(s.L("Zyklovoltammogramm", "Cyclic voltammogram")) + cyc + "{parts}.",
          cites=["bard"], width="0.65", **FP.cv(res, s.lang, s.pid))
    cu = res.get("curve") or {}
    _pts(s, "cv-daten", ("E_V", "I_A"), (cu.get("E") or [], cu.get("I") or []),
         "Zyklovoltammogramm, Messpunkte", "Cyclic voltammogram, measured points",
         {"E_V": r"$E$ [V]", "I_A": r"$I$ [A]"})
    s.m.append(s.L(f"Peakströme über einer Geraden durch den Fuss jedes Asts (erste {num(100 * float(req.get('foot') or 0.15), 0, s.lang)}\\,\\%); "
                   f"reversibel heisst $\\Delta E_p \\le 1{{,}}25 \\cdot 2{{,}}218\\,RT/(nF)$ und $0{{,}}8 \\le |i_{{pc}}/i_{{pa}}| \\le 1{{,}}25${s.c('bard')}.",
                   f"Peak currents above a straight line through the foot of each branch (first {num(100 * float(req.get('foot') or 0.15), 0, s.lang)}\\,\\%); "
                   f"reversible means $\\Delta E_p \\le 1.25 \\cdot 2.218\\,RT/(nF)$ and $0.8 \\le |i_{{pc}}/i_{{pa}}| \\le 1.25${s.c('bard')}."))
    parts = []
    for side, key, sym in (("anodic", "Epa", "E_{pa}"), ("cathodic", "Epc", "E_{pc}")):
        p = pk.get(side)
        if p:
            u, f = _amp(p["ip"], s.lang)
            ve = s.val(key, sym.replace("{", "").replace("}", ""), p["E"], 3, "V")
            vi = s.val("ip" + key[-1], "i_p" + key[-1], p["ip"] * f, 2, u)
            parts.append(f"${sym}$ = {ve}, $i_{{p{key[-1]}}}$ = {vi}")
    if not parts:
        s.r.append(s.L("Im gewählten Zyklus wurde kein Peak gefunden.", "No peak was found in the chosen cycle."))
        return
    s.r.append("; ".join(parts) + ".")
    if pk.get("dEp") is not None:
        vd = s.val("dEp", "ΔE_p", pk["dEp"] * 1000, 0, "mV")
        vh = s.val("Ehalf", "E_1/2", pk["E_half"], 3, "V")
        rev = s.L("reversibel", "reversible") if pk.get("reversible") else s.L("nicht reversibel", "not reversible")
        s.r.append(s.L(f"$\\Delta E_p$ = {vd} (reversibel erwartet {num(pk['dEp_rev'] * 1000, 0, s.lang)}\\,mV), $E_{{1/2}}$ = {vh}, "
                       f"$|i_{{pc}}/i_{{pa}}|$ = {num(pk['ratio'], 2, s.lang)}: {rev}.",
                       f"$\\Delta E_p$ = {vd} (reversible expected {num(pk['dEp_rev'] * 1000, 0, s.lang)}\\,mV), $E_{{1/2}}$ = {vh}, "
                       f"$|i_{{pc}}/i_{{pa}}|$ = {num(pk['ratio'], 2, s.lang)}: {rev}."))
    if res.get("v"):
        src = s.L("aus der Datei", "from the file") if res.get("v_file") and req.get("v") in (None, "") else s.L("Eingabe", "input")
        s.r.append(s.L(f"Vorschubgeschwindigkeit {num(res['v'] * 1000, 1, s.lang)}\\,mV/s ({src}).",
                       f"Scan rate {num(res['v'] * 1000, 1, s.lang)}\\,mV/s ({src})."))
    if res.get("D_peak"):
        d = res["D_peak"]
        s.m.append(s.L(f"Diffusionskoeffizient aus dem anodischen Peakstrom nach Randles–Ševčík{s.c('bard')}: "
                       "$D = \\left(\\frac{i_{pa}}{0{,}4463\\,nFAc}\\right)^2 \\frac{RT}{nFv}$.",
                       f"Diffusion coefficient from the anodic peak current after Randles–Ševčík{s.c('bard')}: "
                       "$D = \\left(\\frac{i_{pa}}{0.4463\\,nFAc}\\right)^2 \\frac{RT}{nFv}$."))
        s.r.append(s.L(f"Mit c = {num(d['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(d['D'], s.lang)}\\,cm$^2$/s.",
                       f"With c = {num(d['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(d['D'], s.lang)}\\,cm$^2$/s."))
    rs = res.get("rs")
    if rs:
        s.fig(_draw(CH.fig_rs, res, s.lang), "rs", tx(s.L("Peakströme über der Wurzel der Vorschubgeschwindigkeit (Randles–Ševčík)",
                                                          "Peak currents against the square root of the scan rate (Randles–Ševčík)")) + "{parts}.",
              cites=["bard"], width="0.6", **FP.rs(res, s.lang, s.pid))
        _pts(s, "rs-daten", ("v_V_s", "ip_A"), (rs["v"], rs["ip"]),
             "Peakströme je Vorschubgeschwindigkeit (Randles–Ševčík)", "Peak currents per scan rate (Randles–Ševčík)",
             {"v_V_s": r"$v$ [V/s]", "ip_A": r"$i_p$ [A]"}, marks=True)
        s.m.append(s.L(f"Aus {rs['n']} Peakströmen bei verschiedenen Vorschubgeschwindigkeiten: Gerade $i_p$ über $\\sqrt v$"
                       + (" durch den Ursprung" if not req.get("rs_intercept") else "") + f", $D = (s/(0{{,}}4463\\,nFAc))^2\\,RT/(nF)${s.c('bard')}.",
                       f"From {rs['n']} peak currents at different scan rates: line $i_p$ against $\\sqrt v$"
                       + (" through the origin" if not req.get("rs_intercept") else "") + f", $D = (s/(0.4463\\,nFAc))^2\\,RT/(nF)${s.c('bard')}."))
        g = _given(s, res, req)
        s.r.append(s.L(f"Randles–Ševčík: $D$ = {_sci(rs['D'], s.lang)}\\,cm$^2$/s{g}, $R^2$ = {num(rs['r2'], 4, s.lang)}.",
                       f"Randles–Ševčík: $D$ = {_sci(rs['D'], s.lang)}\\,cm$^2$/s{g}, $R^2$ = {num(rs['r2'], 4, s.lang)}."))


def _ec_eis(s: Sec, res: dict, req: dict):
    cites = ["orazem2008"] + (["hsu2001"] if any(d["kind"] == "Q" for d in res["derived"]) else [])
    circ = tex_escape(res["circuit"])
    s.fig(_draw(CH.fig_nyquist, res, s.lang), "nyquist", tx(s.L("Nyquist-Diagramm mit dem angepassten Ersatzschaltbild ",
                                                                "Nyquist plot with the fitted equivalent circuit ")) + circ + "{parts}.",
          cites=cites, width="0.6", **FP.eis(res, s.lang, s.pid))
    s.fig(_draw(CH.fig_bode, res, s.lang), "bode", tx(s.L("Bode-Diagramm (Betrag und Phase)", "Bode plot (modulus and phase)")) + "{parts}.",
          cites=["orazem2008"], width="0.6", **FP.eis(res, s.lang, s.pid, bode=True))
    d = res.get("data") or {}
    _pts(s, "eis-daten", ("Zre_Ohm", "Zim_Ohm", "f_Hz"), (d.get("Zre") or [], d.get("Zim") or [], d.get("f") or []),
         "Impedanzspektrum, Messpunkte (Nyquist und Bode)", "Impedance spectrum, measured points (Nyquist and Bode)",
         {"Zre_Ohm": r"$Z'$ [$\Omega$]", "Zim_Ohm": r"$Z''$ [$\Omega$]", "f_Hz": r"$f$ [Hz]"}, marks=True)
    s.m.append(s.L(f"Ersatzschaltbild {circ} nach Levenberg–Marquardt angepasst an {res['n_points']} Frequenzen, Residuen relativ zu $|Z|${s.c('orazem2008')}; "
                   "Widerstände und Kapazitäten als Logarithmus, CPE-Exponent $\\alpha$ zwischen 0 und 1.",
                   f"Equivalent circuit {circ} fitted by Levenberg–Marquardt to {res['n_points']} frequencies, residuals relative to $|Z|${s.c('orazem2008')}; "
                   "resistances and capacitances as logarithms, CPE exponent $\\alpha$ between 0 and 1."))
    unit = {"R": "Ω", "C": "F", "Q": "F·s^(α−1)", "W": "Ω·s^(−1/2)", "L": "H"}
    rows = []
    for n in res["names"]:
        kind = "alpha" if n.endswith("_alpha") else n[0]
        se = (res.get("stderr") or {}).get(n)
        rows.append([tx(n), _sci(res["params"][n], s.lang, 3), _sci(se, s.lang, 2) if se is not None else "--",
                     tx("" if kind == "alpha" else unit.get(kind, ""))])
    s.table("param", [s.L("Parameter", "Parameter"), s.L("Wert", "Value"), s.L("Standardfehler", "Standard error"), s.L("Einheit", "Unit")],
            rows, "lrrl", tx(s.L("Angepasste Parameter des Ersatzschaltbilds ", "Fitted parameters of the equivalent circuit ")) + circ + ".",
            cites=["orazem2008"])
    s.r.append(s.L(f"Anpassung: $\\chi^2$ je Freiheitsgrad = {_sci(res['chi2_red'], s.lang)}, grösste relative Abweichung "
                   f"{num(100 * res['rel_res_max'], 1, s.lang)}\\,\\%" + ("" if res["converged"] else ", nicht konvergiert") + ".",
                   f"Fit: $\\chi^2$ per degree of freedom = {_sci(res['chi2_red'], s.lang)}, largest relative deviation "
                   f"{num(100 * res['rel_res_max'], 1, s.lang)}\\,\\%" + ("" if res["converged"] else ", not converged") + "."))
    for d in res["derived"]:
        rn = tex_escape(d["R"])
        if d["kind"] == "Q":
            s.m.append(s.L(f"Kapazität des CPE {tex_escape(d['el'])} parallel zu {rn} nach Hsu und Mansfeld{s.c('hsu2001')}: "
                           "$C = Q^{1/\\alpha} R^{(1-\\alpha)/\\alpha}$.",
                           f"Capacitance of the CPE {tex_escape(d['el'])} in parallel with {rn} after Hsu and Mansfeld{s.c('hsu2001')}: "
                           "$C = Q^{1/\\alpha} R^{(1-\\alpha)/\\alpha}$."))
        s.m.append(s.L(f"Austauschstrom aus {rn} als Durchtrittswiderstand{s.c('bard')}: $i_0 = RT/(nF R_{{ct}})$.",
                       f"Exchange current from {rn} as charge-transfer resistance{s.c('bard')}: $i_0 = RT/(nF R_{{ct}})$."))
        vr = s.val(f"Rct-{d['R']}", f"R_ct ({d['R']})", d["Rct"], 2, "Ω")
        g = _given(s, res, req, c=False)
        s.r.append(s.L(f"{rn}: $R_{{ct}}$ = {vr}, C = {_sci(d['C'], s.lang)}\\,F ({_sci(d['C_area'] * 1e6, s.lang)}\\,$\\mu$F/cm$^2$), "
                       f"Scheitelfrequenz {_sci(d['f_peak'], s.lang)}\\,Hz, $i_0$ = {_sci(d['i0'], s.lang)}\\,A, "
                       f"$j_0$ = {_sci(d['j0'], s.lang)}\\,A/cm$^2${g}.",
                       f"{rn}: $R_{{ct}}$ = {vr}, C = {_sci(d['C'], s.lang)}\\,F ({_sci(d['C_area'] * 1e6, s.lang)}\\,$\\mu$F/cm$^2$), "
                       f"apex frequency {_sci(d['f_peak'], s.lang)}\\,Hz, $i_0$ = {_sci(d['i0'], s.lang)}\\,A, "
                       f"$j_0$ = {_sci(d['j0'], s.lang)}\\,A/cm$^2${g}."))


def _ec_zyklen(s: Sec, res: dict, req: dict):
    rows = res["cycles"]
    spec = bool(res.get("mass"))
    key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
    s.fig(_draw(CH.fig_zyklen, res, s.lang), "zyklen", tx(s.L("Kapazität und Effizienz je Zyklus", "Capacity and efficiency per cycle")) + "{parts}.",
          width="0.65", **FP.zyklen(res, s.lang, s.pid))
    s.data("zyklen-daten", ["cycle", f"{key}_ch", f"{key}_dis", "CE", "EE"],
           [[r["cycle"], r.get(key + "_ch"), r.get(key + "_dis"), r.get("CE"), r.get("EE")] for r in rows],
           tx(s.L("Kapazität und Effizienz je Zyklus, alle Zyklen", "Capacity and efficiency per cycle, all cycles")),
           labels={"cycle": s.L("Zyklus", "Cycle"), f"{key}_ch": f"${key}_{{ch}}$ [{unit}]", f"{key}_dis": f"${key}_{{dis}}$ [{unit}]",
                   "CE": "CE", "EE": "EE"},
           plot={"x": "cycle", "y": f"{key}_dis", "style": "marks"})
    s.m.append(s.L("Kapazität je Halbzyklus als Integral $Q = \\int |I|\\,dt$ (Trapez), Energie $\\int |UI|\\,dt$; Laden und Entladen nach dem Vorzeichen "
                   "des Stroms" + (", Zyklen nach der Zyklusspalte der Datei" if not req.get("own_cycles") else ", ein neuer Zyklus mit jedem Laden nach einem Entladen")
                   + ". Coulomb-Effizienz $CE = Q_{dis}/Q_{ch}$, Energieeffizienz $EE = E_{dis}/E_{ch}$"
                   + (f"; spezifisch auf {num(res['mass'], 2, s.lang)}\\,mg Aktivmasse" if spec else "") + ".",
                   "Capacity of each half-cycle as the integral $Q = \\int |I|\\,dt$ (trapezoid), energy $\\int |UI|\\,dt$; charge and discharge by the sign "
                   "of the current" + (", cycles from the cycle column of the file" if not req.get("own_cycles") else ", a new cycle with every charge after a discharge")
                   + ". Coulombic efficiency $CE = Q_{dis}/Q_{ch}$, energy efficiency $EE = E_{dis}/E_{ch}$"
                   + (f"; specific to {num(res['mass'], 2, s.lang)}\\,mg of active mass" if spec else "") + "."))
    trows = []
    for r in rows[:30]:
        trows.append([str(r["cycle"]), num(r[key + "_ch"], 2, s.lang), num(r[key + "_dis"], 2, s.lang),
                      num(100 * r["CE"], 2, s.lang) if r.get("CE") is not None else "--",
                      num(100 * r["EE"], 2, s.lang) if r.get("EE") is not None else "--"])
    s.table("zyklen", [s.L("Zyklus", "Cycle"), f"{key}_ch [{unit}]", f"{key}_dis [{unit}]", "CE [%]", "EE [%]"], trows, "rrrrr",
            tx(s.L("Kapazität und Effizienz je Zyklus", "Capacity and efficiency per cycle")) + (s.L(" (erste 30)", " (first 30)") if len(rows) > 30 else "") + ".")
    v1 = s.val("Qdis1", s.L("Entladekapazität im ersten Zyklus", "Discharge capacity in the first cycle"), rows[0][key + "_dis"], 2, unit)
    s.r.append(s.L(f"{res['n_cycles']} Zyklen; Entladekapazität im ersten Zyklus {v1}.", f"{res['n_cycles']} cycles; discharge capacity in the first cycle {v1}."))
    fd = res.get("fade")
    if fd:
        vl = s.val("loss", s.L("Kapazitätsverlust je Zyklus", "Capacity loss per cycle"), fd["loss_pct_per_cycle"], 3, "%")
        vr = s.val("ret", s.L("Kapazitätserhalt im letzten Zyklus", "Capacity retention in the last cycle"), 100 * fd["retention_last"], 1, "%")
        s.m.append(s.L(f"Kapazitätsverlust als Gerade durch die Entladekapazitäten; Lebensende bei {num(100 * fd['limit'], 0, s.lang)}\\,\\% "
                       "der ersten Entladekapazität, gemessen oder entlang der Geraden extrapoliert.",
                       f"Capacity loss as a line through the discharge capacities; end of life at {num(100 * fd['limit'], 0, s.lang)}\\,\\% "
                       "of the first discharge capacity, measured or extrapolated along the line."))
        eol = ""
        if fd.get("cycle_at_limit") is not None:
            eol = s.L(f"; {num(100 * fd['limit'], 0, s.lang)}\\,\\% bei Zyklus {num(fd['cycle_at_limit'], 0, s.lang)}"
                      + (" (extrapoliert)" if fd.get("extrapolated") else ""),
                      f"; {num(100 * fd['limit'], 0, s.lang)}\\,\\% at cycle {num(fd['cycle_at_limit'], 0, s.lang)}"
                      + (" (extrapolated)" if fd.get("extrapolated") else ""))
        s.r.append(s.L(f"Verlust {vl} je Zyklus, Erhalt im letzten Zyklus {vr}{eol}.", f"Loss {vl} per cycle, retention in the last cycle {vr}{eol}."))
    dq = res.get("dqdv") or {}
    if dq:
        s.fig(_draw(CH.fig_dqdv, res, s.lang), "dqdv", tx(s.L(f"Inkrementelle Kapazität dQ/dU im Zyklus {res['dq_cycle']}",
                                                              f"Incremental capacity dQ/dU in cycle {res['dq_cycle']}")) + "{parts}.",
              width="0.6", **FP.dqdv(res, s.lang, s.pid))
        for kind, de, en in (("charge", "Laden", "charge"), ("discharge", "Entladen", "discharge")):
            b = dq.get(kind) or {}
            _pts(s, f"dqdv-{kind}", ("U_V", "dQdU"), (b.get("U") or [], b.get("dQdV") or []),
                 f"dQ/dU beim {de}", f"dQ/dU on {en}", {"U_V": r"$U$ [V]", "dQdU": r"d$Q$/d$U$"})
        s.m.append(s.L(f"dQ/dU: Ladung auf ein Spannungsraster von {num(res['dU'] * 1000, 1, s.lang)}\\,mV interpoliert, zentrale Differenzen, "
                       f"gleitendes Mittel über {res['smooth']} Punkte; Peaks über 10\\,\\% des Höchstwerts, die innerhalb ±50\\,mV um 5\\,\\% abfallen.",
                       f"dQ/dU: charge interpolated onto a voltage grid of {num(res['dU'] * 1000, 1, s.lang)}\\,mV, central differences, "
                       f"moving average over {res['smooth']} points; peaks above 10\\,\\% of the maximum that fall by 5\\,\\% within ±50\\,mV.").replace("±", "$\\pm$"))
        for kind, de, en in (("charge", "Laden", "charge"), ("discharge", "Entladen", "discharge")):
            pk = (dq.get(kind) or {}).get("peaks") or []
            if pk:
                us = ", ".join(num(p["U"], 3, s.lang) for p in pk[:6])
                s.r.append(s.L(f"dQ/dU-Peaks beim {de}: {us}\\,V.", f"dQ/dU peaks on {en}: {us}\\,V."))


def _ec_ca(s: Sec, res: dict, req: dict):
    s.fig(_draw(CH.fig_cottrell, res, s.lang), "cottrell", tx(s.L("Strom über ", "Current against ")) + "$t^{-1/2}$ (Cottrell){parts}.",
          cites=["bard"], width="0.6", **FP.cottrell(res, s.lang, s.pid))
    fp = res.get("fitpts") or {}
    _pts(s, "cottrell-daten", ("t_inv_sqrt_s", "I_A"), (fp.get("x") or [], fp.get("y") or []),
         "Strom über t^-1/2 im Zeitfenster (Cottrell)", "Current against t^-1/2 in the time window (Cottrell)",
         {"t_inv_sqrt_s": r"$t^{-1/2}$ [s$^{-1/2}$]", "I_A": r"$|I|$ [A]"}, marks=True)
    w0, w1 = res["window"]
    s.m.append(s.L(f"Zeitfenster {num(w0, 3, s.lang)} bis {num(w1, 2, s.lang)}\\,s ({res['n_fit']} Punkte), Zeit ab Beginn der Technik in der Datei.",
                   f"Time window {num(w0, 3, s.lang)} to {num(w1, 2, s.lang)}\\,s ({res['n_fit']} points), time from the start of the technique in the file."))
    ct = res.get("cottrell")
    if ct:
        s.m.append(s.L(f"Cottrell{s.c('bard')}: Gerade $|I|$ über $t^{{-1/2}}$" + (" durch den Ursprung" if not req.get("intercept") else "")
                       + ", $D = \\pi\\,(s/(nFAc))^2$.",
                       f"Cottrell{s.c('bard')}: line $|I|$ against $t^{{-1/2}}$" + (" through the origin" if not req.get("intercept") else "")
                       + ", $D = \\pi\\,(s/(nFAc))^2$."))
        s.r.append(s.L(f"Mit c = {num(ct['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(ct['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(ct['r2'], 4, s.lang)}.",
                       f"With c = {num(ct['C'], 4, s.lang)}\\,mol/L, A = {num(res['area'], 4, s.lang)}\\,cm$^2$, n = {num(res['n'], 0, s.lang)}: "
                       f"$D$ = {_sci(ct['D'], s.lang)}\\,cm$^2$/s, $R^2$ = {num(ct['r2'], 4, s.lang)}."))
    else:
        s.r.append(s.L("Ohne Konzentration kein Diffusionskoeffizient.", "No diffusion coefficient without a concentration."))


def _ec_polar(s: Sec, res: dict, req: dict):
    """Polarisationskurve einer Brennstoffzelle oder eines Elektrolyseurs (EC-10)."""
    fc = res["device"] == "fuelcell"
    f, w = res["fit"], res["water"]
    dev = s.L("Brennstoffzelle", "fuel cell") if fc else s.L("Elektrolyseur", "electrolyser")
    s.fig(_draw(CH.fig_polar, res, s.lang), "polar", tx(s.L(f"Polarisationskurve ({dev})", f"Polarisation curve ({dev})")) + "{parts}.",
          cites=["kim1995"] if fc else ["larminie2003"], width="0.65", **FP.polar(res, s.lang, s.pid))
    cu = res.get("curve") or {}
    _pts(s, "polar-daten", ("i_A_cm2", "U_V", "U_fit_V"), (cu.get("i") or [], cu.get("U") or [], cu.get("U_fit") or []),
         "Polarisationskurve, Messpunkte und Anpassung", "Polarisation curve, measured points and fit",
         {"i_A_cm2": r"$i$ [A/cm$^2$]", "U_V": r"$U$ [V]", "U_fit_V": r"$U_{fit}$ [V]"})
    tC = num(res["T"] - 273.15, 1, s.lang)
    s.m.append(s.L(f"Spalte E als Zellspannung, Betrag des Stroms durch die Fläche A = {num(res['area'], 3, s.lang)}\\,cm$^2$ als Stromdichte; "
                   f"{res['n_fit']} Punkte mit $i > 0$ von {num(res['i_range'][0], 4, s.lang)} bis {num(res['i_range'][1], 3, s.lang)}\\,A/cm$^2$. "
                   f"Reversible und thermoneutrale Zellspannung von H$_2$ + ½ O$_2$ → H$_2$O(l) bei {tC}\\,\\textdegree C aus den CODATA-Werten{s.c('cox1989')} "
                   "($E_{rev} = -\\Delta_rG/(2F)$, $E_{tn} = -\\Delta_rH/(2F)$, $\\Delta_rH$ und $\\Delta_rS$ von 25\\,\\textdegree C).",
                   f"Column E as the cell voltage, the magnitude of the current over the area A = {num(res['area'], 3, s.lang)}\\,cm$^2$ as the current density; "
                   f"{res['n_fit']} points with $i > 0$ from {num(res['i_range'][0], 4, s.lang)} to {num(res['i_range'][1], 3, s.lang)}\\,A/cm$^2$. "
                   f"Reversible and thermoneutral cell voltage of H$_2$ + ½ O$_2$ → H$_2$O(l) at {tC}\\,\\textdegree C from the CODATA values{s.c('cox1989')} "
                   "($E_{rev} = -\\Delta_rG/(2F)$, $E_{tn} = -\\Delta_rH/(2F)$, $\\Delta_rH$ and $\\Delta_rS$ of 25\\,\\textdegree C).").replace("½", "$\\frac{1}{2}$").replace("→", "$\\rightarrow$"))
    if fc:
        s.m.append(s.L(f"Angepasst nach Kim et al.{s.c('kim1995')}: $U = E_0 - b\\lg i - R\\,i - m\\,e^{{n i}}$ (kleinste Quadrate, für festes $n$ linear, "
                       "$n$ durch Suche; Terme, die negativ würden, entfallen). $E_0$ ist eine Anpassungskonstante.",
                       f"Fitted after Kim et al.{s.c('kim1995')}: $U = E_0 - b\\lg i - R\\,i - m\\,e^{{n i}}$ (least squares, linear for fixed $n$, "
                       "$n$ by search; terms that would turn negative are dropped). $E_0$ is a fit constant."))
    else:
        s.m.append(s.L(f"Angepasst als $U = E_0 + b\\lg i + R\\,i$ (Aktivierung und Widerstand{s.c('larminie2003')}, lineare kleinste Quadrate); "
                       "ein Stofftransportterm fehlt.",
                       f"Fitted as $U = E_0 + b\\lg i + R\\,i$ (activation and resistance{s.c('larminie2003')}, linear least squares); "
                       "there is no mass-transport term."))
    vb = s.val("polB", s.L("Tafel-Steigung", "Tafel slope"), f["b"] * 1000, 1, "mV/dec")
    vr = s.val("polR", s.L("Flächenwiderstand", "Area-specific resistance"), f["R"], 4, "Ω·cm²")
    vu = s.val("polUat", s.L("Spannung bei der Bezugsstromdichte", "Voltage at the reference current density"), res["U_at"], 3, "V")
    ve = s.val("polEffH", s.L("Spannungswirkungsgrad (Brennwert)", "Voltage efficiency (higher heating value)"), 100 * res["eff"]["hhv"], 1, "%")
    src = {"pmax": s.L("beim Leistungsmaximum", "at the power maximum"), "one": "", "max": s.L("bei der grössten gemessenen Stromdichte", "at the largest measured current density"),
           "input": ""}[res["at_src"]]
    s.r.append(s.L(f"Tafel-Steigung {vb}, Flächenwiderstand {vr}" + (f", Stofftransport $m$ = {_sci(f['m'], s.lang)}\\,V, $n$ = {num(f['n'], 2, s.lang)}\\,cm$^2$/A" if f.get("m") else "")
                   + f"; RMS-Abweichung {num(f['rmse'] * 1000, 1, s.lang)}\\,mV. Bei $i$ = {num(res['i_at'], 3, s.lang)}\\,A/cm$^2$ {src}: $U$ = {vu}, "
                   f"Spannungswirkungsgrad gegen den Brennwert {ve}.",
                   f"Tafel slope {vb}, area-specific resistance {vr}" + (f", mass transport $m$ = {_sci(f['m'], s.lang)}\\,V, $n$ = {num(f['n'], 2, s.lang)}\\,cm$^2$/A" if f.get("m") else "")
                   + f"; RMS deviation {num(f['rmse'] * 1000, 1, s.lang)}\\,mV. At $i$ = {num(res['i_at'], 3, s.lang)}\\,A/cm$^2$ {src}: $U$ = {vu}, "
                   f"voltage efficiency against the higher heating value {ve}.").replace("  ", " ").replace(" :", ":"))
    if res.get("i0"):
        vi = s.val("polI0", s.L("Scheinbarer Austauschstrom", "Apparent exchange current density"), res["i0"], 3, "A/cm²")
        s.r.append(s.L(f"Scheinbarer Austauschstrom aus dem Achsenabschnitt {vi}; er gilt nur, wenn der Tafel-Term die Aktivierung allein beschreibt.",
                       f"Apparent exchange current density from the intercept {vi}; it holds only if the Tafel term alone describes activation."))
    pw = res.get("power")
    if pw:
        s.fig(_draw(CH.fig_power, res, s.lang), "leistung", tx(s.L("Leistungsdichte", "Power density")) + "{parts}.",
              cites=["larminie2003"], width="0.6", **FP.power(res, s.lang, s.pid))
        _pts(s, "leistung-daten", ("i_A_cm2", "P_W_cm2"), (cu.get("i") or [], cu.get("P") or []),
             "Leistungsdichte je Stromdichte", "Power density per current density",
             {"i_A_cm2": r"$i$ [A/cm$^2$]", "P_W_cm2": r"$P$ [W/cm$^2$]"})
        vp = s.val("polPmax", s.L("Grösste Leistungsdichte", "Maximum power density"), pw["P_max"], 3, "W/cm²")
        tail = s.L(" (am Ende der Messung: das Maximum liegt vielleicht höher)", " (at the end of the measurement: the maximum may lie higher)") if pw["at_end"] else ""
        s.r.append(s.L(f"Grösste Leistungsdichte {vp} bei {num(pw['i_Pmax'], 3, s.lang)}\\,A/cm$^2$ und {num(pw['U_Pmax'], 3, s.lang)}\\,V{tail}.",
                       f"Maximum power density {vp} at {num(pw['i_Pmax'], 3, s.lang)}\\,A/cm$^2$ and {num(pw['U_Pmax'], 3, s.lang)}\\,V{tail}."))
