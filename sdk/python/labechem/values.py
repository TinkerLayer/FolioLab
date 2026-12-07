"""Report values of the electrochemistry tool: everything legend, label, result and table show, also as a single value,
with group, symbol, equation and the equation with numbers. Lifted from Werkstoffe (werk/valuecat.py) in 0.9.14."""
from __future__ import annotations

import math

from labsection import EQ_R2 as _R2
from labsection import Cat
from labsection import fit_eqn as _fit_eqn
from labsection import r2n as _r2n
from labsection import v4 as _v

MAX_ITEMS = 30                                   # single cycles

GROUPS = {
    "ec-datei": ("Messdatei und Eingaben", "Data file and inputs"),
    "ec-cv": ("Zyklovoltammogramm", "Cyclic voltammogram"),
    "ec-rs": ("Randles–Ševčík", "Randles–Ševčík"),
    "ec-rde": ("Rotierende Scheibenelektrode", "Rotating disk electrode"),
    "ec-eis": ("Ersatzschaltbild", "Equivalent circuit"),
    "ec-rc": ("RC-Glieder", "RC elements"),
    "ec-zyklen": ("Kapazität je Zyklus (erste 30)", "Capacity per cycle (first 30)"),
    "ec-fade": ("Kapazitätsverlust", "Capacity fade"),
    "ec-dqdv": ("dQ/dV-Peaks", "dQ/dV peaks"),
    "ec-cottrell": ("Cottrell", "Cottrell"),
    "ec-polar": ("Polarisationskurve", "Polarisation curve"),
    "ec-ocp": ("Ruhepotential", "Open-circuit potential"),
}


_F, _RG = 96485.33212, 8.314462618


def _rde(c: Cat, res: dict, req: dict) -> None:
    """Rotating disk (0.9.16): Levich D and Koutecký–Levich i_k and B with their lines; currents in µA."""
    rde = res["rde"]
    c.use("ec-rde")
    c.add("nu", c.t("Kinematische Viskosität", "Kinematic viscosity"), rde["nu"], 4, "cm²/s", sym=r"\nu", kind="input")
    c.add("rdeN", c.t("Drehzahlen", "Rotation rates"), len(rde["rpm"]), 0, sym="N", kind="count")
    lv = rde.get("levich")
    if lv:
        C = float(req.get("C"))
        c.add("levD", c.t("D aus Levich", "D from Levich"), lv["D"], 3, "cm²/s", sym="D",
              eq=r"D = \left(\frac{s}{0.620\,nFA\,\nu^{-1/6}\,c}\right)^{3/2}",
              eqn=c.f(r"D = \left(\frac{#}{0.620 \cdot # \cdot 96485 \cdot # \cdot #^{-1/6} \cdot #}\right)^{3/2} = #",
                      (lv["slope"], 4), (res["n"], 0), (res["area"], 4), (rde["nu"], 4), (C / 1000, 4), (lv["D"], 3)))
        a6, b6 = lv["intercept"] * 1e6, lv["slope"] * 1e6
        ln = r"i_L = # + # \sqrt{\omega}"
        c.add("levS", c.t("Steigung i_L über √ω", "Slope i_L against √ω"), b6, 4, "µA/(rad/s)^0.5", sym="s", eq=r"i_L = a + s\,\sqrt{\omega}",
              eqn=_fit_eqn(c, ln, a6, b6, lv["n"], "s", b6))
        c.add("levA", c.t("Achsenabschnitt (Levich)", "Intercept (Levich)"), a6, 4, "µA", sym="a", eq=r"i_L = a + s\,\sqrt{\omega}",
              eqn=_fit_eqn(c, ln, a6, b6, lv["n"], "a", a6))
        c.add("levR2", "R² (Levich)", lv.get("r2"), 4, sym="R^2", eq=_R2,
              eqn=_r2n(c, [w ** 0.5 for w in lv["omega"]], [i * 1e6 for i in lv["iL"]], a6, b6, lv.get("r2")))
    kl = rde.get("kl")
    if kl:
        a, b = kl["intercept"] * 1e-6, kl["slope"] * 1e-6                # 1/A → 1/µA
        ln = r"1/i = # + # \,\omega^{-1/2}"
        c.add("klIk", c.t("Kinetischer Strom i_k", "Kinetic current i_k"), kl["i_k"] * 1e6, 4, "µA", sym="i_k", eq=r"i_k = 1/a",
              eqn=c.f(r"i_k = 1/# = #", _v(a), (kl["i_k"] * 1e6, 4)))
        c.add("klB", c.t("Levich-Faktor B", "Levich factor B"), kl["B"] * 1e6, 4, "µA·(rad/s)^0.5", sym="B", eq=r"B = 1/s",
              eqn=c.f(r"B = 1/# = #", _v(b), (kl["B"] * 1e6, 4)))
        c.add("klA", c.t("Achsenabschnitt 1/i_k", "Intercept 1/i_k"), a, 4, "1/µA", sym="a", eq=r"1/i = a + s\,\omega^{-1/2}",
              eqn=_fit_eqn(c, ln, a, b, kl["n"], "a", a))
        c.add("klS", c.t("Steigung 1/i über ω^-1/2", "Slope 1/i against ω^-1/2"), b, 4, "(rad/s)^0.5/µA", sym="s", eq=r"1/i = a + s\,\omega^{-1/2}",
              eqn=_fit_eqn(c, ln, a, b, kl["n"], "s", b))
        c.add("klR2", "R² (Koutecký–Levich)", kl.get("r2"), 4, sym="R^2", eq=_R2,
              eqn=_r2n(c, [w ** -0.5 for w in kl["omega"]], [1e-6 / i for i in kl["i"]], a, b, kl.get("r2")))
        if rde.get("E_kl") is not None:
            c.add("klE", c.t("Potential der Ströme i", "Potential of the currents i"), rde["E_kl"], 3, "V", sym="E", kind="input")


def _elektrochemie(c: Cat, res: dict, req: dict) -> None:
    from .report import _amp
    c.use("ec-datei")
    c.add("nRows", c.t("Zeilen der Messdatei", "Rows of the data file"), res["file"]["n"], 0, sym="N", kind="count")
    for k, de, en, nd, u, sym in (("area", "Elektrodenfläche", "Electrode area", 4, "cm²", "A"), ("n", "Zahl der Elektronen", "Number of electrons", 0, "", "n")):
        if res.get(k) is not None:
            c.add(k, c.t(de, en), res[k], nd, u, sym=sym, kind="input")
    if res.get("T") is not None:
        c.add("T", c.t("Temperatur", "Temperature"), res["T"] - 273.15, 1, "°C", sym="T", kind="input")
    mode = res["mode"]
    if mode == "cv":
        pk = res["peaks"]
        c.use("ec-cv")
        c.add("vertex", c.t("Umkehrpotential", "Vertex potential"), pk.get("vertex"), 3, "V", sym=r"E_{\lambda}", kind="measured")
        if res.get("v"):
            c.add("v", c.t("Vorschubgeschwindigkeit", "Scan rate"), res["v"] * 1e3, 2, "mV/s", sym="v",
                  kind="measured" if res.get("v_file") and req.get("v") in (None, "") else "input")
        for side, key in (("anodic", "a"), ("cathodic", "c")):
            p = pk.get(side)
            if not p:
                continue
            u, f = _amp(p["ip"], c.lang)
            sd = ("anodisch", "anodic") if key == "a" else ("kathodisch", "cathodic")
            c.say("Ep" + key, f"E_{{p{key}}}", kind="measured")
            c.say("ip" + key, f"i_{{p{key}}}", rf"i_{{p{key}}} = i(E_{{p{key}}}) - (a + b\,E_{{p{key}}})",
                  c.f(rf"i_{{p{key}}} = # - (# + # \cdot #) = #", (p["i"] * f, 4), (p["baseline"][1] * f, 4), (p["baseline"][0] * f, 4), (p["E"], 3), (p["ip"] * f, 4)))
            bl = c.f(r"i_{base} = # + # \cdot E", (p["baseline"][1] * f, 4), (p["baseline"][0] * f, 4))
            c.add(f"base{key}-b", c.t(f"Grundlinie {sd[0]}: Steigung", f"Baseline {sd[1]}: slope"), p["baseline"][0] * f, 4, f"{u}/V", sym="b",
                  eq=r"i_{base} = a + b\,E", eqn=bl + c.f(r",\quad b = #", (p["baseline"][0] * f, 4)))
            c.add(f"base{key}-a", c.t(f"Grundlinie {sd[0]}: Achsenabschnitt", f"Baseline {sd[1]}: intercept"), p["baseline"][1] * f, 4, u, sym="a",
                  eq=r"i_{base} = a + b\,E", eqn=bl + c.f(r",\quad a = #", (p["baseline"][1] * f, 4)))
        if pk.get("dEp") is not None:
            c.say("dEp", r"\Delta E_p", r"\Delta E_p = E_{pa} - E_{pc}", c.f(r"\Delta E_p = # - # = # \,\mathrm{mV}", (pk["Epa"], 3), (pk["Epc"], 3), (pk["dEp"] * 1e3, 0)))
            c.say("Ehalf", "E_{1/2}", r"E_{1/2} = (E_{pa} + E_{pc})/2", c.f(r"E_{1/2} = (# + #)/2 = #", (pk["Epa"], 3), (pk["Epc"], 3), (pk["E_half"], 4)))
            c.add("dEpRev", c.t("ΔE_p reversibel erwartet", "ΔE_p expected if reversible"), pk["dEp_rev"] * 1e3, 1, "mV", sym=r"\Delta E_{p,rev}",
                  eq=r"\Delta E_{p,rev} = 2.218\,RT/(nF)", eqn=c.f(r"\Delta E_{p,rev} = 2.218 \cdot 8.314 \cdot #/(# \cdot 96485) = # \,\mathrm{mV}", (res["T"], 2), (res["n"], 0), (pk["dEp_rev"] * 1e3, 1)))
            c.add("ratio", c.t("Verhältnis der Peakströme", "Ratio of the peak currents"), pk.get("ratio"), 3, sym=r"|i_{pc}/i_{pa}|",
                  eq=r"|i_{pc}/i_{pa}|", eqn=c.f(r"|#/#| = #", (pk["ipc"] * 1e6, 4), (pk["ipa"] * 1e6, 4), (pk.get("ratio"), 3)))
        d = res.get("D_peak")
        if d:
            c.add("Dpeak", c.t("Diffusionskoeffizient aus i_pa", "Diffusion coefficient from i_pa"), d["D"], 3, "cm²/s", sym="D",
                  eq=r"D = \left(\frac{i_{pa}}{0.4463\,nFAc}\right)^2 \frac{RT}{nFv}",
                  eqn=c.f(r"D = \left(\frac{#}{0.4463 \cdot # \cdot 96485 \cdot # \cdot #}\right)^2 \frac{8.314 \cdot #}{# \cdot 96485 \cdot #} = #",
                          (d["ip"], 4), (res["n"], 0), (res["area"], 4), (d["C"] / 1000, 4), (res["T"], 2), (res["n"], 0), (res["v"], 4), (d["D"], 3)))
            c.add("C", c.t("Konzentration", "Concentration"), d["C"], 4, "mol/L", sym="c", kind="input")
        rs = res.get("rs")
        if rs:
            c.use("ec-rs")
            c.add("rsD", c.t("D aus Randles–Ševčík", "D from Randles–Ševčík"), rs["D"], 3, "cm²/s", sym="D",
                  eq=r"D = \left(\frac{s}{0.4463\,nFAc}\right)^2 \frac{RT}{nF}",
                  eqn=c.f(r"D = \left(\frac{#}{0.4463 \cdot # \cdot 96485 \cdot # \cdot #}\right)^2 \frac{8.314 \cdot #}{# \cdot 96485} = #",
                          (rs["slope"], 4), (res["n"], 0), (res["area"], 4), (float(req.get("C")) / 1000, 4), (res["T"], 2), (res["n"], 0), (rs["D"], 3)))
            a6, b6 = rs["intercept"] * 1e6, rs["slope"] * 1e6
            ln = r"i_p = # + # \sqrt v"
            c.add("rsS", c.t("Steigung i_p über √v", "Slope i_p against √v"), b6, 4, "µA/(V/s)^0.5", sym="s", eq=r"i_p = a + s\,\sqrt v",
                  eqn=_fit_eqn(c, ln, a6, b6, rs["n"], "s", b6))
            c.add("rsA", c.t("Achsenabschnitt", "Intercept"), a6, 4, "µA", sym="a", eq=r"i_p = a + s\,\sqrt v",
                  eqn=_fit_eqn(c, ln, a6, b6, rs["n"], "a", a6))
            c.add("rsR2", "R² (Randles–Ševčík)", rs.get("r2"), 4, sym="R^2", eq=_R2,
                  eqn=_r2n(c, [v ** 0.5 for v in rs["v"]], [i * 1e6 for i in rs["ip"]], a6, b6, rs.get("r2")))
            c.add("rsN", c.t("Vorschubgeschwindigkeiten", "Scan rates"), rs["n"], 0, sym="N", kind="count")
            if rs.get("s_D") is not None:
                c.add("rsSD", c.t("Standardfehler von D", "Standard error of D"), rs["s_D"], 3, "cm²/s", sym="s_D", eq=r"s_D = 2D\,s_s/|s|",
                      eqn=c.f(r"s_D = 2 \cdot # \cdot #/|#| = #", (rs["D"], 3), _v(rs["s_slope"] * 1e6), _v(b6), (rs["s_D"], 3)))
        if res.get("rde"):
            _rde(c, res, req)
    elif mode == "eis":
        c.use("ec-eis")
        c.add("nF", c.t("Frequenzen im Ausgleich", "Frequencies in the fit"), res["n_points"], 0, sym="N", kind="count")
        if res.get("chi2_red"):
            c.add("chi2", c.t("χ² je Freiheitsgrad", "χ² per degree of freedom"), res["chi2_red"], 4, sym=r"\chi^2_{red}",
                  eq=r"\chi^2_{red} = \frac{1}{N_{dof}} \sum_i \frac{|Z_i - \hat Z_i|^2}{|Z_i|^2}",
                  eqn=c.f(r"\chi^2_{red} = \frac{#}{#} = #", _v(res["chi2"]), (round(res["chi2"] / res["chi2_red"]), 0), _v(res["chi2_red"])))
        c.add("resMax", c.t("Grösste relative Abweichung", "Largest relative deviation"), 100 * res["rel_res_max"], 2, "%", sym=r"\delta_{max}",
              eq=r"\delta_{max} = 100\,\max_i |Z_i - \hat Z_i|/|Z_i|",
              eqn=c.f(r"\delta_{max} = 100\,\max_{i \le #} |Z_i - \hat Z_i|/|Z_i| = # \,\%", (res["n_points"], 0), _v(100 * res["rel_res_max"])))
        unit = {"R": "Ω", "C": "F", "Q": "F·s^(α−1)", "W": "Ω·s^-0.5", "L": "H"}
        for n in res["names"]:
            kind = "alpha" if n.endswith("_alpha") else n[0]
            base = n[:-6] if kind == "alpha" else n
            sym = (r"\alpha_{" + base + "}") if kind == "alpha" else (base[0] + "_{" + base[1:] + "}" if len(base) > 1 else base)
            am = sym + r" = \arg\min \sum_{i} |Z_i - \hat Z_i|^2/|Z_i|^2"
            c.add(f"p-{n}", c.t(f"Parameter {n}", f"Parameter {n}"), res["params"][n], 4, "" if kind == "alpha" else unit.get(kind, ""), sym=sym,
                  eq=am, eqn=c.f(sym + r" = \arg\min \sum_{i \le #} |Z_i - \hat Z_i|^2/|Z_i|^2 = #", (res["n_points"], 0), _v(res["params"][n])))
            se = (res.get("stderr") or {}).get(n)
            if se is not None:                   # Ausgleich in q = ln p (α: q = logit α), zurück mit der Delta-Methode
                x = res["params"][n]
                g = x * (1 - x) if kind == "alpha" else x
                lhs = r"s_{" + sym + "}"
                sq = lhs + (r" = " + sym + r"(1-" + sym + r")\,s_q,\ q = \mathrm{logit}\," + sym if kind == "alpha" else r" = " + sym + r"\,s_q,\ q = \ln " + sym)
                c.add(f"se-{n}", c.t(f"Standardfehler {n}", f"Standard error {n}"), se, 4, "" if kind == "alpha" else unit.get(kind, ""), sym=lhs,
                      eq=sq, eqn=c.f(lhs + r" = # \cdot # = #", _v(g), _v(se / g if g else 0), _v(se)))
        c.use("ec-rc")
        for d in res["derived"]:
            r = d["R"]
            c.say(f"Rct-{r}", r"R_{ct}", kind="measured")
            if d["kind"] == "Q":
                c.add(f"C-{r}", c.t(f"Kapazität des CPE {d['el']}", f"Capacitance of the CPE {d['el']}"), d["C"], 4, "F", sym="C",
                      eq=r"C = Q^{1/\alpha} R^{(1-\alpha)/\alpha}",
                      eqn=c.f(r"C = #^{1/#} \cdot #^{(1-#)/#} = #", (d["Q"], 4), (d["alpha"], 3), (d["Rct"], 2), (d["alpha"], 3), (d["alpha"], 3), (d["C"], 4)))
            else:
                c.add(f"C-{r}", c.t(f"Kapazität {d['el']}", f"Capacitance {d['el']}"), d["C"], 4, "F", sym="C")
            c.add(f"Ca-{r}", c.t(f"Flächenkapazität ({d['el']})", f"Areal capacitance ({d['el']})"), d["C_area"] * 1e6, 3, "µF/cm²", sym="C/A",
                  eq="C/A", eqn=c.f(r"# / # = # \,\mathrm{\mu F/cm^2}", (d["C"], 4), (res["area"], 4), (d["C_area"] * 1e6, 3)))
            c.add(f"fp-{r}", c.t(f"Scheitelfrequenz ({r})", f"Apex frequency ({r})"), d["f_peak"], 2, "Hz", sym="f_{max}",
                  eq=r"f_{max} = \frac{1}{2\pi R C}", eqn=c.f(r"f_{max} = \frac{1}{2\pi \cdot # \cdot #} = #", (d["Rct"], 2), (d["C"], 4), (d["f_peak"], 2)))
            c.add(f"i0-{r}", c.t(f"Austauschstrom ({r})", f"Exchange current ({r})"), d["i0"], 4, "A", sym="i_0",
                  eq=r"i_0 = \frac{RT}{nF R_{ct}}", eqn=c.f(r"i_0 = \frac{8.314 \cdot #}{# \cdot 96485 \cdot #} = #", (res["T"], 2), (res["n"], 0), (d["Rct"], 2), (d["i0"], 4)))
            c.add(f"j0-{r}", c.t(f"Austauschstromdichte ({r})", f"Exchange current density ({r})"), d["j0"], 4, "A/cm²", sym="j_0",
                  eq=r"j_0 = i_0/A", eqn=c.f(r"j_0 = #/# = #", (d["i0"], 4), (res["area"], 4), (d["j0"], 4)))
    elif mode == "zyklen":
        spec = bool(res.get("mass"))
        key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
        c.use("ec-zyklen")
        c.add("nCyc", c.t("Zahl der Zyklen", "Number of cycles"), res["n_cycles"], 0, sym="N", kind="count")
        if spec:
            c.add("mass", c.t("Aktivmasse", "Active mass"), res["mass"], 3, "mg", sym="m", kind="input")
        def q_eqn(sym, r, part):
            """Kapazität als Integral des Stroms über den Halbzyklus; je Masse durch m geteilt."""
            if spec:
                return (sym + r" = \frac{1}{m}\int |I|\,dt",
                        c.f(sym + r" = \frac{#}{#} = #", _v(r["Q_" + part]), _v(res["mass"] / 1000), _v(r["q_" + part])))
            return sym + r" = \int |I|\,dt", c.f(sym + r" = \int_{" + part + r"} |I|\,dt = #", _v(r["Q_" + part]))

        if res["cycles"]:
            c.say("Qdis1", f"{key}_{{dis,1}}", *q_eqn(f"{key}_{{dis,1}}", res["cycles"][0], "dis"))
        for r in res["cycles"][:MAX_ITEMS]:
            k = r["cycle"]
            c.add(f"c{k}-ch", c.t(f"Zyklus {k}: Ladekapazität", f"Cycle {k}: charge capacity"), r[key + "_ch"], 3, unit, sym=f"{key}_{{ch,{k}}}",
                  **dict(zip(("eq", "eqn"), q_eqn(f"{key}_{{ch,{k}}}", r, "ch"))))
            c.add(f"c{k}-dis", c.t(f"Zyklus {k}: Entladekapazität", f"Cycle {k}: discharge capacity"), r[key + "_dis"], 3, unit, sym=f"{key}_{{dis,{k}}}",
                  **dict(zip(("eq", "eqn"), q_eqn(f"{key}_{{dis,{k}}}", r, "dis"))))
            if r.get("CE") is not None:
                c.add(f"c{k}-ce", c.t(f"Zyklus {k}: Coulomb-Effizienz", f"Cycle {k}: coulombic efficiency"), 100 * r["CE"], 3, "%", sym=f"CE_{{{k}}}",
                      eq=r"CE = Q_{dis}/Q_{ch}", eqn=c.f(r"CE = #/# = # \,\%", (r["Q_dis"], 3), (r["Q_ch"], 3), (100 * r["CE"], 3)))
            if r.get("EE") is not None:
                c.add(f"c{k}-ee", c.t(f"Zyklus {k}: Energieeffizienz", f"Cycle {k}: energy efficiency"), 100 * r["EE"], 3, "%", sym=f"EE_{{{k}}}",
                      eq=r"EE = E_{dis}/E_{ch}", eqn=c.f(r"EE = #/# = # \,\%", (r["E_dis"], 5), (r["E_ch"], 5), (100 * r["EE"], 3)))
            if r.get("U_dis") is not None:
                c.add(f"c{k}-u", c.t(f"Zyklus {k}: mittlere Entladespannung", f"Cycle {k}: mean discharge voltage"), r["U_dis"], 4, "V", sym=f"U_{{dis,{k}}}",
                      eq=r"U_{dis} = E_{dis}/Q_{dis}", eqn=c.f(r"U_{dis} = \frac{1000 \cdot # \,\mathrm{Wh}}{# \,\mathrm{mAh}} = #", _v(r["E_dis"]), _v(r["Q_dis"]), (r["U_dis"], 4)))
        fd = res.get("fade")
        if fd:
            c.use("ec-fade")
            c.say("loss", r"\Delta Q", r"\Delta Q = -b/Q_{dis,1}", c.f(r"\Delta Q = -(#)/# = # \,\%", (fd["slope"], 4), (res["cycles"][0]["Q_dis"], 3), (fd["loss_pct_per_cycle"], 3)))
            full = [r for r in res["cycles"] if r["Q_dis"] > 0 and r["Q_ch"] > 0]
            c.say("ret", r"Q_{dis,n}/Q_{dis,1}", r"Q_{dis,n}/Q_{dis,1}",
                  c.f(r"100 \cdot #/# = # \,\%", _v(full[-1]["Q_dis"]), _v(full[0]["Q_dis"]), (100 * fd["retention_last"], 1)))
            ln = r"Q_{dis} = # + # \, k"
            c.add("slope", c.t("Steigung der Geraden", "Slope of the line"), fd["slope"], 4, "mAh", sym="b", eq=r"Q_{dis} = a + b\,k",
                  eqn=_fit_eqn(c, ln, fd["intercept"], fd["slope"], len(full), "b", fd["slope"]))
            c.add("icpt", c.t("Achsenabschnitt der Geraden", "Intercept of the line"), fd["intercept"], 3, "mAh", sym="a", eq=r"Q_{dis} = a + b\,k",
                  eqn=_fit_eqn(c, ln, fd["intercept"], fd["slope"], len(full), "a", fd["intercept"], 3))
            c.add("limit", c.t("Grenze des Lebensendes", "End-of-life limit"), 100 * fd["limit"], 1, "%", sym="L", kind="input")
            if fd.get("cycle_at_limit") is not None:
                c.add("eol", c.t("Zyklus an der Grenze", "Cycle at the limit"), fd["cycle_at_limit"], 1, sym="k_L",
                      eq=r"k_L = (L\,Q_{dis,1} - a)/b" if fd.get("extrapolated") else "",
                      eqn=c.f(r"k_L = (# \cdot # - #)/(#) = #", (fd["limit"], 3), (res["cycles"][0]["Q_dis"], 3), (fd["intercept"], 3), (fd["slope"], 4), (fd["cycle_at_limit"], 1)) if fd.get("extrapolated") else "",
                      kind="" if fd.get("extrapolated") else "measured")
        dq = res.get("dqdv") or {}
        if dq:
            c.use("ec-dqdv")
            c.add("dU", c.t("Spannungsraster", "Voltage grid"), res["dU"] * 1e3, 2, "mV", sym=r"\Delta U", kind="input")
            c.add("smooth", c.t("Glättung (Punkte)", "Smoothing (points)"), res["smooth"], 0, sym="w", kind="input")
            for kind, de, en in (("charge", "Laden", "charge"), ("discharge", "Entladen", "discharge")):
                for j, p in enumerate(((dq.get(kind) or {}).get("peaks") or [])[:10], 1):
                    c.add(f"{kind[:2]}{j}-U", c.t(f"{de}: Peak {j}, Spannung", f"{en.capitalize()}: peak {j}, voltage"), p["U"], 3, "V", sym=f"U_{{{j}}}", kind="measured")
                    c.add(f"{kind[:2]}{j}-h", c.t(f"{de}: Peak {j}, Höhe", f"{en.capitalize()}: peak {j}, height"), p["dQdV"], 1, "mAh/V", sym=r"dQ/dU",
                          kind="measured")
    elif mode == "polar":
        _ec_polar(c, res)
    elif mode == "ocp":
        _ec_ocp(c, res)
    elif mode == "ca":
        c.use("ec-cottrell")
        w0, w1 = res["window"]
        c.add("t0", c.t("Beginn des Zeitfensters", "Start of the time window"), w0, 4, "s", sym="t_0", kind="measured")
        c.add("t1", c.t("Ende des Zeitfensters", "End of the time window"), w1, 3, "s", sym="t_1", kind="measured")
        c.add("nFit", c.t("Punkte im Ausgleich", "Points in the fit"), res["n_fit"], 0, sym="N", kind="count")
        ct = res.get("cottrell")
        if ct:
            c.add("D", c.t("Diffusionskoeffizient", "Diffusion coefficient"), ct["D"], 3, "cm²/s", sym="D", eq=r"D = \pi\,\left(\frac{s}{nFAc}\right)^2",
                  eqn=c.f(r"D = \pi \left(\frac{#}{# \cdot 96485 \cdot # \cdot #}\right)^2 = #", (ct["slope"], 4), (res["n"], 0), (res["area"], 4), (ct["C"] / 1000, 4), (ct["D"], 3)))
            ln = r"|I| = # + # \, t^{-1/2}"
            c.add("slope", c.t("Steigung |I| über t^−1/2", "Slope |I| against t^−1/2"), ct["slope"], 4, "A·s^0.5", sym="s", eq=r"|I| = a + s\,t^{-1/2}",
                  eqn=_fit_eqn(c, ln, ct["intercept"], ct["slope"], ct["n"], "s", ct["slope"]))
            c.add("C", c.t("Konzentration", "Concentration"), ct["C"], 4, "mol/L", sym="c", kind="input")
            fp = res.get("fitpts") or {}
            c.add("r2", "R² (Cottrell)", ct.get("r2"), 4, sym="R^2", eq=_R2,
                  eqn=_r2n(c, fp.get("x", []), fp.get("y", []), ct["intercept"], ct["slope"], ct.get("r2")))


def _ec_ocp(c: Cat, res: dict) -> None:
    """Open-circuit potential (0.9.24): final value, drift, window, limit (as the OCP of the Korrosion tool)."""
    o = res["ocp"]
    c.use("ec-ocp")
    c.say("ocpE", "E_{OCP}", r"E_{OCP} = \frac{1}{n}\sum_{i} E_i",
          c.f(r"n = #,\quad E_{OCP} = \frac{1}{n}\sum_i E_i = #", (o["n"], 0), (o["E_end"] * 1e3, 1)), num=o["E_end"] * 1e3, unit="mV")
    c.say("ocpDrift", r"\dot E", r"E = a + b\,(t - t_0),\quad \dot E = 6\cdot 10^4\,b",
          c.f(r"E = # + #\,(t - t_0),\quad n = #,\quad \dot E = 6\cdot 10^4 \cdot # = #", _v(o["fit"]["a"]), _v(o["fit"]["b"]), (o["n"], 0),
              _v(o["fit"]["b"]), (o["drift"], 2)), num=o["drift"], unit="mV/min")
    c.add("ocpN", c.t("Punkte im Mittelungsfenster", "Points in the averaging window"), o["n"], 0, sym="n", kind="count")
    c.add("ocpWindow", c.t("Mittelungsfenster", "Averaging window"), o["window_s"], 0, "s", sym="t_w", kind="input")
    c.add("ocpT", c.t("Dauer der Aufzeichnung", "Length of the record"), o["t_total"], 0, "s", sym="t", kind="measured")
    c.add("ocpStart", c.t("Ruhepotential zu Beginn", "Open-circuit potential at the start"), o["E_start"] * 1e3, 1, "mV", sym="E_1", kind="measured")
    c.add("ocpMin", c.t("Kleinstes Potential", "Lowest potential"), o["E_min"] * 1e3, 1, "mV", sym="E_{min}", kind="measured")
    c.add("ocpMax", c.t("Grösstes Potential", "Highest potential"), o["E_max"] * 1e3, 1, "mV", sym="E_{max}", kind="measured")
    c.add("ocpLimit", c.t("Driftgrenze", "Drift limit"), o["drift_limit"], 1, "mV/min", sym=r"\dot E_{max}", kind="input")


def _ec_polar(c: Cat, res: dict) -> None:
    """Polarisationskurve (EC-10): Anpassung, Wasser-Spannungen, Bezugspunkt, Wirkungsgrad, Leistung."""
    c.use("ec-polar")
    f, w = res["fit"], res["water"]
    fc = res["device"] == "fuelcell"
    c.add("polN", c.t("Punkte mit i > 0", "Points with i > 0"), res["n_fit"], 0, sym="N", kind="count")
    c.add("polDH", c.t("Reaktionsenthalpie H₂ + ½ O₂ → H₂O(l)", "Reaction enthalpy H₂ + ½ O₂ → H₂O(l)"), w["dH"] / 1000, 2, "kJ/mol", sym=r"\Delta_rH", kind="literature")
    c.add("polDS", c.t("Reaktionsentropie", "Reaction entropy"), w["dS"], 3, "J/(mol·K)", sym=r"\Delta_rS",
          eq=r"\Delta_rS = S(\mathrm{H_2O}) - S(\mathrm{H_2}) - \frac{1}{2}\,S(\mathrm{O_2})",
          eqn=c.f(r"\Delta_rS = # - # - \frac{1}{2} \cdot # = #", (w["S"]["H2O"], 3), (w["S"]["H2"], 3), (w["S"]["O2"], 3), (w["dS"], 3))
          if w.get("S") else c.f(r"\Delta_rS = #", (w["dS"], 3)))
    c.add("polErev", c.t("Reversible Zellspannung", "Reversible cell voltage"), w["E_rev"], 4, "V", sym="E_{rev}",
          eq=r"E_{rev} = -\frac{\Delta_rH - T\,\Delta_rS}{2F}",
          eqn=c.f(r"E_{rev} = -\frac{# - # \cdot (#)}{2 \cdot 96485} = #", (w["dH"], 0), (res["T"], 2), (w["dS"], 3), (w["E_rev"], 4)))
    c.add("polEtn", c.t("Thermoneutrale Spannung", "Thermoneutral voltage"), w["E_tn"], 4, "V", sym="E_{tn}", eq=r"E_{tn} = -\frac{\Delta_rH}{2F}",
          eqn=c.f(r"E_{tn} = -\frac{#}{2 \cdot 96485} = #", (w["dH"], 0), (w["E_tn"], 4)))
    model = r"U = E_0 - b\lg i - R\,i - m\,e^{n i}" if fc else r"U = E_0 + b\lg i + R\,i"
    lsq = r"\min \sum_k (U_k - U(i_k))^2"
    c.add("polE0", c.t("Anpassungskonstante E₀", "Fit constant E₀"), f["E0"], 4, "V", sym="E_0", eq=model + r",\quad " + lsq, eqn=c.f("E_0 = #", (f["E0"], 4)))
    c.say("polB", "b", model + r",\quad " + lsq, c.f("b = #", (f["b"] * 1000, 1)), num=f["b"] * 1000, unit="mV/dec")
    c.say("polR", "R", model + r",\quad " + lsq, c.f("R = #", (f["R"], 4)), num=f["R"], unit="Ω·cm²")
    if f.get("m"):
        c.add("polM", c.t("Stofftransport: Vorfaktor m", "Mass transport: prefactor m"), f["m"], 3, "V", sym="m", eq=model + r",\quad " + lsq, eqn=c.f("m = #", _v(f["m"])))
        c.add("polNexp", c.t("Stofftransport: Exponent n", "Mass transport: exponent n"), f["n"], 3, "cm²/A", sym="n", eq=model + r",\quad " + lsq, eqn=c.f("n = #", (f["n"], 3)))
    c.add("polRmse", c.t("RMS-Abweichung der Anpassung", "RMS deviation of the fit"), f["rmse"] * 1000, 2, "mV", sym=r"s_U",
          eq=r"s_U = \sqrt{\frac{1}{N}\sum_k (U_k - U(i_k))^2}", eqn=c.f(r"s_U = \sqrt{\frac{#}{#}} = #", _v(f["sse"]), (res["n_fit"], 0), (f["rmse"] * 1000, 2)))
    if res["at_src"] == "input":
        c.add("polIat", c.t("Bezugsstromdichte", "Reference current density"), res["i_at"], 4, "A/cm²", sym="i_{ref}", kind="input")
    elif res["at_src"] == "pmax":
        c.add("polIat", c.t("Bezugsstromdichte (Leistungsmaximum)", "Reference current density (power maximum)"), res["i_at"], 4, "A/cm²", sym="i_{ref}",
              eq=r"i_{ref} = \arg\max_k\,U_k i_k", eqn=c.f(r"i_{ref} = \arg\max_k\,U_k i_k = #", (res["i_at"], 4)))
    else:
        c.add("polIat", c.t("Bezugsstromdichte", "Reference current density"), res["i_at"], 4, "A/cm²", sym="i_{ref}", kind="measured")
    c.say("polUat", "U(i_{ref})", r"U(i_{ref}) = U_k + \frac{U_{k+1} - U_k}{i_{k+1} - i_k}(i_{ref} - i_k)", c.f(r"U(i_{ref}) = #", (res["U_at"], 3)),
          num=res["U_at"], unit="V")
    eh = r"\eta_{HHV} = U/E_{tn}" if fc else r"\eta_{HHV} = E_{tn}/U"
    c.say("polEffH", r"\eta_{HHV}", eh, c.f(r"\eta_{HHV} = # / # = #", *(((res["U_at"], 3), (w["E_tn"], 4)) if fc else ((w["E_tn"], 4), (res["U_at"], 3))),
                                               (100 * res["eff"]["hhv"], 1)), num=100 * res["eff"]["hhv"], unit="%")
    c.add("polEffR", c.t("Spannungswirkungsgrad (reversibel)", "Voltage efficiency (reversible)"), 100 * res["eff"]["rev"], 1, "%", sym=r"\eta_{rev}",
          eq=r"\eta_{rev} = U/E_{rev}" if fc else r"\eta_{rev} = E_{rev}/U",
          eqn=c.f(r"\eta_{rev} = # / # = #", *(((res["U_at"], 3), (w["E_rev"], 4)) if fc else ((w["E_rev"], 4), (res["U_at"], 3))), (100 * res["eff"]["rev"], 1)))
    if res.get("i0"):
        c.say("polI0", "i_0", (r"\lg i_0 = (E_0 - E_{rev})/b" if fc else r"\lg i_0 = (E_{rev} - E_0)/b"),
              c.f(r"\lg i_0 = (# - #)/# = #", *(((f["E0"], 4), (w["E_rev"], 4)) if fc else ((w["E_rev"], 4), (f["E0"], 4))), (f["b"], 4), (math.log10(res["i0"]), 3)),
              num=res["i0"], unit="A/cm²")
    pw = res.get("power")
    if pw:
        c.say("polPmax", "P_{max}", r"P_{max} = \max_k\,U_k i_k", c.f(r"P_{max} = # \cdot # = #", (pw["U_Pmax"], 3), (pw["i_Pmax"], 4), (pw["P_max"], 4)),
              num=pw["P_max"], unit="W/cm²")
        c.add("polUP", c.t("Spannung beim Leistungsmaximum", "Voltage at the power maximum"), pw["U_Pmax"], 3, "V", sym="U(P_{max})", kind="measured")
