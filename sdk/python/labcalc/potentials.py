"""Electrode potentials (EC-3): reference electrodes, conversion between potential scales, standard potentials of
redox couples with their temperature coefficients, the Nernst equation for a couple and cell potentials.

Data: ``data/reference_electrodes.json`` (V vs SHE at 25 °C, dE/dT where a source gives one) and
``data/standard_potentials.json`` (E° and isothermal dE°/dT, Bratsch 1989 Table 1; CRC only for couples Bratsch
does not list). Every value carries its source key; ``cite_keys`` lists the keys a result rests on.

- ``ref_potential(ref, T, pH)``: potential of a reference electrode against SHE. The temperature coefficient is
  applied only where the table has one; otherwise the 25 °C value is returned and ``T_corrected`` is False.
- ``convert(E, frm, to, T, pH)``: potential measured against ``frm`` expressed against ``to``.
- ``standard(couple, T)``: E° of a couple, shifted by dE°/dT·(T − 298.15 K) (isothermal scale; reliable within
  about ±25 K of 25 °C).
- ``nernst(couple, a_ox, a_red, pH, T)``: E = E° − (RT/nF)·ln(a_red^ν_red/a_ox^ν_ox), with the H⁺ or OH⁻ term of the
  couple when a pH is given (pK_w = 14.00). ν: particles per n electrons (Cl₂ + 2e⁻ → 2Cl⁻: ν_red = 2; ``nuO``,
  ``nuR`` in the table).
- ``cell(cathode, anode, T)``: E_cell = E_cathode − E_anode, n = lcm of both electron numbers, ΔG° = −nFE.
"""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from . import chem as _C

__all__ = ["PotentialError", "electrodes", "couples", "ref_potential", "convert", "standard", "nernst", "cell", "find_couple",
           "cite_keys", "cite_sources", "register_calc_functions"]

DATA = Path(__file__).with_name("data")
T0 = 298.15
F = _C.FARADAY                       # C/mol, exakt (SI 2019)
R = _C.R_GAS
PKW = 14.00
REFS_FIXED = ["codata2022"]


class PotentialError(ValueError):
    pass


@lru_cache(maxsize=None)
def _load(name: str) -> dict:
    return json.loads((DATA / name).read_text("utf-8"))


def electrodes() -> dict:
    """Reference electrodes: id → {de, en, E (V vs SHE, 25 °C), dEdT (mV/K, optional), src, note}."""
    return _load("reference_electrodes.json")["electrodes"]


def couples() -> dict:
    """Redox couples: "Ox/Red" → {E0, dEdT, n, H, OH, nuO, nuR, src, loc, est, note}."""
    return _load("standard_potentials.json")["couples"]


def _norm(s: str) -> str:
    sup = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻₀₁₂₃₄₅₆₇₈₉", "0123456789+-0123456789")
    return str(s).translate(sup).replace("^", "").replace(" ", "").replace("−", "-").lower()


@lru_cache(maxsize=None)
def _index() -> dict:
    return {_norm(k): k for k in couples()}


def find_couple(name: str) -> str:
    """Table key of a couple; accepts Cu2+/Cu, Cu^2+/Cu, Cu²⁺/Cu (case-insensitive)."""
    k = _index().get(_norm(name))
    if k is None:
        raise PotentialError(f"Redoxpaar {name} nicht in der Tabelle (Schreibweise Ox/Red, z. B. Cu2+/Cu)")
    return k


def _ref(ref: str) -> dict:
    r = electrodes().get(str(ref or "").strip().lower())
    if r is None:
        raise PotentialError(f"Bezugselektrode {ref} unbekannt; bekannt: {', '.join(electrodes())}")
    return r


def _nernst_slope(T: float) -> float:
    return math.log(10) * R * T / F


def _check_T(T: float) -> float:
    T = float(T)
    if not (0 < T < 1000):
        raise PotentialError("Temperatur in K angeben")
    return T


def ref_potential(ref: str, T: float = T0, pH: float | None = None) -> dict:
    """Potential of reference electrode ``ref`` against SHE at temperature T (K)."""
    T = _check_T(T)
    r = _ref(ref)
    out = {"ref": str(ref).lower(), "T": T, "src": list(r.get("src") or []), "unverified": bool(r.get("unverified"))}
    if r.get("pH"):
        if pH is None:
            raise PotentialError("RHE: pH angeben")
        out.update(E=-_nernst_slope(T) * float(pH), T_corrected=True, pH=float(pH))
        return out
    E = float(r["E"])
    if abs(T - T0) > 0.05:
        if r.get("dEdT") is not None:
            out.update(E=E + float(r["dEdT"]) * 1e-3 * (T - T0), T_corrected=True)
        else:
            out.update(E=E, T_corrected=False)
    else:
        out.update(E=E, T_corrected=True)
    return out


def convert(E: float, frm: str, to: str, T: float = T0, pH: float | None = None) -> dict:
    """Potential E measured against ``frm`` expressed against ``to``: E_to = E + E_frm − E_to (both vs SHE)."""
    a, b = ref_potential(frm, T, pH), ref_potential(to, T, pH)
    return {"E": float(E) + a["E"] - b["E"], "offset": a["E"] - b["E"], "from": a, "to": b,
            "T_corrected": a["T_corrected"] and b["T_corrected"], "src": sorted(set(a["src"]) | set(b["src"]))}


def numbers(couple: str) -> tuple[int, int]:
    """(ν_ox, ν_red): particles of the oxidised and reduced species per n electrons."""
    c = couples()[find_couple(couple)]
    return int(c.get("nuO") or 1), int(c.get("nuR") or 1)


def standard(couple: str, T: float = T0) -> dict:
    """E° of a couple at temperature T, isothermal scale."""
    T = _check_T(T)
    key = find_couple(couple)
    c = couples()[key]
    out = {"couple": key, "E0_25": float(c["E0"]), "n": int(c["n"]), "T": T, "src": [c["src"]], "loc": c.get("loc", ""),
           "estimate": bool(c.get("est"))}
    if abs(T - T0) > 0.05 and c.get("dEdT") is None:
        out.update(E0=float(c["E0"]), T_corrected=False)
    else:
        out.update(E0=float(c["E0"]) + float(c.get("dEdT") or 0.0) * 1e-3 * (T - T0), T_corrected=True)
    if abs(T - T0) > 25:
        out["warning"] = "dE°/dT gilt nahe 25 °C; mehr als 25 K Abstand"
    return out


def nernst(couple: str, a_ox: float = 1.0, a_red: float = 1.0, pH: float | None = None, T: float = T0) -> dict:
    """E = E°(T) − (RT/nF)·ln(a_red^ν_red/a_ox^ν_ox) − (H/n)·s·pH + (OH/n)·s·pOH with s = ln10·RT/F."""
    st = standard(couple, T)
    c = couples()[st["couple"]]
    if a_ox <= 0 or a_red <= 0:
        raise PotentialError("Aktivitäten müssen positiv sein")
    n, s = st["n"], _nernst_slope(st["T"])
    nu_o, nu_r = numbers(st["couple"])
    E = st["E0"] - R * st["T"] / (n * F) * (nu_r * math.log(a_red) - nu_o * math.log(a_ox))
    if pH is not None:
        if c.get("H"):
            E -= c["H"] / n * s * float(pH)
        if c.get("OH"):
            E += c["OH"] / n * s * (PKW - float(pH))
    return {**st, "E": E, "a_ox": float(a_ox), "a_red": float(a_red), "nu_ox": nu_o, "nu_red": nu_r, "pH": pH,
            "slope": s / n}


def cell(cathode: str, anode: str, T: float = T0) -> dict:
    """Standard cell potential E = E°(cathode) − E°(anode) and ΔG° = −nFE (n = lcm of both electron numbers)."""
    c, a = standard(cathode, T), standard(anode, T)
    n = c["n"] * a["n"] // math.gcd(c["n"], a["n"])
    E = c["E0"] - a["E0"]
    return {"E": E, "n": n, "dG_kJ": -n * F * E / 1000.0, "spontaneous": E > 0, "cathode": c, "anode": a,
            "T_corrected": c["T_corrected"] and a["T_corrected"], "src": sorted(set(c["src"]) | set(a["src"]))}


INERT = {"pt", "au", "c", "graphite", "graphit", "hg(l)"}
_SPEC = re.compile(r"^\s*(.+?)\s*(?:\(\s*([0-9.eE+-]+)\s*(?:m|M|bar|atm)?\s*\))?\s*$")


def _half(text: str) -> dict:
    """One electrode of a cell diagram: phases split by |, species of one phase by commas; a number in brackets is
    the activity (a pressure in bar for a gas). Returns {couple, a_ox, a_red, species}."""
    sp = []
    for ph in text.split("|"):
        for s in ph.split(","):
            if not s.strip():
                continue
            m = _SPEC.match(re.sub(r"\((?:s|l|g|aq|cr)\)", "", s))          # Zn(s), Cu2+(aq): state labels are dropped
            name, act = m.group(1), m.group(2)
            if name.strip().lower() in INERT:
                continue
            sp.append((name.strip(), float(act) if act else 1.0))
    if not sp:
        raise PotentialError(f"Halbzelle {text!r}: keine Stoffe")
    for i, (a, aa) in enumerate(sp):
        for j, (b, ab) in enumerate(sp):
            if i != j:
                k = _index().get(_norm(f"{a}/{b}"))
                if k:
                    if aa <= 0 or ab <= 0:
                        raise PotentialError("Aktivitäten müssen positiv sein")
                    return {"couple": k, "a_ox": aa, "a_red": ab, "species": [x for x, _ in sp]}
    raise PotentialError(f"Halbzelle {text!r}: kein Redoxpaar der Tabelle aus {', '.join(x for x, _ in sp)}")


def parse_cell(notation: str) -> dict:
    """Cell diagram after IUPAC, anode left, cathode right: ``Zn|Zn2+(0.01)||Cu2+(1)|Cu`` (‖ or ||; one | between
    phases; an inert metal such as Pt is skipped). Returns {left, right} half cells."""
    s = str(notation or "").replace("‖", "||").replace("¦", "|")
    parts = s.split("||")
    if len(parts) != 2:
        raise PotentialError("Zellschreibweise: genau eine Salzbrücke || zwischen den Halbzellen, z. B. Zn|Zn2+||Cu2+|Cu")
    return {"left": _half(parts[0]), "right": _half(parts[1])}


def cell_from_notation(notation: str, T: float = T0, pH: float | None = None) -> dict:
    """E_cell = E(right) − E(left), each half cell by Nernst with the activities written in the diagram; ΔG = −nFE with
    n the lcm of both electron numbers. Species without their own place in the couple name (e.g. Cl⁻ at AgCl/Ag) count
    with activity 1."""
    p = parse_cell(notation)
    r = nernst(p["right"]["couple"], p["right"]["a_ox"], p["right"]["a_red"], pH, T)
    l_ = nernst(p["left"]["couple"], p["left"]["a_ox"], p["left"]["a_red"], pH, T)
    n = r["n"] * l_["n"] // math.gcd(r["n"], l_["n"])
    E = r["E"] - l_["E"]
    return {"E": E, "n": n, "dG_kJ": -n * F * E / 1000.0, "spontaneous": E > 0, "right": r, "left": l_, "notation": notation,
            "T_corrected": r["T_corrected"] and l_["T_corrected"], "src": sorted(set(r["src"]) | set(l_["src"]))}


def cite_keys(res: dict) -> list[str]:
    return sorted(set(res.get("src") or []) | set(REFS_FIXED))


_CALL = re.compile(r"\b(Eref|Econv|E0c|Enernst|Ecelln|Ecell)\s*\(((?:[^()\"']|\"[^\"]*\"|'[^']*')*)\)")
_STR = re.compile(r"\"([^\"]*)\"|'([^']*)'")


def cite_sources(src: str) -> list[str]:
    """Source keys behind the electrode and couple names used in a formula line (Rechner report)."""
    keys = []
    for m in _CALL.finditer(src or ""):
        for a, b in _STR.findall(m.group(2)):
            name = a or b
            if "|" in name or "‖" in name:
                try:
                    p = parse_cell(name)
                    keys += [couples()[p[h]["couple"]]["src"] for h in ("left", "right")]
                except PotentialError:
                    pass
                continue
            r = electrodes().get(name.strip().lower())
            if r:
                keys += r.get("src") or []
                continue
            k = _index().get(_norm(name))
            if k:
                keys.append(couples()[k]["src"])
    return list(dict.fromkeys(keys))


# ----------------------------------------------------------------------------- Rechner
def _s(x, fn):
    if not isinstance(x, str):
        raise PotentialError(f'{fn}("…") – Text in Anführungszeichen')
    return x


def calc_Eref(ctx, ref, T=T0, pH=None):
    return ref_potential(_s(ref, "Eref"), T, pH)["E"]


def calc_Econv(ctx, frm, to, E, T=T0, pH=None):
    return convert(E, _s(frm, "Econv"), _s(to, "Econv"), T, pH)["E"]


def calc_E0c(ctx, couple, T=T0):
    return standard(_s(couple, "E0c"), T)["E0"]


def calc_Enernst(ctx, couple, a_ox=1.0, a_red=1.0, pH=None, T=T0):
    return nernst(_s(couple, "Enernst"), a_ox, a_red, pH, T)["E"]


def calc_Ecell(ctx, cathode, anode, T=T0):
    return cell(_s(cathode, "Ecell"), _s(anode, "Ecell"), T)["E"]


def calc_Ecelln(ctx, notation, T=T0, pH=None):
    return cell_from_notation(_s(notation, "Ecelln"), T, pH)["E"]


def register_calc_functions():
    from . import expr as E
    from . import units as U
    V = U.kind_dims("voltage")
    g = "Elektrochemie"
    E.register_string_function("Eref", calc_Eref, 1, 3, V,
                               'Eref("sce") – Potential einer Bezugselektrode gegen SHE; optional T (K), bei "rhe" pH', g)
    E.register_string_function("Econv", calc_Econv, 3, 5, V,
                               'Econv("agcl_sat", "sce", E) – Potential E von einer Bezugselektrode auf eine andere umrechnen; optional T, pH', g)
    E.register_string_function("E0c", calc_E0c, 1, 2, V,
                               'E0c("Cu2+/Cu") – Standardpotential eines Redoxpaars (Bratsch 1989); optional T (K)', g)
    E.register_string_function("Enernst", calc_Enernst, 1, 5, V,
                               'Enernst("Fe3+/Fe2+", a_ox, a_red, pH, T) – Nernst-Gleichung für ein Redoxpaar', g)
    E.register_string_function("Ecell", calc_Ecell, 2, 3, V,
                               'Ecell("Cu2+/Cu", "Zn2+/Zn") – Standard-Zellspannung Kathode − Anode; optional T (K)', g)
    E.register_string_function("Ecelln", calc_Ecelln, 1, 3, V,
                               'Ecelln("Zn|Zn2+(0.01)||Cu2+(1)|Cu") – Zellspannung aus der Zellschreibweise, Aktivitäten in Klammern; optional T (K), pH', g)
