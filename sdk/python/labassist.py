"""Hilfe beim Anlegen eigener Einträge: was aus den eingetragenen Werten folgt, wird berechnet.

    assist("material", {"E": {"v": 210, "u": "GPa"}, "nu": 0.3})
    -> {"derived": {"G": {"v": 80.77, "unit": "GPa", "formula": "G = E/(2(1+ν))", "ref": "gross2", ...}, ...},
        "conflicts": [...], "errors": {...}}

Regeln:
- Ein eingetragener Wert wird nie überschrieben. Berechnete Werte stehen getrennt, mit Formel und Quelle.
- Widerspricht ein eingetragener Wert dem, was aus anderen eingetragenen Werten folgt, wird das gemeldet.
- Es werden nur exakte Zusammenhänge und Definitionen gerechnet. Empirische Umrechnungen (etwa Härte in Festigkeit)
  gehören nicht hierher, weil sie nur für bestimmte Werkstoffe gelten.
"""
from __future__ import annotations

import datetime as dt
import math
import re

from labcalc import chem as C
from labcalc import expr as E
from labcalc import render as R
from labcalc import units as U
from labcalc.sources import REFS

N_A = 6.02214076e23                       # 1/mol, exakt nach SI (CODATA 2022)
MMHG_ATM = 760.0


class Rel:
    __slots__ = ("target", "needs", "fn", "text", "ref", "tol", "group", "unless", "not_shape")

    def __init__(self, target, needs, fn, text, ref=None, tol=0.02, group=None, unless=(), not_shape=()):
        self.target, self.needs, self.fn, self.text, self.ref, self.tol = target, tuple(needs), fn, text, ref, tol
        self.group = group or frozenset((target, *needs))
        self.unless = tuple(unless)          # the relation does not apply when one of these quantities is known
        self.not_shape = tuple(not_shape)    # ... or when the entry has one of these shapes (text field "shape")


def _f(key, unit, de, en, **kw):
    return {"key": key, "unit": unit, "de": de, "en": en, **kw}


# ------------------------------------------------------------------------------------ Felder je Typ
FIELDS = {
    "material": [
        _f("rho", "g/cm^3", "Dichte", "Density"), _f("E", "GPa", "Elastizitätsmodul", "Young's modulus"),
        _f("G", "GPa", "Schubmodul", "Shear modulus"), _f("K", "GPa", "Kompressionsmodul", "Bulk modulus"),
        _f("nu", "", "Querkontraktionszahl", "Poisson's ratio"),
        _f("Rp", "MPa", "Dehngrenze Rp0,2", "Yield strength (0.2 %)"), _f("Rm", "MPa", "Zugfestigkeit", "Tensile strength"),
        _f("A", "%", "Bruchdehnung", "Elongation at break"), _f("HV", "", "Vickershärte", "Vickers hardness"),
        _f("KIc", "MPa*m^0.5", "Bruchzähigkeit K_Ic", "Fracture toughness K_Ic"),
        _f("Tm", "°C", "Schmelztemperatur", "Melting temperature"), _f("Tg", "°C", "Glasübergang", "Glass transition"),
        _f("alpha", "µm/(m*K)", "Längenausdehnung", "Thermal expansion"),
        _f("lambda", "W/(m*K)", "Wärmeleitfähigkeit", "Thermal conductivity"),
        _f("cp", "J/(kg*K)", "Spez. Wärmekapazität", "Specific heat capacity"),
        _f("rho_el", "µOhm*cm", "Spez. Widerstand", "Electrical resistivity"),
        # unidirectional ply (1 = fibre direction); the same keys as `labcalc.materials.PROPS`
        _f("E1", "GPa", "E-Modul längs (E₁)", "Longitudinal modulus E₁", ply=True),
        _f("E2", "GPa", "E-Modul quer (E₂)", "Transverse modulus E₂", ply=True),
        _f("G12", "GPa", "Schubmodul (G₁₂)", "In-plane shear modulus G₁₂", ply=True),
        _f("nu12", "", "Querkontraktionszahl (ν₁₂)", "Major Poisson's ratio ν₁₂", ply=True),
        _f("Xt", "MPa", "Zugfestigkeit längs (X_t)", "Longitudinal tensile strength X_t", ply=True),
        _f("Xc", "MPa", "Druckfestigkeit längs (X_c)", "Longitudinal compressive strength X_c", ply=True),
        _f("Yt", "MPa", "Zugfestigkeit quer (Y_t)", "Transverse tensile strength Y_t", ply=True),
        _f("Yc", "MPa", "Druckfestigkeit quer (Y_c)", "Transverse compressive strength Y_c", ply=True),
        _f("S12", "MPa", "Schubfestigkeit (S₁₂)", "In-plane shear strength S₁₂", ply=True),
        _f("a_th", "mm^2/s", "Temperaturleitfähigkeit", "Thermal diffusivity", calc=True),
        _f("E_rho", "GPa*cm^3/g", "Spezifische Steifigkeit E/ρ", "Specific stiffness E/ρ", calc=True),
        _f("Rm_rho", "MPa*cm^3/g", "Spezifische Festigkeit Rm/ρ", "Specific strength Rm/ρ", calc=True),
        _f("Rp_Rm", "", "Streckgrenzenverhältnis Rp/Rm", "Yield ratio Rp/Rm", calc=True),
        _f("eps_f", "", "Wahre Bruchdehnung ln(1+A)", "True strain at break ln(1+A)", calc=True),
    ],
    "substance": [
        _f("M", "g/mol", "Molare Masse", "Molar mass"), _f("density", "g/cm^3", "Dichte", "Density"),
        _f("Vm", "cm^3/mol", "Molvolumen", "Molar volume", calc=True),
        _f("mp", "°C", "Schmelzpunkt", "Melting point"), _f("bp", "°C", "Siedepunkt", "Boiling point"),
        _f("flash", "°C", "Flammpunkt", "Flash point"), _f("nD", "", "Brechzahl", "Refractive index"),
        _f("logp", "", "lg Kow", "log Kow"), _f("pka", "", "pKa (25 °C)", "pKa (25 °C)"),
        _f("Ka", "", "Ka (25 °C)", "Ka (25 °C)"), _f("pkb", "", "pKb (25 °C)", "pKb (25 °C)"),
        _f("dfH", "kJ/mol", "Bildungsenthalpie", "Enthalpy of formation"),
        _f("dfG", "kJ/mol", "Freie Bildungsenthalpie", "Gibbs energy of formation"),
        _f("S0", "J/(mol*K)", "Standardentropie", "Standard entropy"),
        _f("Cp", "J/(mol*K)", "Molare Wärmekapazität", "Molar heat capacity"),
        _f("ant_A", "", "Antoine A (mmHg, °C)", "Antoine A (mmHg, °C)"),
        _f("ant_B", "", "Antoine B", "Antoine B"), _f("ant_C", "", "Antoine C", "Antoine C"),
    ],
    "constant": [
        _f("value", "", "Wert", "Value"), _f("u", "", "Standardunsicherheit", "Standard uncertainty"),
        _f("ur", "", "Relative Unsicherheit", "Relative uncertainty", calc=True),
    ],
    "unit": [
        _f("factor", "", "Faktor zur Basiseinheit", "Factor to the base unit"),
    ],
    "device": [
        _f("res", "", "Auflösung (Ziffernschritt)", "Resolution (digit step)"),
        _f("mpe", "", "Fehlergrenze ±", "Maximum permissible error ±"),
        _f("rel_pct", "%", "Fehlergrenze in % vom Messwert", "Error limit in % of reading"),
        _f("U_cal", "", "Erweiterte Unsicherheit U (Kalibrierschein)", "Expanded uncertainty U (certificate)"),
        _f("k_cal", "", "Erweiterungsfaktor k", "Coverage factor k"),
        _f("cap", "", "Messbereich bis", "Range up to"),
        _f("u_res", "", "u aus Auflösung", "u from resolution", calc=True),
        _f("u_mpe", "", "u aus Fehlergrenze", "u from error limit", calc=True),
        _f("u_cal", "", "u aus Kalibrierschein", "u from certificate", calc=True),
        _f("u_c", "", "Kombinierte Standardunsicherheit", "Combined standard uncertainty", calc=True),
    ],
    "phase": [
        _f("a", "nm", "Gitterkonstante a", "Lattice parameter a"), _f("b", "nm", "Gitterkonstante b", "Lattice parameter b"),
        _f("c", "nm", "Gitterkonstante c", "Lattice parameter c"), _f("alpha", "°", "Winkel α", "Angle α"),
        _f("beta", "°", "Winkel β", "Angle β"), _f("gamma", "°", "Winkel γ", "Angle γ"),
        _f("Z", "", "Formeleinheiten je Zelle Z", "Formula units per cell Z"), _f("M", "g/mol", "Molare Masse", "Molar mass"),
        _f("V", "nm^3", "Zellvolumen", "Cell volume", calc=True),
        _f("rho_x", "g/cm^3", "Röntgendichte", "X-ray density", calc=True),
    ],
    "irband": [
        _f("nu", "cm^-1", "Wellenzahl", "Wavenumber"), _f("lam", "µm", "Wellenlänge", "Wavelength"),
        _f("low", "cm^-1", "Bereich von", "Range from"), _f("high", "cm^-1", "Bereich bis", "Range to"),
        _f("width", "cm^-1", "Breite des Bereichs", "Width of the range", calc=True),
    ],
    "specimen": [
        _f("d0", "mm", "Durchmesser d₀", "Diameter d₀"), _f("a0", "mm", "Dicke a₀", "Thickness a₀"),
        _f("b0", "mm", "Breite b₀", "Width b₀"), _f("t0", "mm", "Wanddicke t₀ (Rohr)", "Wall thickness t₀ (tube)"),
        _f("S0", "mm^2", "Querschnitt S₀", "Cross-section S₀"),
        _f("L0", "mm", "Anfangsmesslänge L₀", "Original gauge length L₀"),
        _f("L0_prop", "mm", "Proportionale Messlänge 5,65√S₀", "Proportional gauge length 5.65√S₀", calc=True),
    ],
    "equation": [],
    # own corrosion class (EC-13): signature windows of one class in one electrolyte, as in `labcalc.polarisation`.
    # Potentials on the scale of the text field "ref" (converted to SCE when the class is used); slopes in mV per decade.
    "corrclass": [
        _f("Ecorr_lo", "V", "E_corr von", "E_corr from"), _f("Ecorr_hi", "V", "E_corr bis", "E_corr to"),
        _f("ipass_lo", "µA/cm^2", "i_pass von", "i_pass from"), _f("ipass_hi", "µA/cm^2", "i_pass bis", "i_pass to"),
        _f("Eb_lo", "V", "E_b von", "E_b from"), _f("Eb_hi", "V", "E_b bis", "E_b to"),
        _f("icorr_lo", "µA/cm^2", "i_corr von", "i_corr from"), _f("icorr_hi", "µA/cm^2", "i_corr bis", "i_corr to"),
        _f("ba_lo", "mV", "β_a von (mV/Dekade)", "β_a from (mV/decade)"), _f("ba_hi", "mV", "β_a bis (mV/Dekade)", "β_a to (mV/decade)"),
        _f("bc_lo", "mV", "β_c von (mV/Dekade)", "β_c from (mV/decade)"), _f("bc_hi", "mV", "β_c bis (mV/Dekade)", "β_c to (mV/decade)"),
    ],
}


def _tube_area(d, t):
    """Cross-section of a tube: pi/4 (D^2 - (D-2t)^2) = pi t (D - t). D outer diameter, t wall thickness (0 < t <= D/2)."""
    if d <= 0 or t <= 0 or 2 * t > d:
        raise ValueError("Wanddicke")
    return math.pi * t * (d - t)


def _rad(d):
    return math.radians(d)


def _cell_volume(a, b, c, al, be, ga):
    ca, cb, cg = math.cos(_rad(al)), math.cos(_rad(be)), math.cos(_rad(ga))
    return a * b * c * math.sqrt(1 - ca * ca - cb * cb - cg * cg + 2 * ca * cb * cg)


def _pkw25():
    from labcalc import acidbase as AB
    return AB.pkw(25.0)


_ELASTIC = frozenset(("E", "G", "K", "nu"))
RELATIONS = {
    "material": [
        Rel("G", ("E", "nu"), lambda E_, n: E_ / (2 * (1 + n)), "G = E/(2(1+ν))", "gross2", group=_ELASTIC),
        Rel("K", ("E", "nu"), lambda E_, n: E_ / (3 * (1 - 2 * n)), "K = E/(3(1−2ν))", "gross2", group=_ELASTIC),
        Rel("E", ("G", "nu"), lambda G, n: 2 * G * (1 + n), "E = 2G(1+ν)", "gross2", group=_ELASTIC),
        Rel("nu", ("E", "G"), lambda E_, G: E_ / (2 * G) - 1, "ν = E/(2G) − 1", "gross2", group=_ELASTIC),
        Rel("E", ("K", "nu"), lambda K, n: 3 * K * (1 - 2 * n), "E = 3K(1−2ν)", "gross2", group=_ELASTIC),
        Rel("nu", ("E", "K"), lambda E_, K: (1 - E_ / (3 * K)) / 2, "ν = (1 − E/(3K))/2", "gross2", group=_ELASTIC),
        Rel("E", ("G", "K"), lambda G, K: 9 * K * G / (3 * K + G), "E = 9KG/(3K+G)", "gross2", group=_ELASTIC),
        Rel("a_th", ("lambda", "rho", "cp"), lambda l, r, c: l / (r * 1000 * c) * 1e6, "a = λ/(ρ·c)", "bergman"),
        Rel("E_rho", ("E", "rho"), lambda E_, r: E_ / r, "E/ρ", "ashby"),
        Rel("Rm_rho", ("Rm", "rho"), lambda m, r: m / r, "Rm/ρ", "ashby"),
        Rel("Rp_Rm", ("Rp", "Rm"), lambda p, m: p / m, "Rp/Rm"),
        Rel("eps_f", ("A",), lambda A: math.log(1 + A / 100), "ε = ln(1 + A)", "callister"),
    ],
    "substance": [
        Rel("Vm", ("M", "density"), lambda M, r: M / r, "Vm = M/ρ", "atkins"),
        Rel("Ka", ("pka",), lambda p: 10 ** (-p), "Ka = 10^(−pKa)", "harris", group=frozenset(("pka", "Ka"))),
        Rel("pka", ("Ka",), lambda k: -math.log10(k), "pKa = −lg Ka", "harris", group=frozenset(("pka", "Ka"))),
        Rel("pkb", ("pka",), lambda p: _pkw25() - p, "pKb = pKw − pKa (25 °C)", "harris", tol=0.03,
            group=frozenset(("pka", "pkb"))),
        Rel("pka", ("pkb",), lambda p: _pkw25() - p, "pKa = pKw − pKb (25 °C)", "harris", tol=0.03,
            group=frozenset(("pka", "pkb"))),
        Rel("bp", ("ant_A", "ant_B", "ant_C"), lambda A, B, K: B / (A - math.log10(MMHG_ATM)) - K,
            "T = B/(A − lg 760) − C", None, tol=0.05),
    ],
    "constant": [
        Rel("ur", ("value", "u"), lambda v, u: abs(u / v), "u_r = u/|x|"),
    ],
    "device": [
        Rel("u_res", ("res",), lambda d: d / (2 * math.sqrt(3)), "u = d/(2√3)", "quam2012"),
        Rel("u_mpe", ("mpe",), lambda a: a / math.sqrt(3), "u = a/√3", "quam2012"),
        Rel("u_cal", ("U_cal", "k_cal"), lambda v, k: v / k, "u = U/k", "jcgm100"),
    ],
    "phase": [
        Rel("V", ("a", "b", "c", "alpha", "beta", "gamma"), _cell_volume,
            "V = abc·√(1 − cos²α − cos²β − cos²γ + 2 cosα cosβ cosγ)", "cullity"),
        Rel("rho_x", ("Z", "M", "V"), lambda Z, M, V: Z * M / (N_A * V * 1e-21), "ρ = Z·M/(N_A·V)", "cullity", tol=0.03),
    ],
    "irband": [
        Rel("lam", ("nu",), lambda n: 1e4 / n, "λ = 10⁴/ν̃", group=frozenset(("nu", "lam"))),
        Rel("nu", ("lam",), lambda l: 1e4 / l, "ν̃ = 10⁴/λ", group=frozenset(("nu", "lam"))),
        Rel("nu", ("low", "high"), lambda a, b: (a + b) / 2, "ν̃ = (von + bis)/2", tol=1.0),
        Rel("width", ("low", "high"), lambda a, b: abs(b - a), "|bis − von|"),
    ],
    "specimen": [
        Rel("S0", ("d0", "t0"), _tube_area, "S₀ = π·t₀·(d₀ − t₀)", "iso6892", group=frozenset(("S0", "d0", "t0"))),
        Rel("S0", ("d0",), lambda d: math.pi / 4 * d * d, "S₀ = π/4·d₀²", "iso6892", group=frozenset(("S0", "d0")),
            unless=("t0",), not_shape=("tube",)),
        Rel("S0", ("a0", "b0"), lambda a, b: a * b, "S₀ = a₀·b₀", "iso6892", group=frozenset(("S0", "a0", "b0"))),
        Rel("L0_prop", ("S0",), lambda s: 5.65 * math.sqrt(s), "L₀ = 5,65·√S₀", "iso6892"),
    ],
}
SYSTEMS = {
    "cubic": {"b": "a", "c": "a", "alpha": 90, "beta": 90, "gamma": 90},
    "tetragonal": {"b": "a", "alpha": 90, "beta": 90, "gamma": 90},
    "orthorhombic": {"alpha": 90, "beta": 90, "gamma": 90},
    "hexagonal": {"b": "a", "alpha": 90, "beta": 90, "gamma": 120},
    "trigonal": {"b": "a", "c": "a"},                  # rhombohedral axes; hexagonal axes: see `_system_rules`
    "monoclinic": {"alpha": 90, "gamma": 90},
    "triclinic": {},
}
_LIMITS = {"nu": (-1.0, 0.5), "G": (0, math.inf), "K": (0, math.inf), "E": (0, math.inf)}


def _system_rules(system: str, known: dict) -> dict:
    """Constraints of a crystal system. Trigonal crystals are described in rhombohedral axes (a = b = c, beta = gamma = alpha)
    or, far more often, in hexagonal axes (a = b, c free, alpha = beta = 90, gamma = 120; e.g. corundum a = 0.4759 nm,
    c = 1.2991 nm). The entered values decide: a c different from a, gamma = 120 or alpha = 90 mean hexagonal axes."""
    if system != "trigonal":
        return SYSTEMS.get(system, {})
    a, c = known.get("a"), known.get("c")
    hexagonal = ((a is not None and c is not None and abs(c - a) > 1e-6 * max(1.0, abs(a)))
                 or (known.get("gamma") is not None and abs(known["gamma"] - 120) < 1e-6)
                 or (known.get("alpha") is not None and abs(known["alpha"] - 90) < 1e-6))
    if hexagonal:
        return {"b": "a", "alpha": 90, "beta": 90, "gamma": 120}
    return {"b": "a", "c": "a", "beta": "alpha", "gamma": "alpha"}


def _applies(r, known, shape):
    return not (shape in r.not_shape or any(k in known for k in r.unless))


def _number(x):
    if isinstance(x, bool) or x is None:
        return None
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(" ", "").replace(" ", "").replace("−", "-")
    if not s:
        return None
    if "," in s and "." not in s:
        s = s.replace(",", ".")
    return float(s)


def _read(ltype, values):
    out, errors = {}, {}
    fields = {f["key"]: f for f in FIELDS.get(ltype, [])}
    for k, raw in (values or {}).items():
        f = fields.get(k)
        if f is None:
            continue
        v, unit = (raw.get("v"), raw.get("u")) if isinstance(raw, dict) else (raw, None)
        try:
            num = _number(v)
        except ValueError:
            errors[k] = f"„{v}“ ist keine Zahl"
            continue
        if num is None:
            continue
        unit = str(unit if unit is not None else f["unit"]).strip()
        if unit != f["unit"]:
            if not f["unit"]:
                errors[k] = "Dieses Feld hat keine feste Einheit"
                continue
            try:
                if not U.compatible(unit, f["unit"]):
                    errors[k] = f"{unit} passt nicht zu {f['unit']}"
                    continue
                num = float(U.from_si(U.to_si(num, unit), f["unit"]))
            except U.UnitError as e:
                errors[k] = str(e)
                continue
        if not math.isfinite(num):
            errors[k] = "Wert ist nicht endlich"
            continue
        out[k] = num
    return out, errors


def _ref(key):
    if not key or key not in REFS:
        return None
    r = REFS[key]
    from labcite import short
    return {"key": key, "short": r.get("short") or short(r)}


def assist(ltype: str, values: dict | None = None, text: dict | None = None) -> dict:
    """Berechnet, was aus ``values`` folgt. ``text``: Textfelder wie ``formula`` (Stoffe) oder ``system`` (Phasen)."""
    if ltype not in FIELDS:
        raise ValueError(f"unbekannter Typ: {ltype}")
    text = text or {}
    entered, errors = _read(ltype, values)
    known, derived, notes, extras = dict(entered), {}, [], {}
    fields = {f["key"]: f for f in FIELDS[ltype]}

    def add(key, v, formula, ref=None, needs=()):
        derived[key] = {"v": v, "unit": fields[key]["unit"] if key in fields else "", "formula": formula,
                        "from": list(needs), "ref": _ref(ref)}
        known[key] = v

    if ltype == "substance" and str(text.get("formula") or "").strip():
        try:
            mm = C.molar_mass(str(text["formula"]))
            extras["composition"] = [{"el": r["el"], "n": r["n"], "frac": r["frac"]} for r in mm["rows"]]
            extras["formula"] = mm["formula"]
            if "M" in entered:
                dev = abs(entered["M"] - mm["M"]) / mm["M"]
                if dev > 0.005:
                    extras["M_check"] = {"calculated": mm["M"], "dev_pct": dev * 100}
            else:
                add("M", mm["M"], f"M aus {mm['formula']} (Standard-Atomgewichte)", "ciaaw2024" if "ciaaw2024" in REFS else None)
        except (C.ChemError, ValueError) as e:
            errors["formula"] = str(e)
    if ltype == "phase":
        system = str(text.get("system") or "").strip().lower()
        if system and system not in SYSTEMS:
            errors["system"] = f"unbekanntes Kristallsystem: {system}"
        for k, rule in _system_rules(system, known).items():
            if k in known:
                ref_v = known[rule] if isinstance(rule, str) and rule in known else rule if not isinstance(rule, str) else None
                if ref_v is not None and abs(known[k] - ref_v) > 1e-6 * max(1.0, abs(ref_v)):
                    errors[k] = f"passt nicht zum Kristallsystem {system}"
                continue
            if isinstance(rule, str):
                if rule in known:
                    add(k, known[rule], f"{k} = {rule} ({system})", "cullity", (rule,))
            else:
                add(k, float(rule), f"{k} = {rule}° ({system})", "cullity")

    rels = RELATIONS.get(ltype, [])
    shape = str(text.get("shape") or "").strip().lower()
    if ltype == "specimen" and entered.get("d0") and entered.get("t0") and 2 * entered["t0"] > entered["d0"]:
        errors["t0"] = "Wanddicke t₀ darf höchstens d₀/2 sein"
    changed = True
    while changed:
        changed = False
        for r in rels:
            if r.target in known or not all(n in known for n in r.needs) or not _applies(r, known, shape):
                continue
            try:
                v = r.fn(*[known[n] for n in r.needs])
            except (ZeroDivisionError, ValueError, OverflowError):
                continue
            if isinstance(v, complex) or not math.isfinite(v):
                continue
            lo, hi = _LIMITS.get(r.target, (-math.inf, math.inf))
            if ltype == "material" and not lo <= v <= hi:
                continue
            add(r.target, v, r.text, r.ref, r.needs)
            changed = True

    conflicts, seen = [], set()
    for r in rels:
        if r.target not in entered or not all(n in entered for n in r.needs) or r.group in seen \
                or not _applies(r, entered, shape):
            continue
        try:
            v = r.fn(*[entered[n] for n in r.needs])
        except (ZeroDivisionError, ValueError, OverflowError):
            continue
        if isinstance(v, complex) or not math.isfinite(v):
            continue
        scale = max(abs(v), abs(entered[r.target]))
        if scale and abs(v - entered[r.target]) > r.tol * scale:
            seen.add(r.group)
            conflicts.append({"key": r.target, "entered": entered[r.target], "calculated": v,
                              "unit": fields[r.target]["unit"], "formula": r.text, "from": list(r.needs),
                              "dev_pct": abs(v - entered[r.target]) / scale * 100, "ref": _ref(r.ref)})
    if ltype == "material" and "nu" in entered and not -1 < entered["nu"] <= 0.5:     # 0.5: incompressible (rubber), K is then infinite
        errors["nu"] = "ν liegt für isotrope Werkstoffe zwischen −1 und 0,5 (0,5 gilt, −1 nicht)"
    if ltype == "material" and "Rp" in entered and "Rm" in entered and entered["Rp"] > entered["Rm"]:
        notes.append({"de": "Rp ist grösser als Rm.", "en": "Rp is larger than Rm."})
    if ltype == "device":
        parts = [known[k] for k in ("u_res", "u_mpe", "u_cal") if k in known]
        if parts:
            # JCGM 100 eq. (10) for uncorrelated inputs is right for the terms listed. The "% of reading" limit depends on the
            # measured value x (u = rel_pct/100 * x / sqrt 3), so it has no place in a number that belongs to the device alone.
            rel = "rel_pct" in known
            add("u_c", math.sqrt(sum(x * x for x in parts)),
                "u_c = √(Σ uᵢ²), ohne den %-Anteil vom Messwert" if rel else "u_c = √(Σ uᵢ²)", "jcgm100",
                tuple(k for k in ("u_res", "u_mpe", "u_cal") if k in known))
            if rel:
                notes.append({"de": "u_c enthält den Anteil in % vom Messwert nicht: er hängt vom Messwert x ab "
                                    "(u = p/100·x/√3) und kommt erst im ±-Fenster hinzu.",
                              "en": "u_c leaves out the % of reading term: it depends on the measured value x "
                                    "(u = p/100·x/√3) and is added in the ± window."})
        if "U_cal" in known and "k_cal" not in known:
            notes.append({"de": "Für den Kalibrierschein fehlt k (meist k = 2).",
                          "en": "The certificate value needs k (usually k = 2)."})
        due = calibration_due(text.get("cal_date"), text.get("cal_months"))
        if due:
            extras["cal"] = due
    if ltype == "irband" and "low" in known and "high" in known and known["low"] > known["high"]:
        notes.append({"de": "„von“ ist grösser als „bis“.", "en": "“From” is larger than “to”."})
    return {"entered": entered, "derived": derived, "conflicts": conflicts, "errors": errors, "notes": notes, **extras}


def calibration_due(date, months, today: dt.date | None = None) -> dict | None:
    """Fälligkeit aus Kalibrierdatum und Intervall. Eine abgelaufene Kalibrierung ist ein Hinweis, keine Sperre."""
    s = str(date or "").strip()
    if not s:
        return None
    try:
        d = dt.date.fromisoformat(s)
    except ValueError:
        return {"error": "Datum als JJJJ-MM-TT"}
    out = {"date": d.isoformat()}
    try:
        m = int(str(months).strip()) if str(months or "").strip() else 0
    except ValueError:
        return {**out, "error": "Intervall in ganzen Monaten"}
    if m <= 0:
        return out
    y = d.year + (d.month - 1 + m) // 12
    mo = (d.month - 1 + m) % 12 + 1
    last = (dt.date(y + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1)).day
    due = dt.date(y, mo, min(d.day, last))
    today = today or dt.date.today()
    return {**out, "months": m, "due": due.isoformat(), "days_left": (due - today).days, "expired": due < today}


# ------------------------------------------------------------------------------------ Result disclosure (docs/RULES.md, rule 11)
_SYM = {"rho": r"\rho", "density": r"\rho", "nu": r"\nu", "lambda": r"\lambda", "cp": "c_p", "Rp": "R_p", "Rm": "R_m", "Vm": "V_m",
        "pka": r"\mathrm{p}K_a", "pkb": r"\mathrm{p}K_b", "Ka": "K_a", "ant_A": "A", "ant_B": "B", "ant_C": "C", "value": "x",
        "res": "d", "mpe": "a", "U_cal": "U", "k_cal": "k", "u_res": r"u_{\mathrm{res}}", "u_mpe": r"u_{\mathrm{mpe}}",
        "u_cal": r"u_{\mathrm{cal}}", "alpha": r"\alpha", "beta": r"\beta", "gamma": r"\gamma", "lam": r"\lambda",
        "d0": "d_0", "t0": "t_0", "a0": "a_0", "b0": "b_0", "S0": "S_0"}
_TEX_WORD = {"pKa": r"\mathrm{p}K_a", "pKb": r"\mathrm{p}K_b", "pKw": r"\mathrm{p}K_w", "Rm": "R_m", "Rp": "R_p", "Vm": "V_m", "Ka": "K_a",
             "lg": r"\lg ", "ln": r"\ln ", "cos": r"\cos "}
_TEX_GLYPH = (("ν̃", r"\tilde{\nu}"), ("ν", r"\nu "), ("ρ", r"\rho "), ("λ", r"\lambda "), ("ε", r"\varepsilon "), ("π", r"\pi "),
              ("α", r"\alpha "), ("β", r"\beta "), ("γ", r"\gamma "), ("Σ", r"\sum "), ("·", r"\cdot "), ("−", "-"), ("²", "^2"),
              ("⁴", "^4"), ("₀", "_0"), ("ᵢ", "_i"), ("°", r"{}^{\circ}"))


def _group(s: str, mark: str, make) -> str:
    """``√(…)`` and ``^(…)`` with nested brackets become TeX groups."""
    while True:
        i = s.find(mark + "(")
        if i < 0:
            return s
        depth, j = 0, i + len(mark)
        for j in range(i + len(mark), len(s)):
            depth += {"(": 1, ")": -1}.get(s[j], 0)
            if depth == 0:
                break
        s = s[:i] + make(s[i + len(mark) + 1:j]) + s[j + 1:]


def _tex(text: str, lang: str = "de") -> str:
    """A formula as the entry form writes it, in LaTeX."""
    s = str(text).split(", ohne")[0].replace(" °C", r"\,{}^{\circ}\mathrm{C}")
    s = re.sub(r"(?<=\d),(?=\d)", "{,}" if lang == "de" else ".", s)
    words = {**_TEX_WORD, "von": r"\mathrm{%s}" % ("von" if lang == "de" else "from"), "bis": r"\mathrm{%s}" % ("bis" if lang == "de" else "to")}
    s = re.sub(r"(?<![\\A-Za-z{])[A-Za-z]{2,}", lambda m: words.get(m.group(0), m.group(0)), s)
    for a, b in _TEX_GLYPH:
        s = s.replace(a, b)
    s = _group(s, "√", lambda x: r"\sqrt{%s}" % x)
    s = _group(s, "^", lambda x: "^{%s}" % x)
    return re.sub(r"√([\w\\]+)", r"\\sqrt{\1}", s)


def _sym(ltype: str, key: str, lang: str = "de") -> str:
    if ltype == "irband" and key == "nu":
        return r"\tilde{\nu}"
    if ltype == "irband" and key in ("low", "high"):
        return r"\mathrm{%s}" % {"low": ("von", "from"), "high": ("bis", "to")}[key][lang != "de"]
    return _SYM.get(key, key)


def _with_unit(v: float, unit: str, lang: str) -> str:
    u = R.unit_tex(unit)
    return R.num_tex(v, lang, 6) + (r"\," + u if u else "")


def _inserted(ltype, formula, needs, known, fields, v, unit, lang) -> str:
    """The numbers that went in, then the result. It holds for every relation, whatever its shape."""
    left = _tex(formula, lang).split("=")[0].strip()
    given = [f"{_sym(ltype, k, lang)} = {_with_unit(known[k], fields[k]['unit'] if k in fields else '', lang)}" for k in needs if k in known]
    return r",\ ".join(given) + (r"\;\Rightarrow\;" if given else "") + f"{left} = {_with_unit(v, unit, lang)}"


def disclosure(ltype: str, res: dict, text: dict | None = None, lang: str = "de") -> dict:
    """The equations behind the numbers of ``assist``: ``{"derived": {key: {eq, eqn}}, "conflicts": ..., "M_check": ...,
    "composition": {element: {eq, eqn}}}``. Kept apart from the result of ``assist`` because that one is stored with an entry."""
    fields = {f["key"]: f for f in FIELDS.get(ltype, [])}
    known = {**res.get("entered", {}), **{k: d["v"] for k, d in res.get("derived", {}).items()}}
    out = {"derived": {}, "conflicts": {}, "composition": {}}
    mm = None
    if ltype == "substance" and str((text or {}).get("formula") or "").strip():
        try:
            mm = C.molar_mass(str(text["formula"]))
        except (C.ChemError, ValueError):
            mm = None
    n = lambda v, d=5: R.num_tex(v, lang, d)
    if mm:
        sum_tex = " + ".join(rf"{n(float(r['n']))}\cdot {n(r['Ar'], 6)}" for r in mm["rows"])
        molar = {"eq": r"M = \sum_i n_i\,A_{r,i}", "eqn": f"M = {sum_tex} = {_with_unit(mm['M'], 'g/mol', lang)}"}
        for r in mm["rows"]:
            out["composition"][r["el"]] = {"eq": r"w_i = \frac{n_i\,A_{r,i}}{M}",
                                           "eqn": rf"w_{{\mathrm{{{r['el']}}}}} = \frac{{{n(float(r['n']))}\cdot {n(r['Ar'], 6)}}}{{{n(mm['M'], 6)}}} = {n(r['frac'] * 100, 4)}\,\%"}
    for k, d in res.get("derived", {}).items():
        formula = d.get("formula") or ""
        if k == "M" and mm:
            out["derived"][k] = molar
            continue
        if ltype == "phase" and k in ("a", "b", "c", "alpha", "beta", "gamma") and " (" in formula:
            right, system = formula.split(" = ", 1)[1].rsplit(" (", 1)
            rhs = _sym(ltype, right, lang) if right in _SYM or right in fields else _tex(right, lang)
            eq = rf"{_sym(ltype, k, lang)} = {rhs}\ (\mathrm{{{system.rstrip(')')}}})"
            out["derived"][k] = {"eq": eq, "eqn": f"{_sym(ltype, k, lang)} = {_with_unit(d['v'], d.get('unit') or '', lang)}"}
            continue
        out["derived"][k] = {"eq": _tex(formula, lang), "eqn": _inserted(ltype, formula, d.get("from") or (), known, fields, d["v"], d.get("unit") or "", lang)}
    for c in res.get("conflicts", []):
        out["conflicts"][c["key"]] = {
            "eq": _tex(c["formula"], lang),
            "eqn": _inserted(ltype, c["formula"], c.get("from") or (), res.get("entered", {}), fields, c["calculated"], c.get("unit") or "", lang),
            "dev_eq": r"\Delta = \frac{|x_{\mathrm{calc}} - x|}{\max(|x_{\mathrm{calc}}|,\,|x|)}",
            "dev_eqn": rf"\Delta = \frac{{|{n(c['calculated'], 6)} - {n(c['entered'], 6)}|}}{{{n(max(abs(c['calculated']), abs(c['entered'])), 6)}}} = {n(c['dev_pct'], 3)}\,\%"}
    if res.get("M_check") and mm:
        e = res["entered"]["M"]
        out["M_check"] = {**molar, "dev_eq": r"\Delta = \frac{|M - M_{\mathrm{calc}}|}{M_{\mathrm{calc}}}",
                          "dev_eqn": rf"\Delta = \frac{{|{n(e, 6)} - {n(mm['M'], 6)}|}}{{{n(mm['M'], 6)}}} = {n(res['M_check']['dev_pct'], 3)}\,\%"}
    cal = res.get("cal") or {}
    if cal.get("due") and "days_left" in cal:
        due = dt.date.fromisoformat(cal["due"])
        today = due - dt.timedelta(days=cal["days_left"])
        out["cal"] = {"eq": r"t = t_{\mathrm{due}} - t_{\mathrm{today}}",
                      "eqn": rf"t = \mathrm{{{due.isoformat()}}} - \mathrm{{{today.isoformat()}}} = {cal['days_left']}\,\mathrm{{d}}"}
    return out


def device_parts(values: dict | None, unit: str = "", lang: str = "de") -> list[dict]:
    """Die Felder eines Geräts als Unsicherheitsbeiträge im Format der Messmittel (``labcalc.uncertainty``)."""
    v, _ = _read("device", values)
    de = lang == "de"
    parts = []
    if "res" in v:
        parts.append({"label": "Auflösung" if de else "resolution", "a": repr(v["res"] / 2), "dist": "rect"})
    if "mpe" in v:
        parts.append({"label": "Fehlergrenze" if de else "error limit", "a": repr(v["mpe"]), "dist": "rect"})
    if "rel_pct" in v:
        parts.append({"label": "Fehlergrenze (% vom Messwert)" if de else "error limit (% of reading)",
                      "a": f"{v['rel_pct']!r}/100*x", "dist": "rect"})
    if "U_cal" in v and v.get("k_cal"):                # Verteilung "normal" teilt durch 3: ergibt u = U/k
        parts.append({"label": "Kalibrierschein" if de else "certificate", "a": repr(3 * v["U_cal"] / v["k_cal"]),
                      "dist": "normal"})
    return parts


def check_equation(expr_text: str, sym: str = "", unit: str = "", lang: str = "de") -> dict:
    """Gleichung prüfen und zeigen: lesbar? welche Grössen? passt die Einheit, wenn sie sich bestimmen lässt?"""
    src = str(expr_text or "").strip()
    out = {"ok": False, "names": [], "tex": "", "html": "", "error": None}
    if not src:
        out["error"] = "Ausdruck fehlt" if lang == "de" else "expression missing"
        return out
    if "=" in src and "==" not in src:                 # "y = a*x" einfach übernehmen
        left, right = src.split("=", 1)
        if not sym and left.strip().isidentifier():
            sym = left.strip()
            out["sym"] = sym
        src = right.strip()
        out["expr"] = src
    try:
        node = E.parse(src, E.Ctx().callables())
    except (E.CalcError, SyntaxError, ValueError) as e:
        out["error"] = str(e)
        return out
    from labcalc import solve as SV
    names = sorted(n for n in SV.free_names(node, E.Ctx()) if n not in U.CONSTANTS)
    out["names"] = names
    try:
        out["tex"], out["html"] = R.to_tex(node, lang=lang), R.to_html(node, lang=lang)
    except Exception as e:  # noqa: BLE001 – die Vorschau darf das Speichern nicht verhindern
        out["preview_error"] = str(e)
    if unit:
        try:
            U.parse_unit(unit)
        except U.UnitError as e:
            out["error"] = str(e)
            return out
    out["ok"] = True
    return out
