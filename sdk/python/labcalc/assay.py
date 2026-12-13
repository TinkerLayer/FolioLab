"""Content determination: titration and gravimetry, from the reaction equations to the content of the sample.

1. ratio(): the amount of analyte per amount of titrant (or weighed form) from one or more reaction equations. Every
   equation is balanced (labcalc.chem.balance). Substances that an earlier equation forms and a later one consumes (the
   iodine of an iodometric titration) are intermediates: their net amount is zero, which fixes the extents ξ of the
   equations relative to each other. H⁺, OH⁻ and H₂O never count as intermediates (they come from the solution).
2. evaluate(): the runs of one determination.
       direct titration      n = r · c · f · (V − V_b) · V_s / V_a
       back titration        n = r_AR · (n_R − r_RT · c · f · V) · V_s / V_a
       gravimetry            n = r · (m_F − m_b) / M_F · V_s / V_a
       standardisation       c = n_S / (r · (V − V_b)),  f = c / c_nominal
   and from n the mass m = n·M, the mass fraction w = m / m_sample or the concentrations n/V and m/V.
   V_s/V_a is the aliquot factor (volume of the sample solution / volume taken).
3. Replicates: mean, s, relative s and 95 % confidence interval (labcalc.stats.summary), outlier tests (Grubbs, Dixon), a
   limit for the scatter, comparison with a reference value (recovery and t test), excess of the added reagents.
   A run that gives more analyte than an added reagent can convert is impossible: it is named, and its content is too high.

An outlier is only marked; whether a run counts is the decision of the user (``off`` of the run). The uncertainty budget
uses the same formula: ``value(p, v, M)`` evaluates the mean result with changed inputs.
Units: volumes in mL, concentrations in mol/L, amounts in mmol, masses in g.
"""
from __future__ import annotations

import math
import re
from fractions import Fraction

from . import chem as C
from . import stats as ST

REFS = ["harris"]
KINDS = ("titration", "gravimetry", "standard")
MAX_RUNS = 60
MAX_EQ = 8
P_CI = 0.95
LOW_EXCESS = 1.05                                        # below this excess the reagent may have limited the reaction
TOL_MG = 0.3                                             # constant mass: usual limit for a glass filter crucible


class AssayError(C.ChemError):
    pass


def _t(lang, de, en):
    return en if lang == "en" else de


def _n(x, lang="de", d=4) -> str:
    s = f"{x:.{d}g}"
    return s if lang == "en" else s.replace(".", ",")


def number(v, name="", lang="de", lo=None, strict=False, default=None):
    """A number typed with point or comma; empty gives ``default``. lo: smallest value allowed (strict: not itself)."""
    if v is None or str(v).strip() == "":
        return default
    try:
        x = float(str(v).strip().replace("−", "-").replace("'", "").replace(",", "."))
    except ValueError:
        x = math.nan
    if not math.isfinite(x):
        raise AssayError(_t(lang, f"{name}: „{v}“ ist keine Zahl", f"{name}: “{v}” is not a number"))
    if lo is not None and (x <= lo if strict else x < lo):
        raise AssayError(_t(lang, f"{name}: der Wert muss {'grösser als' if strict else 'mindestens'} {lo:g} sein",
                            f"{name}: the value must be {'greater than' if strict else 'at least'} {lo:g}"))
    return x


def typed(v) -> tuple[int, int] | None:
    """(significant digits, decimals) of a number as it was typed: "1,50" → (3, 2), "250" → (3, 0). None for an empty input
    or one with an exponent. Inputs are printed with these digits, so a report never claims a better reading."""
    s = str(v if v is not None else "").strip().replace("−", "-").replace("'", "").replace(",", ".").lstrip("+-")
    if not re.fullmatch(r"\d*\.?\d*", s) or not re.search(r"\d", s):
        return None
    sig = len(s.replace(".", "").lstrip("0"))
    return min(max(sig, 1), 12), min(len(s.partition(".")[2]), 10)


# ------------------------------------------------------------------------------------------------ reaction equations
def _key(sp):
    return tuple(sorted((k, Fraction(n)) for k, n in sp.counts.items())), int(sp.charge or 0)


_SOLUTION = {_key(C.parse_species(x)) for x in ("H^+", "H3O^+", "OH^-", "H2O")}
_WATER = _key(C.parse_species("H2O"))


def _is_electron(sp) -> bool:
    return sp.kind != "chem"


def equations(text, lang="de") -> list[dict]:
    """The balanced equations of a text (one per line or separated by ;)."""
    parts = [x.strip() for x in re.split(r"[;\n]+", str(text or "")) if x.strip()]
    if len(parts) > MAX_EQ:
        raise AssayError(_t(lang, f"Höchstens {MAX_EQ} Gleichungen", f"At most {MAX_EQ} equations"))
    out = []
    for k, s in enumerate(parts, 1):
        head = _t(lang, f"Gleichung {k}: ", f"Equation {k}: ") if len(parts) > 1 else ""
        try:
            eq = C.parse_equation(s)
            if eq.nuclear or not eq.products:
                raise AssayError(_t(lang, "es fehlt der Reaktionspfeil mit den Produkten (→)", "the arrow with the products (→) is missing")
                                 if not eq.products else _t(lang, "eine Kerngleichung passt hier nicht", "a nuclear equation does not fit here"))
            r = C.balance(eq)
        except C.ChemError as e:
            raise AssayError(head + str(e)) from None
        if r["status"] not in ("ok", "given_ok"):
            from labmsg import calc_en
            why = _t(lang, r.get("reason"), calc_en(r.get("reason") or "")) or (_t(lang, "nicht ausgeglichen bei ", "not balanced for ") + ", ".join(_t(lang, x, "charge") if x == "Ladung" else x for x in r.get("unbalanced") or []))
            if r.get("suggestion_text"):
                why += _t(lang, "; ausgeglichen: ", "; balanced: ") + r["suggestion_text"]
            raise AssayError(head + why)
        out.append({"eq": eq, "coefs": [Fraction(c) for c in r["coefs"]], "text": r["text"], "latex": r["latex"], "mhchem": r["mhchem"]})
    return out


def _contained(whole, part):
    """How many units of the species ``part`` one unit of the substance ``whole`` holds (2 for Fe³⁺ in Fe₂O₃), or None.
    Judged by the elements other than H and O when ``part`` has any."""
    w, p = whole.counts, part.counts
    if any(k not in w for k in p):
        return None
    heavy = [k for k in p if k not in ("H", "O")]
    f = {Fraction(w[k]) / Fraction(p[k]) for k in (heavy or p)}
    if len(f) != 1:
        return None
    f = f.pop()
    if heavy and any(Fraction(w[k]) < Fraction(p[k]) for k in p):
        return None
    return f


def _shared(a, b):
    """Units of b per unit of a from the elements both hold (without H and O): Cl in KCl and AgCl, S in K2SO4 and BaSO4."""
    f = {Fraction(a.counts[k]) / Fraction(b.counts[k]) for k in a.counts if k in b.counts and k not in ("H", "O")}
    return f.pop() if len(f) == 1 else None


def _find(sp, eqs, xi, side, lang, what):
    """The species of the equations that stands for the substance ``sp`` on this side (−1 consumed, +1 formed):
    (species, units of it per unit of sp, its amount for the extents xi)."""
    amount, net, first = {}, {}, {}
    for e, x in zip(eqs, xi):
        for t, c in zip(e["eq"].terms, e["coefs"]):
            if _is_electron(t.species):
                continue
            k = _key(t.species)
            first.setdefault(k, t.species)
            net[k] = net.get(k, 0) + t.side * c * x
            if t.side == side:
                amount[k] = amount.get(k, 0) + c * x
    def total(k):
        n = net[k] * side
        return n if n > 0 else amount[k]
    k0 = _key(sp)
    if k0 in amount:
        return first[k0], Fraction(1), total(k0)
    cand = []
    for k in amount:
        if k == _WATER:
            continue
        f = _contained(sp, first[k])
        if f is not None:
            cand.append((net[k] * side > 0, sum(first[k].counts.values()), k, f))
    if not cand:
        for k in amount:
            f = _shared(sp, first[k]) if k != _WATER else None
            if f is not None:
                cand.append((net[k] * side > 0, 0, k, f))
    if not cand:
        raise AssayError(_t(lang, f"{what} {sp.unicode()} kommt in den Gleichungen nicht als {'Edukt' if side < 0 else 'Produkt'} vor",
                            f"{what} {sp.unicode()} does not occur as a {'reactant' if side < 0 else 'product'} in the equations"))
    best = max((c[0], c[1]) for c in cand)
    top = [c for c in cand if (c[0], c[1]) == best]
    if len(top) > 1:
        names = ", ".join(first[c[2]].unicode() for c in top)
        raise AssayError(_t(lang, f"{what} {sp.unicode()}: mehrere Teilchen der Gleichungen passen ({names}); gib eines davon an",
                            f"{what} {sp.unicode()}: several species of the equations fit ({names}); enter one of them"))
    _, _, k, f = top[0]
    return first[k], f, total(k)


def extents(eqs, lang="de"):
    """Relative extents ξ of consecutive equations and the intermediates that link them."""
    n = len(eqs)
    if n == 1:
        return [Fraction(1)], []
    formed, links = {}, {}
    for i, e in enumerate(eqs):
        for t in e["eq"].terms:
            if t.side < 0 and not _is_electron(t.species):
                k = _key(t.species)
                if k in formed and formed[k] < i and k not in _SOLUTION:
                    links[k] = t.species
        for t in e["eq"].terms:
            if t.side > 0 and not _is_electron(t.species):
                formed.setdefault(_key(t.species), i)
    names = [s.unicode() for s in links.values()]
    M = [[sum((t.side * c for t, c in zip(e["eq"].terms, e["coefs"]) if not _is_electron(t.species) and _key(t.species) == k), Fraction(0))
          for e in eqs] for k in links]
    basis = C.nullspace(M) if M else [[Fraction(int(i == j)) for i in range(n)] for j in range(n)]
    if len(basis) > 1:
        raise AssayError(_t(lang, "Die Gleichungen hängen nicht zusammen: es fehlt ein Zwischenstoff, den eine frühere Gleichung bildet und eine "
                                  "spätere verbraucht" + (f" (gefunden: {', '.join(names)})" if names else "") + ". Schreibe sie in der Reihenfolge des Versuchs und mit "
                                  "denselben Formeln, oder gib das Stoffmengenverhältnis direkt an",
                            "The equations are not connected: there is no intermediate that an earlier equation forms and a later one consumes"
                            + (f" (found: {', '.join(names)})" if names else "") + ". Write them in the order of the experiment and with the same formulas, or "
                            "enter the amount ratio directly"))
    x = basis[0] if basis else None
    if x and all(v < 0 for v in x):
        x = [-v for v in x]
    if not x or any(v <= 0 for v in x):
        raise AssayError(_t(lang, f"Die Zwischenstoffe ({', '.join(names)}) werden nicht im selben Verhältnis gebildet und verbraucht. Lass "
                                  "Begleitstoffe weg oder gib das Stoffmengenverhältnis direkt an",
                            f"The intermediates ({', '.join(names)}) are not formed and consumed in the same proportion. Leave out "
                            "accompanying substances or enter the amount ratio directly"))
    g = C._integerise(x)
    return [Fraction(v) for v in g], names


def _species(text, name, lang):
    s = str(text or "").strip()
    if not s:
        raise AssayError(_t(lang, f"{name} fehlt", f"{name} is missing"))
    sp = C.parse_species(s)
    if sp.kind != "chem":
        raise AssayError(_t(lang, f"{name}: „{s}“ ist kein chemischer Stoff", f"{name}: “{s}” is not a chemical substance"))
    return sp


def ratio(text, analyte, reagent, lang="de", product=False, names=None) -> dict:
    """n(analyte) / n(reagent) from the reaction equations; reagent: the titrant, or with product=True the weighed form."""
    a_name, r_name = names or (_t(lang, "Analyt", "Analyte"), _t(lang, "Auswaageform", "Weighed form") if product else _t(lang, "Titrant", "Titrant"))
    A, R = _species(analyte, a_name, lang), _species(reagent, r_name, lang)
    eqs = equations(text, lang)
    if not eqs:
        raise AssayError(_t(lang, "Reaktionsgleichung oder Stoffmengenverhältnis fehlt", "The reaction equation or the amount ratio is missing"))
    xi, links = extents(eqs, lang)
    sa, fa, na = _find(A, eqs, xi, -1, lang, a_name)
    sr, fr, nr = _find(R, eqs, xi, 1 if product else -1, lang, r_name)
    if _key(sa) == _key(sr) and not product:
        raise AssayError(_t(lang, f"{a_name} und {r_name} sind derselbe Stoff", f"{a_name} and {r_name} are the same substance"))
    # iodide is formed by the titration and consumed by the first reaction: in the wrong order it would link the equations
    # and give a wrong ratio without a warning, so the analyte has to react before (or together with) the titrant
    at = lambda s, side: next(i for i, e in enumerate(eqs) if any(x.side == side and _key(x.species) == _key(s) for x in e["eq"].terms))      # noqa: E731
    if at(sa, -1) > at(sr, 1 if product else -1):
        raise AssayError(_t(lang, f"{sr.unicode()} steht vor der Reaktion von {sa.unicode()}. Schreibe die Gleichungen in der Reihenfolge des Versuchs: "
                                  "zuerst die Reaktion des Analyten",
                            f"{sr.unicode()} comes before the reaction of {sa.unicode()}. Write the equations in the order of the experiment: "
                            "the reaction of the analyte first"))
    r = (na / fa) / (nr / fr)
    return {"value": float(r), "text": C._frac_str(r), "n_a": C._frac_str(na), "n_r": C._frac_str(nr), "per_a": C._frac_str(fa),
            "per_r": C._frac_str(fr), "analyte": sa.unicode(), "reagent": sr.unicode(), "analyte_tex": sa.latex(), "reagent_tex": sr.latex(),
            "links": links, "steps": [{"text": e["text"], "latex": e["latex"], "mhchem": e["mhchem"], "xi": C._frac_str(x)} for e, x in zip(eqs, xi)],
            "how": "equations", "_eqs": eqs, "_xi": xi, "_na": na / fa}


def grav_ratio(analyte, form, lang="de") -> dict:
    """n(analyte) / n(weighed form) from the formulas alone: the elements both hold, H and O left out."""
    A = _species(analyte, _t(lang, "Analyt", "Analyte"), lang)
    F = _species(form, _t(lang, "Auswaageform", "Weighed form"), lang)
    f = _shared(F, A)
    if f is None and _key(A) == _key(F):
        f = Fraction(1)
    if f is None:
        raise AssayError(_t(lang, f"Das Verhältnis von {A.unicode()} zu {F.unicode()} folgt nicht aus den Formeln; gib eine Gleichung oder das "
                                  "Stoffmengenverhältnis an",
                            f"The ratio of {A.unicode()} to {F.unicode()} does not follow from the formulas; enter an equation or the amount ratio"))
    return {"value": float(f), "text": C._frac_str(f), "analyte": A.unicode(), "reagent": F.unicode(), "analyte_tex": A.latex(),
            "reagent_tex": F.latex(), "links": [], "steps": [], "how": "formula"}


def grav_factor(analyte, form, text="", lang="de") -> dict:
    """Gravimetric factor F = r · M(analyte) / M(weighed form)."""
    r = ratio(text, analyte, form, lang, product=True) if str(text or "").strip() else grav_ratio(analyte, form, lang)
    Ma, Mf = C.molar_mass(str(analyte).strip())["M"], C.molar_mass(str(form).strip())["M"]
    return {"F": r["value"] * Ma / Mf, "ratio": _public(r), "M_a": Ma, "M_f": Mf}


def _manual(v, name, lang):
    s = str(v).strip().replace(",", ".").replace(":", "/")
    try:
        f = Fraction(s)
    except (ValueError, ZeroDivisionError):
        raise AssayError(_t(lang, f"{name}: „{v}“ ist kein Verhältnis (z. B. 1, 1/2 oder 0,5)",
                            f"{name}: “{v}” is not a ratio (e.g. 1, 1/2 or 0.5)")) from None
    if f <= 0:
        raise AssayError(_t(lang, f"{name} muss grösser als 0 sein", f"{name} must be greater than 0"))
    return {"value": float(f), "text": C._frac_str(f.limit_denominator(10 ** 6)), "links": [], "steps": [], "how": "manual"}


def _public(r):
    return {k: v for k, v in r.items() if not k.startswith("_")} if r else r


# ------------------------------------------------------------------------------------------------ one determination
def _weighings(v, name, lang):
    """Successive weighings in g, separated by blanks, semicolons or line breaks: values and the digits of the last one."""
    parts = [x for x in re.split(r"[;\s]+", str(v if v is not None else "").strip()) if x]
    return [number(x, name, lang, 0) for x in parts], typed(parts[-1]) if parts else None


def setup(req: dict, lang="de") -> dict:
    """The checked inputs of a determination as numbers (p of value())."""
    kind = req.get("kind") if req.get("kind") in KINDS else "titration"
    T = lambda de, en: _t(lang, de, en)                                                     # noqa: E731
    p = {"kind": kind, "back": kind == "titration" and req.get("method") == "back", "name": str(req.get("name") or "").strip()[:80]}
    A = _species(req.get("analyte"), T("Urtiter", "Primary standard") if kind == "standard" else T("Analyt", "Analyte"), lang)
    p["analyte"], p["analyte_tex"], p["M_A"] = A.unicode(), A.latex(), C.molar_mass(A)["M"]
    p["A_text"] = str(req.get("analyte")).strip()
    p["name"] = p["name"] or p["analyte"]
    eq, man = str(req.get("equations") or "").strip(), req.get("ratio")
    man = man if str(man if man is not None else "").strip() else None
    names = (T("Urtiter", "Primary standard"), T("Titrant", "Titrant")) if kind == "standard" else None
    if kind == "gravimetry":
        F = _species(req.get("form"), T("Auswaageform", "Weighed form"), lang)
        p.update(form=F.unicode(), form_tex=F.latex(), M_F=C.molar_mass(F)["M"], F_text=str(req.get("form")).strip())
        p["ratio"] = _manual(man, T("Stoffmengenverhältnis", "Amount ratio"), lang) if man else \
            ratio(eq, p["A_text"], p["F_text"], lang, product=True) if eq else grav_ratio(p["A_text"], p["F_text"], lang)
        p["blank"] = number(req.get("blank_mg"), T("Blindwert", "Blank"), lang, default=0.0) / 1000
        p["tol"] = number(req.get("tol_mg"), T("Toleranz der Massenkonstanz", "Constant-mass tolerance"), lang, 0, default=TOL_MG)
    else:
        t = str(req.get("titrant") or "").strip()
        if t:
            S = _species(t, T("Titrant", "Titrant"), lang)
            p.update(titrant=S.unicode(), titrant_tex=S.latex())
        else:
            p.update(titrant=T("Titrant", "titrant"), titrant_tex=r"\mathrm{T}")
        if p["back"]:
            Rt = str(req.get("excess") or "").strip()
            R = _species(Rt, T("Reagenz im Überschuss", "Reagent in excess"), lang)
            p.update(excess=R.unicode(), excess_tex=R.latex())
            nm = (T("Analyt", "Analyte"), T("Reagenz im Überschuss", "Reagent in excess"))
            p["ratio"] = _manual(man, T("Stoffmengenverhältnis", "Amount ratio"), lang) if man else ratio(eq, p["A_text"], Rt, lang, names=nm)
            mb = req.get("ratio_back")
            nm = (T("Reagenz im Überschuss", "Reagent in excess"), T("Titrant", "Titrant"))
            p["ratio_back"] = _manual(mb, T("Verhältnis der Rücktitration", "Ratio of the back titration"), lang) if str(mb if mb is not None else "").strip() \
                else ratio(req.get("equations_back"), Rt, t, lang, names=nm)
            p["c_R"] = number(req.get("c_excess"), T("Konzentration des Reagenzes", "Concentration of the reagent"), lang, 0, True)
            p["V_R"] = number(req.get("V_excess"), T("Volumen des Reagenzes", "Volume of the reagent"), lang, 0, True)
        elif man:
            p["ratio"] = _manual(man, T("Stoffmengenverhältnis", "Amount ratio"), lang)
        else:
            p["ratio"] = ratio(eq, p["A_text"], t, lang, names=names)
        b = number(req.get("blank"), T("Blindwert", "Blank"), lang, 0)
        p["blank"] = b if b is not None else 0.0
        p["blank_given"] = b is not None
        if p["back"] and not p["blank_given"] and (p["c_R"] is None or p["V_R"] is None):
            raise AssayError(T("Rücktitration: gib Konzentration und Volumen des Reagenzes an oder den Verbrauch ohne Probe (Blindwert)",
                               "Back titration: enter concentration and volume of the reagent, or the volume used without a sample (blank)"))
        p["c_T"] = number(req.get("c"), T("Konzentration des Titranten", "Concentration of the titrant"), lang, 0, True)
        p["f"] = number(req.get("titer"), T("Titer", "Titre"), lang, 0, True, default=1.0)
        if p["c_T"] is None and kind != "standard":
            raise AssayError(T("Konzentration des Titranten fehlt", "The concentration of the titrant is missing"))
    vs, va = number(req.get("V_stock"), T("Volumen der Probelösung", "Volume of the sample solution"), lang, 0, True), \
        number(req.get("V_aliquot"), T("Aliquot", "Aliquot"), lang, 0, True)
    if (vs is None) != (va is None):
        raise AssayError(T("Für den Aliquotfaktor braucht es beide Volumen: Probelösung und Aliquot",
                           "The aliquot factor needs both volumes: sample solution and aliquot"))
    if vs is not None and va > vs * (1 + 1e-12):
        raise AssayError(T("Das Aliquot ist grösser als die Probelösung", "The aliquot is larger than the sample solution"))
    p["V_s"], p["V_a"] = vs, va
    m, V = number(req.get("m_sample"), T("Einwaage", "Sample mass"), lang, 0, True), number(req.get("V_sample"), T("Probevolumen", "Sample volume"), lang, 0, True)
    p["P"] = number(req.get("purity"), T("Reinheit", "Purity"), lang, 0, True, default=100.0)
    p["max_rsd"] = number(req.get("max_rsd"), T("Grenze der Streuung", "Limit of the scatter"), lang, 0, True, default=ST.SCATTER_MAX)
    p["digits"] = {k: d[0] for k, f in (("c_T", "c"), ("f", "titer"), ("blank", "blank_mg" if kind == "gravimetry" else "blank"), ("c_R", "c_excess"),
                                        ("V_R", "V_excess"), ("V_s", "V_stock"), ("V_a", "V_aliquot"), ("V_P", "V_sample"), ("V_S", "V_sample"), ("c_S", "c_sample"),
                                        ("P", "purity"), ("m_s", "m_sample"), ("reference", "reference"), ("max_rsd", "max_rsd")) if (d := typed(req.get(f)))}
    if p["P"] > 100:
        raise AssayError(T("Die Reinheit kann nicht über 100 % liegen", "The purity cannot exceed 100 %"))
    runs = []
    for k, r in enumerate((req.get("runs") or [])[:MAX_RUNS], 1):
        r = r if isinstance(r, dict) else {"V": r}
        name = str(r.get("name") or "").strip()[:60] or str(k)
        nm = T("Bestimmung ", "Run ") + name
        row = {"i": k, "name": name, "off": bool(r.get("off")), "m_s": number(r.get("m"), nm + T(", Einwaage", ", sample mass"), lang, 0, True, default=m)}
        row["digits"] = {"m_s": typed(r.get("m")) or typed(req.get("m_sample"))}                   # (significant digits, decimals)
        if kind == "gravimetry":
            (gross, dg), (tare, dt) = _weighings(r.get("gross"), nm + T(", Auswaage", ", weighing"), lang), _weighings(r.get("tare"), nm + T(", Tara", ", tare"), lang)
            if not gross:
                if tare or str(r.get("m") if r.get("m") is not None else "").strip():
                    raise AssayError(nm + T(": die Auswaage fehlt", ": the weighing is missing"))
                continue
            row.update(gross=gross[-1], tare=tare[-1] if tare else 0.0, x=gross[-1] - (tare[-1] if tare else 0.0))
            row["digits"].update(gross=dg, tare=dt, x=(None, max(dg[1], dt[1] if dt else 0)) if dg and (dt or not tare) else None)
            row["constant"] = all(abs(s[-1] - s[-2]) * 1000 <= p["tol"] + 1e-9 for s in (gross, tare) if len(s) > 1) if len(gross) > 1 or len(tare) > 1 else None
            row["steps"] = [(s[-1] - s[-2]) * 1000 for s in (gross, tare) if len(s) > 1]
            if row["x"] <= 0:
                raise AssayError(nm + T(": die Auswaage ist nicht grösser als die Tara", ": the gross mass is not larger than the tare"))
        else:
            V_ = number(r.get("V"), nm + T(", Verbrauch", ", volume"), lang, 0)
            if V_ is None:
                if str(r.get("m") if r.get("m") is not None else "").strip():
                    raise AssayError(nm + T(": der Verbrauch fehlt", ": the volume is missing"))
                continue
            row["x"] = V_
            row["digits"]["x"] = typed(r.get("V"))
        runs.append(row)
    if not runs:
        raise AssayError(T("Noch keine Messwerte: trage mindestens eine Bestimmung ein", "No measured values yet: enter at least one run"))
    p["runs"] = runs
    have_m = [r["m_s"] is not None for r in runs]
    if any(have_m) and not all(have_m):
        raise AssayError(T("Die Einwaage fehlt bei einem Teil der Bestimmungen", "The sample mass is missing for some of the runs"))
    if kind == "standard":
        p["c_S"], p["V_S"] = number(req.get("c_sample"), T("Konzentration der Urtiterlösung", "Concentration of the standard solution"), lang, 0, True), V
        p["q"] = "c_T"
        p["by"] = "m" if all(have_m) else "cV" if p["c_S"] is not None and V is not None else None
        if not p["by"]:
            raise AssayError(T("Gib die Einwaage des Urtiters an, oder Konzentration und Volumen seiner Lösung",
                               "Enter the mass of the primary standard, or concentration and volume of its solution"))
    else:
        p["V_P"] = V
        p["q"] = "w" if all(have_m) else "c" if V is not None else "n"
    p["unit"] = {"w": "%", "c": "mol/L", "n": "mmol", "c_T": "mol/L"}[p["q"]]
    return p


# Inputs that can carry an uncertainty: name in the model, key of the ± button, unit
def inputs(p, lang="de") -> list[dict]:
    """Uncertain quantities of the determination with their values. A volume, a weighing and a sample mass stand for the mean
    of the runs that count; a deviation shifts every run by the same amount (the error of the instrument is common to all)."""
    T = lambda de, en: _t(lang, de, en)                                                     # noqa: E731
    use = [r for r in p["runs"] if not r["off"]] or p["runs"]
    mean = lambda k: sum(r[k] for r in use) / len(use)                                      # noqa: E731
    out = []
    add = lambda name, value, unit, de, en: out.append({"name": name, "value": value, "unit": unit, "label": T(de, en)})      # noqa: E731
    if p["kind"] == "gravimetry":
        add("m_g", mean("gross"), "g", "Wägung mit Niederschlag", "weighing with the precipitate")
        if any(r["tare"] for r in use):
            add("m_t", mean("tare"), "g", "Wägung leer (Tara)", "weighing empty (tare)")
        if p["blank"]:
            add("m_b", 1000 * p["blank"], "mg", "Blindwert", "blank")
    else:
        add("V", mean("x"), "mL", "Verbrauch", "volume of titrant")
        if p["blank_given"]:
            add("V_b", p["blank"], "mL", "Blindwert", "blank")
        if p["kind"] != "standard":
            add("c_T", p["c_T"], "mol/L", f"Konzentration {p['titrant']}", f"concentration {p['titrant']}")
            if p["f"] != 1:
                add("f", p["f"], "", "Titer", "titre")
        if p["back"] and not p["blank_given"]:
            add("c_R", p["c_R"], "mol/L", f"Konzentration {p['excess']}", f"concentration {p['excess']}")
            add("V_R", p["V_R"], "mL", f"Volumen {p['excess']}", f"volume {p['excess']}")
    if p["V_s"] is not None:
        add("V_s", p["V_s"], "mL", "Probelösung", "sample solution")
        add("V_a", p["V_a"], "mL", "Aliquot", "aliquot")
    if p["q"] == "w" or p.get("by") == "m":
        add("m_s", mean("m_s"), "g", "Einwaage", "sample mass")
    if p["q"] == "c":
        add("V_P", p["V_P"], "mL", "Probevolumen", "sample volume")
    if p["kind"] == "standard":
        add("P", p["P"], "%", "Reinheit", "purity")
        if p["by"] == "cV":
            add("c_S", p["c_S"], "mol/L", "Konzentration der Urtiterlösung", "concentration of the standard solution")
            add("V_S", p["V_S"], "mL", "Volumen der Urtiterlösung", "volume of the standard solution")
    return out


def run_value(p, r, v=None, M=None, mean=None) -> dict:
    """One run: the amounts on the way to the result. v: changed inputs (names of inputs()), M: {"A", "F"} molar masses,
    mean: the values of inputs() that v is compared with; their difference shifts the reading of this run. Works with
    numpy arrays."""
    v, M, mean = v or {}, M or {}, mean or {}
    g = lambda k, d: v.get(k, d)                                                            # noqa: E731
    shift = lambda k: v[k] - mean[k] if k in v and k in mean else 0.0                       # noqa: E731
    MA = M.get("A", p["M_A"])
    x = r["x"] + (shift("m_g") - shift("m_t") if p["kind"] == "gravimetry" else shift("V"))
    m_s = r["m_s"] + shift("m_s") if r["m_s"] is not None else None
    al = g("V_s", p["V_s"]) / g("V_a", p["V_a"]) if p["V_s"] is not None else 1.0
    k = p["ratio"]["value"]
    out = {}
    if p["kind"] == "gravimetry":
        out["m_net"] = x - (v["m_b"] / 1000 if "m_b" in v else p["blank"])
        out["n_R"] = 1000 * out["m_net"] / M.get("F", p["M_F"])
        n = k * out["n_R"]
    elif p["kind"] == "standard":
        pur = g("P", p["P"]) / 100
        out["n_S"] = (1000 * m_s * pur / MA if p["by"] == "m" else g("c_S", p["c_S"]) * g("V_S", p["V_S"]) * pur) / al
        out["V_net"] = x - g("V_b", p["blank"])
        out["n_R"] = out["n_S"] / k
        out["y"] = out["n_R"] / out["V_net"]
        return out
    else:
        c = g("c_T", p["c_T"]) * g("f", p["f"])
        if p["back"]:
            kb = p["ratio_back"]["value"]
            out["n_T"] = c * x
            out["n_0"] = kb * c * g("V_b", p["blank"]) if p["blank_given"] else g("c_R", p["c_R"]) * g("V_R", p["V_R"])
            out["n_R"] = out["n_0"] - kb * out["n_T"]
        else:
            out["V_net"] = x - g("V_b", p["blank"])
            out["n_T"] = out["n_R"] = c * out["V_net"]
        n = k * out["n_R"]
    out["n_aliquot"] = n
    out["n"] = n * al
    out["m"] = out["n"] * MA / 1000
    if p["q"] == "w":
        out["y"] = 100 * out["m"] / m_s
    elif p["q"] == "c":
        out["y"] = out["n"] / g("V_P", p["V_P"])
        out["beta"] = 1000 * out["m"] / g("V_P", p["V_P"])
    else:
        out["y"] = out["n"]
    return out


def value(p, v=None, M=None):
    """The mean result of the runs that count, for changed inputs v and molar masses M; ``rep`` scales it (repeatability)."""
    use = [r for r in p["runs"] if not r["off"]]
    mean = {x["name"]: x["value"] for x in inputs(p) if x["name"] in ("V", "m_g", "m_t", "m_s")}
    v = v or {}
    s = 0.0
    for r in use:
        s = s + run_value(p, r, v, M, mean)["y"]
    return s / len(use) * v.get("rep", 1.0)


UNITS_N = {"mmol": 1.0, "mol": 1000.0}
UNITS_M = {"g": 1.0, "mg": 1e-3}


def _n_expected(p, ref):
    """Amount of analyte (mmol) in one aliquot at the reference value, for the largest sample mass."""
    al = p["V_s"] / p["V_a"] if p["V_s"] is not None else 1.0
    if p["q"] == "w":
        return 10 * ref * max(r["m_s"] for r in p["runs"]) / p["M_A"] / al
    return ref * p["V_P"] / al if p["q"] == "c" else ref / al


def _excess(p, req, rows, lang, ref=None):
    """Added reagents against what the runs that count need: [{species, n, need, factor, over}]. need and factor belong to the
    largest run, ``over`` names the runs that found more analyte than the reagent can convert. With a reference value also
    need_ref and factor_ref, for the expected content."""
    T = lambda de, en: _t(lang, de, en)                                                     # noqa: E731
    out = []
    for q in (req.get("reagents") or [])[:12]:
        if not isinstance(q, dict) or not str(q.get("species") or "").strip():
            continue
        name = str(q["species"]).strip()
        sp = _species(name, T("Reagenz", "Reagent"), lang)
        amt = number(q.get("value"), name, lang, 0, True)
        if amt is None:
            continue
        unit = q.get("unit") or "g"
        if unit in UNITS_N:
            n = amt * UNITS_N[unit]
        elif unit in UNITS_M:
            n = 1000 * amt * UNITS_M[unit] / C.molar_mass(sp)["M"]
        else:
            c = number(q.get("c"), name + T(", Konzentration", ", concentration"), lang, 0, True)
            if c is None:
                raise AssayError(name + T(": für ein Volumen braucht es die Konzentration", ": a volume needs the concentration"))
            n = amt * c
        ra = p["ratio"]
        if ra["how"] != "equations":
            raise AssayError(T("Der Überschuss eines Reagenzes lässt sich nur mit Reaktionsgleichungen prüfen",
                               "The excess of a reagent can only be checked with reaction equations"))
        # gross consumption: iodide that a later titration gives back must still be there for the first reaction
        need, unit_n, found = Fraction(0), None, None
        for e, x in zip(ra["_eqs"], ra["_xi"]):
            for t, c_ in zip(e["eq"].terms, e["coefs"]):
                if t.side < 0 and not _is_electron(t.species) and _key(t.species) != _WATER:
                    f = Fraction(1) if _key(t.species) == _key(sp) else _contained(sp, t.species)
                    if f is not None and (found is None or _key(t.species) == found):
                        found, unit_n = _key(t.species), f
                        need += c_ * x
        if found is None:
            raise AssayError(T(f"Reagenz {sp.unicode()} kommt in den Gleichungen nicht als Edukt vor",
                               f"Reagent {sp.unicode()} does not occur as a reactant in the equations"))
        per = float(need / unit_n / ra["_na"])
        top = max(abs(r["n_aliquot"]) for r in rows)
        e = {"species": sp.unicode(), "tex": sp.latex(), "n": n, "per": per, "n_max": top, "need": per * top, "factor": n / (per * top) if top else None,
             "over": [r["name"] for r in rows if per * abs(r["n_aliquot"]) > n * (1 + 1e-9)],
             "can": n / per, "amount": amt, "unit": unit, "c": c if unit not in UNITS_N and unit not in UNITS_M else None}
        if p["kind"] == "gravimetry":
            e["m_can"] = e["can"] / ra["value"] * p["M_F"] / 1000                             # heaviest precipitate the reagent can form
        dg = typed(q.get("value")), typed(q.get("c")) if unit not in UNITS_N and unit not in UNITS_M else typed(q.get("value"))
        e["digits"] = min(d[0] for d in dg) if all(dg) else None
        if ref is not None:
            e["n_ref"] = _n_expected(p, ref)
            e["need_ref"] = per * e["n_ref"]
            e["factor_ref"] = n / e["need_ref"]
        out.append(e)
    return out


def evaluate(req: dict, lang: str = "de") -> dict:
    """One determination. req: kind (titration, gravimetry, standard), method (direct, back), analyte, titrant or form,
    equations or ratio, concentrations, volumes, runs; see setup()."""
    T = lambda de, en: _t(lang, de, en)                                                     # noqa: E731
    p = setup(req, lang)
    checks, notes, rows = [], [], []
    warn = lambda de, en, level="warn": checks.append({"level": level, "text": T(de, en)})  # noqa: E731
    for r in p["runs"]:
        q = run_value(p, r)
        bad = ("m_net" if "m_net" in q else "V_net" if "V_net" in q else "n_R")
        if q[bad] <= 0:
            nm = T("Bestimmung ", "Run ") + r["name"]
            raise AssayError(nm + {"m_net": T(": die Auswaage ist nicht grösser als der Blindwert", ": the weighed mass is not larger than the blank"),
                                   "V_net": T(": der Verbrauch ist nicht grösser als der Blindwert", ": the volume is not larger than the blank"),
                                   "n_R": T(": die Rücktitration verbraucht das ganze Reagenz oder mehr; für den Analyten bleibt nichts",
                                            ": the back titration uses up all of the reagent or more; nothing is left for the analyte")}[bad])
        rows.append({**r, **q})
    use = [r for r in rows if not r["off"]]
    if not use:
        raise AssayError(T("Alle Bestimmungen sind ausgeschlossen", "All runs are excluded"))
    st = ST.summary([r["y"] for r in use], P_CI)
    out = {"kind": p["kind"], "back": p["back"], "name": p["name"], "quantity": p["q"], "unit": p["unit"], "runs": rows, "stats": st,
           "mean": st["mean"], "checks": checks, "notes": notes, "refs": list(REFS), "ratio": _public(p["ratio"]),
           "ratio_back": _public(p.get("ratio_back"))}
    for k in ("analyte", "analyte_tex", "titrant", "titrant_tex", "form", "form_tex", "excess", "excess_tex", "M_A", "M_F", "c_T", "f", "blank",
              "blank_given", "c_R", "V_R", "V_s", "V_a", "V_P", "c_S", "V_S", "P", "by", "tol", "max_rsd", "digits"):
        if p.get(k) is not None:
            out[k] = p[k]
    for k in ("n", "m", "beta"):
        if k in use[0]:
            out["mean_" + k] = sum(r[k] for r in use) / len(use)
    if p["kind"] == "gravimetry":
        out["F"] = p["ratio"]["value"] * p["M_A"] / p["M_F"]
        loose = [r["name"] for r in rows if r["constant"] is False]
        if loose:
            warn(f"Keine Massenkonstanz bei {', '.join(loose)}: die letzten beiden Wägungen unterscheiden sich um mehr als {_n(p['tol'], lang)} mg. "
                 "Weiter trocknen und erneut wägen; gerechnet ist mit der letzten Wägung",
                 f"No constant mass for {', '.join(loose)}: the last two weighings differ by more than {_n(p['tol'], lang)} mg. "
                 "Dry further and weigh again; the last weighing is used")
    if p["kind"] == "standard" and p.get("c_T"):
        out["titer"] = st["mean"] / p["c_T"]
        if abs(out["titer"] - 1) > 0.1:
            warn(f"Der Titer {_n(out['titer'], lang)} weicht um mehr als 10 % von 1 ab: Einwaage, Verdünnung und Verhältnis prüfen",
                 f"The titre {_n(out['titer'], lang)} differs from 1 by more than 10 %: check mass, dilution and ratio")
    if p["q"] == "w" and max(r["y"] for r in use) > 100:
        warn("Ein Massenanteil über 100 % ist nicht möglich: Einwaage, Aliquotfaktor und Verhältnis prüfen",
             "A mass fraction above 100 % is not possible: check sample mass, aliquot factor and ratio", "err")
    if p["back"] and p["blank_given"] and p["c_R"] is not None and p["V_R"] is not None:
        n0, n1 = rows[0]["n_0"], p["c_R"] * p["V_R"]
        out["n_0_nominal"] = n1
        if abs(n0 / n1 - 1) > 0.02:
            warn(f"Der Blindversuch ergibt {_n(n0, lang)} mmol Reagenz, aus c·V folgen {_n(n1, lang)} mmol. Gerechnet ist mit dem Blindversuch",
                 f"The blank run gives {_n(n0, lang)} mmol of reagent, c·V gives {_n(n1, lang)} mmol. The blank run is used")
    # ---- outliers: marked, never removed
    ot = ST.outliers([r["y"] for r in use])
    out["outliers"] = ot
    for k in ("grubbs", "dixon"):
        if ot[k]:
            ot[k]["run"] = use[ot[k]["i"]]["name"]
    said = ST.outlier_note(ot, [T("Bestimmung ", "Run ") + r["name"] for r in use], lang)
    if said:
        checks.append({"level": "warn", "text": said})
    wide = ST.scatter_note(st, p["max_rsd"], lang)
    if wide:
        checks.append({"level": "warn", "text": wide})
    off = [r["name"] for r in rows if r["off"]]
    if off:
        notes.append(T(f"Von Hand ausgeschlossen: {', '.join(off)}.", f"Excluded by hand: {', '.join(off)}."))
    if len(use) == 1:
        notes.append(T("Eine einzelne Bestimmung hat keine Standardabweichung.", "A single run has no standard deviation."))
    # ---- reference value
    ref = number(req.get("reference"), T("Sollwert", "Reference value"), lang, 0, True)
    if ref is not None:
        d = {"value": ref, "recovery": 100 * st["mean"] / ref, "diff": st["mean"] - ref, "t": None, "t_crit": st["t"], "agrees": None}
        if st["s"]:
            d["t"] = abs(st["mean"] - ref) / (st["s"] / math.sqrt(st["n"]))
            d["agrees"] = d["t"] <= st["t"]
        out["reference"] = d
    ex = _excess(p, req, use, lang, ref)
    if ex:
        out["reagents"] = ex
        for i_ex, e in enumerate(ex):
            can, names = e["can"], ", ".join(e["over"])
            if e["over"]:
                # more product than the reagent allows: the reading holds something else, so the content is too high
                if p["kind"] == "gravimetry":
                    why = (f"Die Auswaage enthält noch etwas anderes als {p['form']} (Feuchte, Salze, überschüssiges Reagenz, Mitfällung), oder eine Wägung oder "
                           "die Reagenzmenge stimmt nicht",
                           f"The weighed mass holds something other than {p['form']} (moisture, salts, excess reagent, co-precipitation), or a weighing or the "
                           "amount of reagent is wrong")
                else:
                    why = ("Prüfe Verbrauch, Blindwert und Reagenzmenge, und ob andere Stoffe mitreagieren", "Check the volumes, the blank and the amount of reagent, and whether "
                           "other substances react too")
                warn(f"Bestimmung {names}: gefunden ist mehr {p['analyte']}, als das zugegebene Reagenz umsetzen kann ({_n(e['n'], lang)} mmol {e['species']} "
                     f"reichen für {_n(can, lang)} mmol, gefunden sind bis zu {_n(e['n_max'], lang)} mmol). Das ist nicht möglich, der Gehalt ist zu gross. {why[0]}",
                     f"Run {names}: more {p['analyte']} was found than the added reagent can convert ({_n(e['n'], lang)} mmol {e['species']} are enough for "
                     f"{_n(can, lang)} mmol, up to {_n(e['n_max'], lang)} mmol were found). That is not possible, the content is too high. {why[1]}", "err")
                checks[-1]["reagent"] = i_ex                                                  # uncertainty_verdict() adds what the ± say
            elif e["factor"] is not None and e["factor"] < LOW_EXCESS:
                warn(f"{e['species']}: kaum Überschuss ({_n(e['factor'], lang, 3)}fach). Das Reagenz kann die Reaktion begrenzt haben, dann ist der Gehalt zu klein",
                     f"{e['species']}: hardly any excess ({_n(e['factor'], lang, 3)} times the need). The reagent may have limited the reaction; the content is then too low")
            if e.get("factor_ref") is not None and e["factor_ref"] < 1:
                warn(f"{e['species']}: {_n(e['n'], lang)} mmol reichen für den Sollwert nicht, nötig sind {_n(e['need_ref'], lang)} mmol. Der Gehalt wird zu klein",
                     f"{e['species']}: {_n(e['n'], lang)} mmol are not enough for the reference value, which needs {_n(e['need_ref'], lang)} mmol. The content comes out too low", "err")
    return out


def uncertainty_verdict(out: dict, i: int, ks: dict, lang: str = "de") -> None:
    """Judge "more found than reagent i can convert" with the stated uncertainties. ks: run -> (k, U) with k = amount added /
    amount needed by this run and U its expanded uncertainty (95 %). k + U < 1: certain; 1 inside k ± U: not."""
    e = out["reagents"][i]
    sure = [r for r in e["over"] if r in ks and ks[r][0] + ks[r][1] < 1]
    open_ = [r for r in e["over"] if r in ks and r not in sure]
    if not sure and not open_:
        return
    e["sure"], e["open"] = sure, open_
    f = lambda r: f"{r}: k = {_n(ks[r][0], lang, 3)} ± {_n(ks[r][1], lang, 2)}"               # noqa: E731
    said = []
    if sure:
        said.append(_t(lang, "Das gilt auch mit der Messunsicherheit", "This also holds with the measurement uncertainty") + f" ({'; '.join(map(f, sure))}).")
    if open_:
        said.append(_t(lang, "Der Unterschied liegt aber innerhalb der Messunsicherheit und ist nicht gesichert", "The difference is within the measurement uncertainty, though, and not certain") + f" ({'; '.join(map(f, open_))}).")
    for c in out["checks"]:
        if c.get("reagent") == i:
            c["text"] = c["text"].rstrip(".") + ". " + " ".join(said)
            if not sure:
                c["level"] = "warn"


def total(results: list[dict]) -> dict | None:
    """Sum of the mass fractions of different analytes in one sample, and what is left to 100 %."""
    ws = [r for r in results if r and r.get("quantity") == "w"]
    names = [r["analyte"] for r in ws]
    if len(ws) < 2 or len(set(names)) != len(names):
        return None
    s = sum(r["mean"] for r in ws)
    return {"names": names, "sum": s, "rest": 100 - s}


# ------------------------------------------------------------------------------------------------ Rechner functions
def _arg(x, fn, example):
    if not isinstance(x, str):
        raise AssayError(f"{fn}({example}) – Formeln und Gleichungen in Anführungszeichen")
    return x


def calc_gravfactor(ctx, analyte, form):
    return grav_factor(_arg(analyte, "gravfactor", '"Cl", "AgCl"'), _arg(form, "gravfactor", '"Cl", "AgCl"'))["F"]


def calc_eqratio(ctx, text, analyte, reagent):
    ex = '"Fe^2+ + Ce^4+ -> Fe^3+ + Ce^3+", "Fe", "Ce^4+"'
    return ratio(_arg(text, "eqratio", ex), _arg(analyte, "eqratio", ex), _arg(reagent, "eqratio", ex))["value"]


def register_calc_functions():
    """gravfactor("…", "…") and eqratio("…", "…", "…") in labcalc.expr."""
    from . import expr as E
    from . import units as U
    E.register_string_function("gravfactor", calc_gravfactor, 2, 2, U.D0,
                               'gravfactor("Cl", "AgCl") – gravimetrischer Faktor: Masse Analyt je Masse Auswaageform')
    E.register_string_function("eqratio", calc_eqratio, 3, 3, U.D0,
                               'eqratio("Fe^2+ + Ce^4+ -> Fe^3+ + Ce^3+", "Fe", "Ce^4+") – Stoffmengenverhältnis Analyt zu Titrant aus '
                               'den Reaktionsgleichungen (mehrere mit ; getrennt)')
