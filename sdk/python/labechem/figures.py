"""Report figures of the electrochemistry tool (matplotlib, Agg), lifted from Werkstoffe (werk/charts.py) in 0.9.14.
Each function takes the result of labechem.tool and draws the parts that ``show`` switches on (labcompose)."""
from __future__ import annotations

import math

import labstyle

labstyle.use_agg()
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

COLORS, MUTED = labstyle.COLORS, labstyle.MUTED
_fmt, _ax, _g = labstyle.fixed, labstyle.axes, labstyle.sig
_on, _extra, _put, _rows, _legend = labstyle.part_on, labstyle.part_extra, labstyle.put, labstyle.key_rows, labstyle.legend


def _de(lang):
    return lang == "de"


def _iscale(vals):
    """Faktor und Einheit für Ströme, so dass die grössten Werte zwischen 1 und 1000 liegen."""
    m = max((abs(float(v)) for v in vals if v is not None and math.isfinite(float(v))), default=0.0)
    for f, u in ((1.0, "A"), (1e3, "mA"), (1e6, "µA"), (1e9, "nA")):
        if m * f >= 1:
            return f, u
    return 1e9, "nA"


def _done(fig):
    """Layout, dann die Legenden unter die Achse: so auch im Bild, das der Bericht ohne Wahl speichert."""
    fig.tight_layout()
    labstyle.legends_below(fig)
    return fig


def _room(ax, top=0.0, bottom=0.0):
    """Platz für Beschriftungen an den Kennwerten innerhalb der Achse."""
    y0, y1 = ax.get_ylim()
    h = y1 - y0
    ax.set_ylim(y0 - bottom * h, y1 + top * h)


def _mark(ax, x, y, text, color, pid, show=None, below=None):
    """Kennwert an seinem Punkt: Raute und Beschriftung. Die Beschriftung zeigt zur Mitte der Achse hin, damit sie im Bild
    bleibt; ``below`` setzt sie unter den Punkt."""
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    right = (x - x0) / ((x1 - x0) or 1) > 0.55
    low = below if below is not None else (y - y0) / ((y1 - y0) or 1) > 0.6
    arts = ax.plot([x], [y], "D", color=color, ms=4.5, zorder=6)
    arts.append(ax.annotate(text, (x, y), xytext=(-7 if right else 7, -9 if low else 7), textcoords="offset points",
                            fontsize=7, color=color, ha="right" if right else "left", va="top" if low else "bottom", zorder=7,
                            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85)))
    return _put(arts, pid, show)


def fig_cv(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    E, I = np.asarray(res["curve"]["E"], float), np.asarray(res["curve"]["I"], float)
    f, u = _iscale(I)
    _put(ax.plot(E, I * f, color=COLORS[0], lw=1.0, label=("Zyklus " if de else "Cycle ") + str(res["cycle"]) if res.get("cycle") else
                 ("Messung" if de else "Measurement")), "kurve", show)
    _ax(ax, "E [V]", f"I [{u}]")
    pk = res.get("peaks") or {}
    _room(ax, 0.22, 0.22)
    for side, col, name, below in (("anodic", COLORS[1], "E_pa", False), ("cathodic", COLORS[2], "E_pc", True)):
        p = pk.get(side)
        if not p:
            continue
        b, a = p["baseline"]
        if _extra(show, "basis"):
            lo, hi = (min(E), p["E"]) if side == "anodic" else (p["E"], max(E))
            xs = np.linspace(lo, hi, 20)
            labstyle.layer(ax.plot(xs, (a + b * xs) * f, "--", color=col, lw=0.8, label=("Grundlinie " if de else "Baseline ") + name), "basis")
            labstyle.layer(ax.plot([p["E"], p["E"]], [(a + b * p["E"]) * f, p["i"] * f], ":", color=col, lw=0.9), "basis")
        _mark(ax, p["E"], p["i"] * f, f"{name} = {_fmt(p['E'], lang, 3)} V\ni_p = {_g(p['ip'] * f, lang)} {u}", col, "peaks", show, below=below)
    rows = [("k.dEp", f"ΔE_p = {_fmt(pk['dEp'] * 1e3, lang, 0)} mV" if pk.get("dEp") is not None else ""),
            ("k.Ehalf", f"E½ = {_fmt(pk['E_half'], lang, 3)} V" if pk.get("E_half") is not None else ""),
            ("k.ratio", f"|i_pc/i_pa| = {_fmt(pk['ratio'], lang, 2)}" if pk.get("ratio") is not None else ""),
            ("k.v", f"v = {_g(res['v'] * 1e3, lang)} mV/s" if res.get("v") else "")]
    _rows(ax, show, rows)
    _legend(ax, below=True)
    return _done(fig)


def fig_rs(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    rs = res["rs"]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x = np.sqrt(np.asarray(rs["v"], float))
    y = np.asarray(rs["ip"], float) * 1e6
    _put(ax.plot(x, y, "o", color=COLORS[0], ms=4.5, label="i_p" + (" (Eingabe)" if de else " (input)")), "punkte", show)
    xs = np.linspace(0, x.max() * 1.08, 20)
    _put(ax.plot(xs, (rs["intercept"] + rs["slope"] * xs) * 1e6, color=COLORS[1], lw=1.0,
                 label=("Gerade, D = " if de else "Line, D = ") + _g(rs["D"], lang) + " cm²/s"), "gerade", show)
    ax.set_xlim(left=0)
    _ax(ax, r"$\sqrt{v}$ [(V/s)$^{1/2}$]", r"$i_p$ [µA]")
    _rows(ax, show, [("k.r2", f"R² = {_fmt(rs['r2'], lang, 4)}" if rs.get("r2") is not None else ""),
                     ("k.s", ("Steigung = " if de else "Slope = ") + _g(rs["slope"] * 1e6, lang) + " µA/(V/s)^½")])
    _legend(ax, below=True)
    return _done(fig)


def fig_levich(res: dict, lang: str = "de", show=None, options=None):
    """Levich plot (0.9.16): limiting currents against ω^½ with the fitted line and D."""
    de = _de(lang)
    lv = res["rde"]["levich"]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x = np.sqrt(np.asarray(lv["omega"], float))
    f, u = _iscale(lv["iL"])
    y = np.asarray(lv["iL"], float) * f
    _put(ax.plot(x, y, "o", color=COLORS[0], ms=4.5, label="i_L" + (" (Eingabe)" if de else " (input)")), "punkte", show)
    xs = np.linspace(0, x.max() * 1.08, 20)
    _put(ax.plot(xs, (lv["intercept"] + lv["slope"] * xs) * f, color=COLORS[1], lw=1.0,
                 label=("Gerade, D = " if de else "Line, D = ") + _g(lv["D"], lang) + " cm²/s"), "gerade", show)
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=min(0.0, ax.get_ylim()[0]))
    _ax(ax, r"$\omega^{1/2}$ [(rad/s)$^{1/2}$]", rf"$i_L$ [{u}]")
    _rows(ax, show, [("k.r2", f"R² = {_fmt(lv['r2'], lang, 4)}" if lv.get("r2") is not None else ""),
                     ("k.s", ("Steigung = " if de else "Slope = ") + _g(lv["slope"] * f, lang) + f" {u}/(rad/s)^½"),
                     ("k.nu", f"ν = {_g(res['rde']['nu'], lang)} cm²/s")])
    _legend(ax, below=True)
    return _done(fig)


def fig_kl(res: dict, lang: str = "de", show=None, options=None):
    """Koutecký–Levich plot (0.9.16): 1/i against ω^−½; the intercept is 1/i_k, the slope 1/B."""
    de = _de(lang)
    kl = res["rde"]["kl"]
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x = np.asarray(kl["omega"], float) ** -0.5
    f, u = _iscale(kl["i"])                                               # i in u (e.g. µA), 1/i in 1/u
    y = 1.0 / (np.asarray(kl["i"], float) * f)
    _put(ax.plot(x, y, "o", color=COLORS[0], ms=4.5, label="1/i" + (" (Eingabe)" if de else " (input)")), "punkte", show)
    xs = np.linspace(0, x.max() * 1.08, 20)
    _put(ax.plot(xs, (kl["intercept"] + kl["slope"] * xs) / f, color=COLORS[1], lw=1.0,
                 label=("Gerade, i_k = " if de else "Line, i_k = ") + _g(kl["i_k"] * f, lang) + f" {u}"), "gerade", show)
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0, top=max(y.max(), (kl["intercept"] + kl["slope"] * xs[-1]) / f) * 1.25)
    _mark(ax, 0.0, kl["intercept"] / f, f"1/i_k = {_g(kl['intercept'] / f, lang)} 1/{u}", COLORS[1], "ik", show, below=False)
    _ax(ax, r"$\omega^{-1/2}$ [(rad/s)$^{-1/2}$]", rf"$1/i$ [1/{u}]")
    E = res["rde"].get("E_kl")
    _rows(ax, show, [("k.r2", f"R² = {_fmt(kl['r2'], lang, 4)}" if kl.get("r2") is not None else ""),
                     ("k.B", f"B = {_g(kl['B'] * f, lang)} {u}·(rad/s)^½"),
                     ("k.E", f"E = {_fmt(E, lang, 3)} V" if E is not None else "")])
    _legend(ax, below=True)
    return _done(fig)


def _eis_fine(res: dict):
    """Modell auf einem feinen Frequenzraster für die Linie (die Punkte der Messung bleiben die Punkte)."""
    from labcalc import eis as EI
    f = np.asarray(res["data"]["f"], float)
    ff = np.logspace(np.log10(f.min()), np.log10(f.max()), 240)[::-1]
    return ff, EI.impedance(res["circuit"], ff, res["params"])


def fig_nyquist(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 4.0))
    d = res["data"]
    zr, zi = np.asarray(d["Zre"], float), -np.asarray(d["Zim"], float)
    ff, Zf = _eis_fine(res)
    _put(ax.plot(zr, zi, "o", color=COLORS[0], ms=3.5, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(ax.plot(Zf.real, -Zf.imag, color=COLORS[1], lw=1.1, label=("Modell " if de else "Model ") + res["circuit"]), "modell", show)
    ax.set_aspect("equal", adjustable="datalim")
    _ax(ax, "Z' [Ω]", "−Z'' [Ω]")
    from labcalc import eis as EI
    for k, dv in enumerate(res.get("derived") or []):
        z = EI.impedance(res["circuit"], [dv["f_peak"]], res["params"])[0]
        _mark(ax, z.real, -z.imag, f"f = {_g(dv['f_peak'], lang)} Hz\nR = {_g(dv['Rct'], lang)} Ω", COLORS[2 + k % 4], "scheitel", show,
              below=False)
    rows = [(f"k.{n}", f"{n} = {_g(res['params'][n], lang)}") for n in res["names"]]
    rows.append(("k.chi", f"χ²_red = {_g(res['chi2_red'], lang)}" if res.get("chi2_red") is not None else ""))
    _rows(ax, show, rows)
    _legend(ax, below=True)
    return _done(fig)


def fig_bode(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(5.0, 4.4), sharex=True)
    d = res["data"]
    f = np.asarray(d["f"], float)
    Z = np.asarray(d["Zre"], float) + 1j * np.asarray(d["Zim"], float)
    ff, Zf = _eis_fine(res)
    _put(a1.plot(f, np.abs(Z), "o", color=COLORS[0], ms=3.5, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(a1.plot(ff, np.abs(Zf), color=COLORS[1], lw=1.1, label=("Modell " if de else "Model ") + res["circuit"]), "modell", show)
    _put(a2.plot(f, -np.degrees(np.angle(Z)), "o", color=COLORS[0], ms=3.5, mfc="none"), "punkte", show)
    _put(a2.plot(ff, -np.degrees(np.angle(Zf)), color=COLORS[1], lw=1.1), "modell", show)
    for ax in (a1, a2):
        ax.set_xscale("log")
    a1.set_yscale("log")
    from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter
    a1.yaxis.set_major_locator(LogLocator(subs=(1.0, 2.0, 5.0)))
    a1.yaxis.set_major_formatter(FuncFormatter(lambda v, _: _g(v, lang, 2)))
    a1.yaxis.set_minor_formatter(NullFormatter())
    _ax(a1, None, "|Z| [Ω]")
    a2.set_ylim(top=a2.get_ylim()[1] * 1.22)
    _ax(a2, "f [Hz]", "−φ [°]")
    for k, dv in enumerate(res.get("derived") or []):
        if _on(show, "scheitel"):
            _put(a2.axvline(dv["f_peak"], color=COLORS[2 + k % 4], lw=0.8, ls="--"), "scheitel", show)
            _put(a2.annotate(f"{_g(dv['f_peak'], lang)} Hz", (dv["f_peak"], a2.get_ylim()[1]), xytext=(3, -3), textcoords="offset points",
                             fontsize=7, color=COLORS[2 + k % 4], ha="left", va="top"), "scheitel", show)
    _legend(a1, below=True)
    return _done(fig)


def fig_zyklen(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    rows = res["cycles"]
    spec = bool(res.get("mass"))
    key, unit = ("q", "mAh/g") if spec else ("Q", "mAh")
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(5.2, 4.4), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
    k = np.array([r["cycle"] for r in rows], float)
    qd = np.array([r[key + "_dis"] for r in rows], float)
    qc = np.array([r[key + "_ch"] for r in rows], float)
    _put(a1.plot(k, qc, "s", color=COLORS[2], ms=3.5, mfc="none", label="Laden" if de else "Charge"), "laden", show)
    _put(a1.plot(k, qd, "o", color=COLORS[0], ms=4, label="Entladen" if de else "Discharge"), "entladen", show)
    fd = res.get("fade")
    if fd and qd[0] > 0:
        scale = qd[0] / rows[0]["Q_dis"] if rows[0]["Q_dis"] else 1.0
        _put(a1.plot(k, (fd["intercept"] + fd["slope"] * k) * scale, "--", color=COLORS[1], lw=0.9,
                     label=("Gerade: " if de else "Line: ") + _g(fd["loss_pct_per_cycle"], lang) + (" %/Zyklus" if de else " %/cycle")), "gerade", show)
        lim = fd["limit"] * qd[0]
        eol = ""
        if fd.get("cycle_at_limit") is not None:
            eol = (" bei Zyklus " if de else " at cycle ") + _fmt(fd["cycle_at_limit"], lang, 0) + (
                (" (extrapoliert)" if de else " (extrapolated)") if fd.get("extrapolated") else "")
        label = f"{_fmt(fd['limit'] * 100, lang, 0)} %" + eol
        if np.nanmin(qd) <= 1.1 * lim:                           # nahe an den Daten: als Linie
            _put(a1.axhline(lim, color=MUTED, lw=0.8, ls=":", label=label), "grenze", show)
        else:                                                    # weit darunter: die Linie würde die Daten zusammendrücken
            _put(a1.plot([], [], " ", label=label), "grenze", show)
    _ax(a1, None, f"{key} [{unit}]")
    ce = np.array([(r["CE"] or np.nan) * 100 for r in rows], float)
    _put(a2.plot(k, ce, "o-", color=COLORS[3], ms=3.5, lw=0.8, label="CE"), "ce", show)
    if any(r.get("EE") for r in rows):
        _put(a2.plot(k, [(r.get("EE") or np.nan) * 100 for r in rows], "^-", color=COLORS[4], ms=3.5, lw=0.8, label="EE"), "ee", show)
    _ax(a2, "Zyklus" if de else "Cycle", ("Effizienz [%]" if de else "Efficiency [%]"))
    from matplotlib.ticker import MaxNLocator
    a2.xaxis.set_major_locator(MaxNLocator(integer=True))
    _legend(a1, below=True)
    _legend(a2, below=True)
    return _done(fig)


def fig_dqdv(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    dq = res["dqdv"]
    for kind, col, sign, name in (("charge", COLORS[1], 1, "Laden" if de else "Charge"),
                                  ("discharge", COLORS[0], -1, "Entladen (negativ)" if de else "Discharge (negative)")):
        d = dq.get(kind)
        if not d:
            continue
        _put(ax.plot(d["U"], sign * np.asarray(d["dQdV"], float), color=col, lw=1.0, label=name), "kurven", show)
    ax.axhline(0, color=MUTED, lw=0.6)
    _ax(ax, "U [V]", "dQ/dU [mAh/V]")
    _room(ax, 0.15, 0.15)
    for kind, col, sign in (("charge", COLORS[1], 1), ("discharge", COLORS[0], -1)):
        for p in (dq.get(kind) or {}).get("peaks", [])[:4]:
            _mark(ax, p["U"], sign * p["dQdV"], f"{_fmt(p['U'], lang, 3)} V", col, "peaks", show, below=sign < 0)
    _legend(ax, below=True)
    return _done(fig)


def fig_cottrell(res: dict, lang: str = "de", show=None, options=None):
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    x, y = np.asarray(res["fitpts"]["x"], float), np.asarray(res["fitpts"]["y"], float)
    f, u = _iscale(y)
    _put(ax.plot(x, y * f, "o", color=COLORS[0], ms=3, mfc="none", label="|I| " + ("im Zeitfenster" if de else "in the time window")), "punkte", show)
    ct = res.get("cottrell")
    if ct:
        xs = np.linspace(0, x.max() * 1.05, 20)
        _put(ax.plot(xs, (ct["intercept"] + ct["slope"] * xs) * f, color=COLORS[1], lw=1.0,
                     label=("Gerade, D = " if de else "Line, D = ") + _g(ct["D"], lang) + " cm²/s"), "gerade", show)
        _rows(ax, show, [("k.r2", f"R² = {_fmt(ct['r2'], lang, 4)}" if ct.get("r2") is not None else "")])
    ax.set_xlim(left=0)
    _ax(ax, r"$t^{-1/2}$ [s$^{-1/2}$]", f"|I| [{u}]")
    _legend(ax, below=True)
    return _done(fig)


def fig_polar(res: dict, lang: str = "de", show=None, options=None):
    """Polarisationskurve U über i mit der angepassten Kurve und der Spannung bei der Bezugsstromdichte."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.2, 3.6))
    c = res["curve"]
    i, U = np.asarray(c["i"], float), np.asarray(c["U"], float)
    _put(ax.plot(i, U, "o", color=COLORS[0], ms=3, mfc="none", label="Messung" if de else "Measurement"), "punkte", show)
    _put(ax.plot(i, np.asarray(c["U_fit"], float), color=COLORS[1], lw=1.2,
                 label=("Anpassung nach Kim et al." if de else "Fit after Kim et al.") if res["device"] == "fuelcell"
                 else ("Anpassung Tafel + Widerstand" if de else "Fit Tafel + resistance")), "modell", show)
    w = res["water"]
    for k, v, ls in (("rev", w["E_rev"], "--"), ("tn", w["E_tn"], ":")):
        if _extra(show, "k." + k):
            labstyle.layer(ax.axhline(v, color=COLORS[3], lw=0.8, ls=ls,
                                      label=(f"E_rev = {_fmt(v, lang, 3)} V" if k == "rev" else f"E_tn = {_fmt(v, lang, 3)} V")), "k." + k)
    _ax(ax, "i [A/cm²]", "U [V]")
    _room(ax, 0.12, 0.12)
    below = True                                                   # unter der Kurve ist Platz: fällt (Zelle) oder steigt konkav (Elektrolyse)
    _mark(ax, res["i_at"], res["U_at"], f"U = {_fmt(res['U_at'], lang, 3)} V\ni = {_g(res['i_at'], lang)} A/cm²", COLORS[2], "bezug", show, below=below)
    f = res["fit"]
    rows = [("k.b", f"b = {_fmt(f['b'] * 1e3, lang, 1)} mV/dec"), ("k.R", f"R = {_g(f['R'], lang)} Ω·cm²"),
            ("k.eff", (f"η_HHV = {_fmt(100 * res['eff']['hhv'], lang, 1)} %"))]
    _rows(ax, show, rows)
    ax.set_xlim(left=0)
    _legend(ax, below=True)
    return _done(fig)


def fig_power(res: dict, lang: str = "de", show=None, options=None):
    """Leistungsdichte P = U·i über i mit dem Maximum."""
    de = _de(lang)
    fig, ax = plt.subplots(figsize=(5.0, 3.4))
    c = res["curve"]
    i, P = np.asarray(c["i"], float), np.asarray(c["P"], float)
    _put(ax.plot(i, P, "o-", color=COLORS[0], ms=2.5, lw=0.9, mfc="none", label="P = U·i"), "kurve", show)
    _ax(ax, "i [A/cm²]", "P [W/cm²]")
    _room(ax, 0.22, 0.0)
    pw = res["power"]
    _mark(ax, pw["i_Pmax"], pw["P_max"], f"P_max = {_fmt(pw['P_max'], lang, 3)} W/cm²\ni = {_g(pw['i_Pmax'], lang)} A/cm²", COLORS[2], "pmax", show, below=False)   # über dem Maximum liegt keine Kurve
    _rows(ax, show, [("k.u", f"U(P_max) = {_fmt(pw['U_Pmax'], lang, 3)} V")])
    ax.set_xlim(left=0)
    ax.set_ylim(bottom=0)
    _legend(ax, below=True)
    return _done(fig)

# ----------------------------------------------------------------------------- Ruhepotential (OCP), Bezugselektrode
# moved from werk/charts.py (0.9.24): the OCP mode of Elektrochemie and the Korrosion tool of Werkstoffe draw the same figure
INK = labstyle.INK

_REF_SHORT = {"she": "SHE", "sce": "SCE", "agcl_sat": "Ag|AgCl", "agcl_3m": "Ag|AgCl (3 M)", "agcl_35m": "Ag|AgCl (3,5 M)",
              "hgo_1m": "Hg|HgO", "mse_sat": "MSE", "cse": "CSE"}


def ref_short(ref: str | None, lang: str = "de") -> str:
    s = _REF_SHORT.get(ref or "", "")
    return s if _de(lang) else s.replace("3,5", "3.5")


def _pot_scale(ref, options, lang: str):
    """Verschiebung der Potentiale und Achsenname nach der Option ``skala`` (mess | sce | she); ``{u}`` steht für die Einheit."""
    from labcalc import polarisation as PZ
    sk = (options or {}).get("skala") or "mess"
    r = PZ.references().get(ref or "")
    if sk == "mess" or r is None:
        name = ref_short(ref, lang)
        return 0.0, (f"E vs. {name} [{{u}}]" if name else "E [{u}]")
    shift = float(r["E_vs_SHE"]) - (PZ.SCE_VS_SHE if sk == "sce" else 0.0)
    return shift, ("E vs. SCE [{u}]" if sk == "sce" else "E vs. SHE [{u}]")


_SHAPE = {"ennobling": ("steigt (Deckschichtbildung)", "rises (film growth)"), "activating": ("fällt (Aktivierung)", "falls (activation)"),
          "peak": ("durchläuft ein Maximum", "passes a maximum"), "flat": ("bleibt flach", "stays flat")}


def fig_ocp(ocp: dict, lang: str = "de", show=None, options=None):
    """Ruhepotential über der Zeit mit dem Mittelungsfenster und dem Endwert; nach Wahl Driftgerade, Driftgrenze,
    Gerätewert, Extremwert und das E_corr der Polarisation."""
    de = _de(lang)
    opt = options or {}
    tmin = opt.get("zeit") == "min"
    tf = 1 / 60 if tmin else 1.0
    dE, elab = _pot_scale(ocp.get("ref"), opt, lang)
    fig, ax = plt.subplots(figsize=(5.4, 3.4))
    t = np.asarray(ocp["curve"]["t"], float) * tf
    E = (np.asarray(ocp["curve"]["E"], float) + dE) * 1e3
    ax.plot(t, E, color=COLORS[0], lw=1.0, label=("Messung" if de else "Measured"))
    t0 = float(ocp.get("t0", t[-1] / tf - ocp["window_s"])) * tf
    t1 = float(t[-1])
    Eend = (ocp["E_end"] + dE) * 1e3
    if _on(show, "fenster"):
        _put(ax.axvspan(t0, t1, color=COLORS[3], alpha=0.12, lw=0,
                        label=(f"Fenster {_g(ocp['window_s'], lang)} s" if de else f"window {_g(ocp['window_s'], lang)} s")), "fenster", show)
    if _on(show, "endwert"):
        _put(ax.axhline(Eend, color=INK, lw=0.9, ls="--", label=f"E_OCP = {_fmt(Eend, lang, 1)} mV"), "endwert", show)
        if _extra(show, "endwert.wert"):
            labstyle.layer(ax.text(0.02, Eend, f"E_OCP = {_fmt(Eend, lang, 1)} mV", transform=ax.get_yaxis_transform(),
                                   fontsize=6.5, va="bottom", ha="left", color=INK), "endwert.wert")
    tt = np.array([t0, t1])
    if _extra(show, "gerade"):
        labstyle.layer(ax.plot(tt, (ocp["fit"]["a"] + dE + ocp["fit"]["b"] * (tt - t0) / tf) * 1e3, color=COLORS[1], lw=1.0,
                               label=(f"Drift {_fmt(ocp['drift'], lang, 2)} mV/min" if de else f"drift {_fmt(ocp['drift'], lang, 2)} mV/min")), "gerade")
    lim = float(ocp.get("drift_limit") or 1.0)
    if _extra(show, "grenze"):
        slope = lim / 60.0 / tf                                   # mV je Zeiteinheit der Achse
        labstyle.layer(ax.fill_between(tt, Eend - slope * (tt - t1), Eend + slope * (tt - t1), color=COLORS[5], alpha=0.15, lw=0,
                                       label=(f"Driftgrenze ±{_g(lim, lang)} mV/min" if de else f"drift limit ±{_g(lim, lang)} mV/min")), "grenze")
    if ocp.get("E_device") is not None and _extra(show, "geraet"):
        labstyle.layer(ax.axhline((ocp["E_device"] + dE) * 1e3, color=COLORS[2], lw=0.9, ls=":",
                                  label=(f"laut Gerät {_fmt((ocp['E_device'] + dE) * 1e3, lang, 1)} mV" if de
                                         else f"per instrument {_fmt((ocp['E_device'] + dE) * 1e3, lang, 1)} mV")), "geraet")
    if ocp.get("Ecorr_pdp") is not None and _extra(show, "ecorr"):
        labstyle.layer(ax.axhline((ocp["Ecorr_pdp"] + dE) * 1e3, color=COLORS[4], lw=0.9, ls="-.",
                                  label=(f"E_corr der Polarisation {_fmt((ocp['Ecorr_pdp'] + dE) * 1e3, lang, 1)} mV" if de
                                         else f"E_corr of the scan {_fmt((ocp['Ecorr_pdp'] + dE) * 1e3, lang, 1)} mV")), "ecorr")
    if _extra(show, "extrem") and len(E):
        k = int(np.argmax(E)) if (E.max() - Eend) >= (Eend - E.min()) else int(np.argmin(E))
        word = ("Maximum" if k == int(np.argmax(E)) else "Minimum")
        tu = "min" if tmin else "s"
        labstyle.layer(ax.plot([t[k]], [E[k]], "D", color=COLORS[4], ms=5, zorder=5,
                               label=f"{word} {_fmt(E[k], lang, 1)} mV " + ("bei" if de else "at") + f" t = {_g(t[k], lang)} {tu}"), "extrem")
    _ax(ax, "t [min]" if tmin else "t [s]", elab.format(u="mV"))
    shape = _SHAPE.get(ocp.get("shape") or "flat", _SHAPE["flat"])
    rows = [("k.drift", (f"Drift = {_fmt(ocp['drift'], lang, 2)} mV/min" if de else f"drift = {_fmt(ocp['drift'], lang, 2)} mV/min")),
            ("k.n", f"n = {ocp['n']}"),
            ("k.stabil", ((f"stabil (|Drift| ≤ {_g(lim, lang)} mV/min)" if de else f"stable (|drift| ≤ {_g(lim, lang)} mV/min)") if ocp.get("stable")
                          else (f"nicht stabil (Grenze {_g(lim, lang)} mV/min)" if de else f"not stable (limit {_g(lim, lang)} mV/min)"))),
            ("k.form", ("Verlauf " if de else "record ") + (shape[0] if de else shape[1])),
            ("k.dE", f"E_corr − E_OCP = {_fmt(ocp['dE_corr'] * 1e3, lang, 1)} mV" if ocp.get("dE_corr") is not None else ""),
            ("k.dauer", (f"Dauer {_g(ocp['t_total'], lang)} s" if de else f"length {_g(ocp['t_total'], lang)} s") if ocp.get("t_total") is not None else ""),
            ("k.spanne", (f"E = {_fmt((ocp['E_min'] + dE) * 1e3, lang, 1)} … {_fmt((ocp['E_max'] + dE) * 1e3, lang, 1)} mV")
             if ocp.get("E_min") is not None else "")]
    _rows(ax, show, rows)
    _legend(ax)
    fig.tight_layout()
    return fig
