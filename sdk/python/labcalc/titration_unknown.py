"""Evaluate a titration of an unknown: from the known solution, the turning point and the measured pH values to the
amount and concentration of the unknown, a full calculated curve and a ranked list of substances that fit.

Method. The turning point is taken as the equivalence point. The known solution gives the equivalents there
(n = c·z·V), so the concentration of the unknown follows for each possible step count k. Every candidate of the substance
collection (pKa values from labcalc.substances, i.e. NIST SRD 46, the IUPAC pKa data set and HSDB) is then put through the
same proton balance as the forward calculation (labcalc.acidbase, after Harris 2016), and its calculated pH at the start,
at the turning point and at the end is compared with the measured values. Candidates are ranked by the root mean square
deviation. The result is a list of substances consistent with the data, never an identification: pH values alone cannot
separate substances with similar pKa, and all strong acids (or strong bases) give the same curve.
"""
from __future__ import annotations

import math
import re

from . import acidbase as AB
from . import substances as S

GOOD, POSSIBLE, SHOWN = 0.15, 0.40, 1.00            # RMS deviation in pH units for the three ratings
CURVE_POINTS = 241
CANDIDATE_CURVES = 5
STRONG_ACIDS = ("HCl", "HBr", "HI", "HNO3", "HClO4")
STRONG_BASES = ("NaOH", "KOH", "LiOH", "Ca(OH)2", "Sr(OH)2", "Ba(OH)2")
PK_LOW, PK_HIGH = -1.5, 14.0                         # search range of the fitted pKa


def _t(lang: str, de: str, en: str) -> str:
    return en if lang == "en" else de


_SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def _pretty_formula(s: str) -> str:
    """C12H17N4OS^+ -> C₁₂H₁₇N₄OS⁺, for the candidate list on the page and in the report."""
    s = re.sub(r"\^(\d*[+-])", lambda m: m.group(1).translate(_SUP), str(s or ""))
    return re.sub(r"(?<=[A-Za-z)\]])\d+", lambda m: m.group(0).translate(_SUB), s)


def _unit(text: str) -> dict:
    """A substance at 1 mol/L in the form the pH solver takes."""
    return AB.component(text, 1.0)


def _scaled(u: dict, f: float) -> dict:
    return {**u, "strong_acid": u["strong_acid"] * f, "strong_base": u["strong_base"] * f,
            "systems": [dict(y, c=y["c"] * f) for y in u["systems"]]}


def _pair(sample: dict, c_s: float, titrant: dict, c_t: float, V0: float, kw: float):
    """pH of the mixture after V mL of titrant."""
    def at(V: float) -> float:
        total = V0 + V
        return AB.solve([_scaled(sample, c_s * V0 / total), _scaled(titrant, c_t * V / total)], kw)
    return at


def _is_base(u: dict, kw: float) -> bool | None:
    """True for a base, False for an acid, None for a substance with no acid-base effect in water."""
    if not u["strong_acid"] and not u["strong_base"] and not u["systems"]:
        return None
    p = AB.solve([_scaled(u, 0.01)], kw)
    if abs(p - kw / 2) < 0.02:
        return None
    return p > kw / 2


def _equivalents(u: dict, base: bool) -> int:
    """How many H⁺ or OH⁻ one formula unit of the known solution delivers."""
    strong = u["strong_base"] if base else u["strong_acid"]
    n = 0
    for y in u["systems"]:
        if base:
            n += sum(1 for j, pk in y["steps"].items() if j > y["h"] and pk > 2)
        else:
            n += sum(1 for j, pk in y["steps"].items() if j <= y["h"] and pk < 12)
    return max(1, int(round(strong)) + n)


def _number(v, name: str, lang: str, lo: float | None = None, hi: float | None = None, need: bool = False) -> float | None:
    if v is None or v == "":
        if need:
            raise AB.AcidBaseError(_t(lang, f"{name} fehlt", f"{name} is missing"))
        return None
    try:
        x = float(str(v).replace(",", "."))
    except ValueError:
        raise AB.AcidBaseError(_t(lang, f"{name}: keine Zahl", f"{name}: not a number"))
    if not math.isfinite(x) or (lo is not None and x <= lo) or (hi is not None and x > hi):
        raise AB.AcidBaseError(_t(lang, f"{name}: Wert ausserhalb des möglichen Bereichs", f"{name}: value out of range"))
    return x


def _list(v, name: str, lang: str, lo=None, hi=None, keep_blank: bool = False) -> list:
    """Numbers separated by semicolons. keep_blank: an empty place stays None, so the values keep their positions."""
    if v is None or v == "":
        return []
    parts = v if isinstance(v, (list, tuple)) else str(v).replace("|", ";").split(";")
    if keep_blank:
        return [None if p is None or str(p).strip() == "" else _number(p, name, lang, lo, hi) for p in parts]
    return [_number(p, name, lang, lo, hi) for p in parts if str(p).strip() != ""]


# ----------------------------------------------------------------------------- a measured series
def clean_series(points, lang: str = "de") -> list[tuple[float, float]]:
    """Measured (V in mL, pH) pairs: sorted by volume, repeats at one volume averaged, unusable rows left out."""
    by_v: dict[float, list[float]] = {}
    for row in points or []:
        try:
            V, p = float(row[0]), float(row[1])
        except (TypeError, ValueError, IndexError):
            continue
        if not (math.isfinite(V) and math.isfinite(p)) or V < 0 or not -3 < p <= 17:
            continue
        by_v.setdefault(round(V, 6), []).append(p)
    out = [(V, sum(ps) / len(ps)) for V, ps in sorted(by_v.items())]
    if len(out) < 6:
        raise AB.AcidBaseError(_t(lang, "Die Messreihe braucht mindestens 6 Punkte mit Volumen (≥ 0) und pH.",
                                  "The measured series needs at least 6 points with volume (≥ 0) and pH."))
    return out


def _slopes(series: list) -> list[float]:
    """Local slope dpH/dV by least squares over a small window (works on unevenly spaced additions)."""
    n = len(series)
    w = max(1, min(3, n // 40))
    out = []
    for i in range(n):
        part = series[max(0, i - w):min(n, i + w + 1)]
        mx = sum(p[0] for p in part) / len(part)
        my = sum(p[1] for p in part) / len(part)
        sxx = sum((p[0] - mx) ** 2 for p in part)
        out.append(sum((p[0] - mx) * (p[1] - my) for p in part) / sxx if sxx > 0 else 0.0)
    return out


def _interp(series: list, V: float) -> float:
    if V <= series[0][0]:
        return series[0][1]
    for (a, pa), (b, pb) in zip(series, series[1:]):
        if V <= b:
            return pa + (pb - pa) * (V - a) / (b - a)
    return series[-1][1]


def turning_points(series: list, rising: bool | None = None, limit: int = 4) -> list[dict]:
    """Turning points of a measured curve: maxima of |dpH/dV| that stand out from the slope on both sides, refined with a
    parabola through the three points around the maximum."""
    s = _slopes(series)
    if rising is None:
        rising = series[-1][1] >= series[0][1]
    y = [x if rising else -x for x in s]
    top = max(y)
    if top <= 0:
        return []
    typical = sorted(abs(x) for x in y)[len(y) // 2]
    span = series[-1][0] - series[0][0]
    peaks = []
    for i in range(1, len(y) - 1):
        if y[i] < y[i - 1] or y[i] < y[i + 1] or y[i] < 0.15 * top:
            continue
        # A peak must stand out from the typical slope. Measured curves with coarse additions, or with additions made
        # densely around the jump only, have a high median slope, so a tall peak (at least half the tallest) needs less;
        # the flank test below still applies. Small peaks keep the strict rule, so noise on a plateau stays out.
        if y[i] < 3 * typical and (y[i] < 0.5 * top or y[i] < 1.4 * typical):
            continue
        if min(y[:i]) > 0.5 * y[i] or min(y[i + 1:]) > 0.5 * y[i]:     # the falling slope right after the start is no turning point
            continue
        if peaks and series[i][0] - series[peaks[-1]][0] < 0.05 * span:
            if y[i] > y[peaks[-1]]:
                peaks[-1] = i
            continue
        peaks.append(i)
    kept = [i for k, i in enumerate(peaks)
            if k == 0 or min(y[peaks[k - 1]:i + 1]) <= 0.5 * min(y[peaks[k - 1]], y[i])]
    kept = sorted(sorted(kept, key=lambda i: -y[i])[:limit])
    out = []
    for i in kept:
        (x0, x1, x2), (f0, f1, f2) = (series[i - 1][0], series[i][0], series[i + 1][0]), (y[i - 1], y[i], y[i + 1])
        d = (x1 - x0) * (f1 - f2) - (x1 - x2) * (f1 - f0)
        V = x1
        if abs(d) > 1e-12:
            V = x1 - 0.5 * ((x1 - x0) ** 2 * (f1 - f2) - (x1 - x2) ** 2 * (f1 - f0)) / d
            V = min(x2, max(x0, V))
        out.append({"V": V, "pH": _interp(series, V), "slope": abs(s[i])})
    return out


def _thin(data: list, n: int) -> list:
    if len(data) <= n:
        return list(data)
    return [data[round(k * (len(data) - 1) / (n - 1))] for k in range(n)]


# ----------------------------------------------------------------------------- candidates
def _candidates(unknown_acid: bool, kw: float) -> list[dict]:
    """Forms of the collection's substances that can be titrated in this direction."""
    out = []
    if unknown_acid:
        out.append({"id": "strong-acid", "strong": True, "unit": _unit("HCl"), "steps": 1, "formula": "HCl, HBr, HI, HNO₃, HClO₄",
                    "de": "Starke einprotonige Säure", "en": "Strong monoprotic acid", "pk": [], "src": ["harris"]})
        try:
            u = _unit("H2SO4")
            out.append({"id": "h2so4", "unit": u, "steps": 2, "formula": "H₂SO₄", "de": "Schwefelsäure", "en": "Sulfuric acid",
                        "pk": [1.99], "src": ["harris", "srd46"]})
        except AB.AcidBaseError:
            pass
    else:
        out.append({"id": "strong-base", "strong": True, "unit": _unit("NaOH"), "steps": 1, "formula": "NaOH, KOH, LiOH, Ca(OH)₂, Sr(OH)₂, Ba(OH)₂",
                    "de": "Starke Base", "en": "Strong base", "pk": [], "src": ["harris"]})
    skip = {"VEXZGXHMUGYJMC-UHFFFAOYSA-N"}          # HCl is in the strong group
    for key, m in S.molecules().items():
        if key in skip or not m.get("formula"):
            continue
        try:
            s = AB.acid_system(key)
        except Exception:  # noqa: BLE001
            continue
        if not s or (s.get("key") and m.get("formula") == "H2SO4"):
            continue
        steps = {j: v["value"] for j, v in s["steps"].items()}
        js = sorted(steps)
        if js != list(range(js[0], js[-1] + 1)):
            continue
        n = s["n"]
        forms = range(js[0], js[-1] + 1) if unknown_acid else range(js[0] - 1, js[-1])
        for h in forms:
            if unknown_acid:
                usable = [j for j in js if j <= h and steps[j] < kw - 2]
                if h < n or (h > n and steps[h] < 2):    # a cation this acidic does not exist as a salt in water
                    continue
            else:
                usable = [j for j in js if j > h and steps[j] > 2]
                if h > n or (h < n and steps[h + 1] > 12.5):   # nor an anion this basic
                    continue
            if not usable:
                continue
            charge = h - n
            unit = {"text": key, "c": 1.0, "name": m.get("de") or m.get("en") or "", "key": key, "strong_acid": 0.0, "strong_base": 0.0,
                    "ions": [], "notes": [], "systems": [{"c": 1.0, "h": h, "steps": steps, "key": key, "label": m.get("formula") or "",
                                                          "charge_h": charge - h, "how": s["how"], "src": {}}]}
            used = sorted(usable, reverse=unknown_acid)
            src = sorted({str(s["steps"][j].get("source")) for j in usable if s["steps"][j].get("source")})
            out.append({"id": f"{key}:{h}", "key": key, "h": h, "charge": charge, "unit": unit, "steps": len(usable),
                        "formula": m.get("formula") or "", "de": m.get("de") or m.get("en") or key, "en": m.get("en") or m.get("de") or key,
                        "pk": [steps[j] for j in used], "src": src, "how": s["how"],
                        "T": sorted({float(s["steps"][j]["T_C"]) for j in usable if s["steps"][j].get("T_C") is not None})})
    return out


def _quick(c: dict, c_s: float, pH0: float | None, kw: float, unknown_acid: bool) -> bool:
    """A cheap test on the start pH that leaves out what cannot fit (first step only, within 1.2 pH units)."""
    if pH0 is None or not c.get("pk") or c.get("strong"):
        return True
    K = 10 ** -c["pk"][0] if unknown_acid else 10 ** (c["pk"][0] - kw)
    x = (-K + math.sqrt(K * K + 4 * K * c_s)) / 2
    est = -math.log10(max(x, 1e-14)) if unknown_acid else kw + math.log10(max(x, 1e-14))
    return abs(est - pH0) <= 1.2


# ----------------------------------------------------------------------------- generic curve through the measured points
def _generic(unknown_acid: bool, m: int, pk: list[float]) -> dict:
    steps = {j: pk[j - 1] for j in range(1, m + 1)}
    return {"text": "?", "c": 1.0, "name": "", "key": None, "strong_acid": 0.0, "strong_base": 0.0, "ions": [], "notes": [],
            "systems": [{"c": 1.0, "h": m if unknown_acid else 0, "steps": steps, "key": None, "label": "?", "charge_h": 0, "how": "", "src": {}}]}


def _misfit(at, data: list[tuple[float, float, float]]) -> float:
    s = w = 0.0
    for V, pH, weight in data:
        s += weight * (at(V) - pH) ** 2
        w += weight
    return math.sqrt(s / w) if w else 0.0


def _fit(unknown_acid: bool, m: int, build, data, start: list[float]) -> list[float]:
    """Coordinate search for the pKa values of a generic acid or base with m steps."""
    pk = list(start)

    def cost(q):
        return _misfit(build(_generic(unknown_acid, m, q)), data)

    for _ in range(3 if m > 1 else 1):
        for i in range(m):
            lo, hi = PK_LOW, PK_HIGH
            best, bx = None, pk[i]
            for k in range(32):
                x = lo + (hi - lo) * k / 31
                q = pk[:i] + [x] + pk[i + 1:]
                f = cost(q)
                if best is None or f < best:
                    best, bx = f, x
            a, b = max(lo, bx - 0.5), min(hi, bx + 0.5)
            for _g in range(14):
                x1, x2 = a + (b - a) * 0.382, a + (b - a) * 0.618
                if cost(pk[:i] + [x1] + pk[i + 1:]) <= cost(pk[:i] + [x2] + pk[i + 1:]):
                    b = x2
                else:
                    a = x1
            pk[i] = (a + b) / 2
    return pk


# ----------------------------------------------------------------------------- evaluation
def analyse(known: str, c_known, V0, Veq, pH0=None, pHeq=None, pHf=None, Vf=None, role: str = "titrant", T_C: float = 25.0,
            lang: str = "de", limit: int = 12, points=None, series_name: str = "", candidates: bool = True) -> dict:
    """Known solution, sample volume and either the key values (turning point, pH₀, pH_f) or a measured series -> curve,
    equivalents, candidates and checks.

    role "titrant": the known solution is in the burette and the sample is unknown; "sample": the known solution is in the
    flask and the unknown is titrated into it. Veq and pHeq may hold several turning points, separated by semicolons.
    points: measured [[V in mL, pH], ...]. Its turning points, pH₀ and pH_f are read from the curve unless they are typed in,
    and candidates are compared with the whole curve. candidates=False leaves out the comparison with the collection
    (used for the further runs of a replicate series, which share the candidates of the first run)."""
    role = "sample" if role == "sample" else "titrant"
    known = str(known or "").strip()
    if not known:
        raise AB.AcidBaseError(_t(lang, "Bekannte Lösung fehlt", "Known solution is missing"))
    c_k = _number(c_known, _t(lang, "Konzentration", "Concentration"), lang, 0, 50, need=True)
    V_0 = _number(V0, "V₀", lang, 0, 1e6, need=True)
    series = clean_series(points, lang) if points else None
    Veqs = _list(Veq, _t(lang, "Wendepunkt", "Turning point"), lang, 0, 1e6)
    turn_auto = False
    if not Veqs and series:
        try:
            k_base = _is_base(_unit(known), AB.pkw(25.0 if T_C is None else float(T_C)))
        except AB.AcidBaseError:
            k_base = None
        burette_base = None if k_base is None else (k_base if role == "titrant" else not k_base)
        found = turning_points(series, burette_base) or turning_points(series)
        if not found:
            raise AB.AcidBaseError(_t(lang, "In der Messreihe ist kein Wendepunkt zu erkennen. Trage ihn von Hand ein.",
                                      "No turning point can be found in the measured series. Enter it by hand."))
        Veqs, turn_auto = [round(x["V"], 4) for x in found], True
    if not Veqs:
        raise AB.AcidBaseError(_t(lang, "Wendepunkt (Volumen) fehlt", "Turning point (volume) is missing"))
    if any(b <= a for a, b in zip(Veqs, Veqs[1:])):
        raise AB.AcidBaseError(_t(lang, "Wendepunkte müssen aufsteigend sein", "Turning points must be in ascending order"))
    pHeqs = _list(pHeq, "pH", lang, -3, 17, keep_blank=True)
    if len(pHeqs) > len(Veqs):
        raise AB.AcidBaseError(_t(lang, "Mehr pH-Werte als Wendepunkte", "More pH values than turning points"))
    pHeqs += [None] * (len(Veqs) - len(pHeqs))
    p0 = _number(pH0, "pH₀", lang, -3, 17)
    pf = _number(pHf, "pH_f", lang, -3, 17)
    V_f = _number(Vf, "V_f", lang, 0, 1e6)
    if series:                                           # typed values take precedence over what the curve shows
        if p0 is None and series[0][0] <= 1e-6:
            p0 = series[0][1]
        if pf is None and V_f is None and series[-1][0] > Veqs[-1]:
            pf, V_f = series[-1][1], series[-1][0]
        if not turn_auto:
            pHeqs = [(_interp(series, V) if p is None else p) for V, p in zip(Veqs, pHeqs)]
        else:
            pHeqs = [_interp(series, V) for V in Veqs]
    T = 25.0 if T_C is None else float(T_C)
    kw = AB.pkw(T)
    if V_f is not None and V_f <= Veqs[-1] and pf is not None:
        raise AB.AcidBaseError(_t(lang, "V_f muss hinter dem letzten Wendepunkt liegen", "V_f must lie after the last turning point"))

    try:
        u_known = _unit(known)
    except AB.AcidBaseError as e:
        raise AB.AcidBaseError(_t(lang, f"Bekannte Lösung: {e}", f"Known solution: {e}"))
    known_base = _is_base(u_known, kw)
    if known_base is None:
        raise AB.AcidBaseError(_t(lang, f"„{known}“ wirkt in Wasser weder als Säure noch als Base",
                                  f"“{known}” acts neither as an acid nor as a base in water"))
    unknown_acid = known_base
    titrant_base = known_base if role == "titrant" else not known_base
    z = _equivalents(u_known, known_base)
    m = len(Veqs)

    def build_for(u_cand, c_x):
        return (_pair(u_cand, c_x, u_known, c_k, V_0, kw) if role == "titrant"
                else _pair(u_known, c_k, u_cand, c_x, V_0, kw))

    if series and turn_auto and m == 1:
        # The steepest point of a measured curve misses the equivalence point by up to a step of the additions.
        # The flat parts on both sides tell it more exactly: try nearby volumes on the same points, keep a clear improvement.
        base_V = Veqs[0]
        part = _thin([(V, p, 1.0) for V, p in series if abs(V - base_V) > 0.08 * base_V], 10)
        if len(part) >= 4:
            def builder(V_try):
                c_try = c_k * z * V_try / V_0 if role == "titrant" else c_k * z * V_0 / V_try
                return lambda u: build_for(u, c_try)
            first = builder(base_V)
            pk_start = _fit(unknown_acid, 1, first, part, [4.5 if unknown_acid else 9.0])[0]
            start_rms = _misfit(first(_generic(unknown_acid, 1, [pk_start])), part)

            def trial(V_try):                            # the pKa moves little with the volume: a short search around it
                build = builder(V_try)
                cost = lambda x: _misfit(build(_generic(unknown_acid, 1, [x])), part)    # noqa: E731
                a, b = max(PK_LOW, pk_start - 0.6), min(PK_HIGH, pk_start + 0.6)
                for _g in range(7):
                    x1, x2 = a + (b - a) * 0.382, a + (b - a) * 0.618
                    if cost(x1) <= cost(x2):
                        b = x2
                    else:
                        a = x1
                return cost((a + b) / 2)
            best_rms, best_V = start_rms, base_V
            for q in range(-5, 6):
                if q:
                    f = trial(base_V * (1 + q / 100))
                    if f < best_rms:
                        best_rms, best_V = f, base_V * (1 + q / 100)
            if best_rms < 0.8 * start_rms:
                Veqs = [round(best_V, 4)]
                pHeqs = [_interp(series, Veqs[0])]

    E1 = c_k * z * Veqs[0] if role == "titrant" else c_k * z * V_0     # mmol of equivalents at the first turning point
    conc = (lambda k: E1 / (k * V_0)) if role == "titrant" else (lambda k: E1 / (k * Veqs[0]))
    notes, checks = [], []

    # the end point: from its volume, or from pH_f when the volume was not given
    derived_Vf = False
    if pf is not None and V_f is None:
        if role == "titrant" and (u_known["strong_base"] or u_known["strong_acid"]):
            x = 10 ** (pf - kw) if known_base else 10 ** -pf
            cz = c_k * z
            if x >= cz:
                checks.append({"level": "err", "text": _t(lang, f"pH_f = {_c(pf, lang)} wird mit dieser Lösung nicht erreicht: sie ist selbst weniger {'basisch' if known_base else 'sauer'}.",
                                                          f"pH_f = {_c(pf, lang)} cannot be reached with this solution: it is itself less {'basic' if known_base else 'acidic'}.")})
                pf = None
            else:
                V_f = (cz * Veqs[-1] + x * V_0) / (cz - x)
                derived_Vf = True
                notes.append(_t(lang, f"V_f = {_c(V_f, lang, 2)} mL aus pH_f und dem Überschuss der bekannten Lösung berechnet; pH_f prüft die Kandidaten daher nicht.",
                                f"V_f = {_c(V_f, lang, 2)} mL calculated from pH_f and the excess of the known solution; pH_f therefore does not test the candidates."))
        else:
            notes.append(_t(lang, "Ohne V_f wird pH_f nicht verwendet.", "Without V_f, pH_f is not used."))
            pf = None
    V_end = series[-1][0] if series else max(V_f or 0.0, 2 * Veqs[-1])

    # what the measured values themselves say
    data = []
    if series:
        # the jump itself is left out: there a tiny volume error is a large pH error
        steady = [(V, p, 1.0) for V, p in series if all(abs(V - e) > 0.04 * e for e in Veqs)]
        data = _thin(steady, 40)
    else:
        if p0 is not None:
            data.append((0.0, p0, 1.0))
        for V, p in zip(Veqs, pHeqs):
            if p is not None:
                data.append((V, p, 1.0))
        if pf is not None and not derived_Vf:
            data.append((V_f, pf, 0.5))                  # far past the turning point, little about the unknown itself
    coarse = _thin(data, 8)                              # first pass over the collection
    fit_data = _thin(data, 12)

    rising = titrant_base
    if series and (series[-1][1] > series[0][1]) != rising:
        checks.append({"level": "err", "text": _t(lang, f"Die Messreihe {'fällt' if rising else 'steigt'}, mit {'einer Base' if rising else 'einer Säure'} in der Bürette muss der pH aber {'steigen' if rising else 'fallen'}. Prüfe, was in der Bürette war.",
                                                  f"The measured series {'falls' if rising else 'rises'}, but with {'a base' if rising else 'an acid'} in the burette the pH must {'rise' if rising else 'fall'}. Check what was in the burette.")})
    seq = [("pH₀", p0)] + [(f"pH(V={_c(V, lang, 2)})", p) for V, p in zip(Veqs, pHeqs)] + [("pH_f", pf)]
    seq = [(a, b) for a, b in seq if b is not None]
    for (a, x), (b, y) in zip(seq, seq[1:]):
        if (y <= x) if rising else (y >= x):
            checks.append({"level": "err", "text": _t(lang, f"{a} und {b} passen nicht zur Richtung: mit {'einer Base' if rising else 'einer Säure'} in der Bürette muss der pH {'steigen' if rising else 'fallen'}.",
                                                      f"{a} and {b} contradict the direction: with {'a base' if rising else 'an acid'} in the burette the pH must {'rise' if rising else 'fall'}.")})
    if role == "titrant" and p0 is not None:
        ceq = E1 / V_0
        limit_pH = -math.log10(ceq) if unknown_acid else kw + math.log10(ceq)
        if (unknown_acid and p0 < limit_pH - 0.2) or (not unknown_acid and p0 > limit_pH + 0.2):
            checks.append({"level": "err", "text": _t(lang, f"pH₀ = {_c(p0, lang)} ist extremer als selbst eine vollständig dissoziierte Probe dieser Stoffmenge (pH {_c(limit_pH, lang)}). Prüfe V₀, c und den Wendepunkt.",
                                                      f"pH₀ = {_c(p0, lang)} is more extreme than even a fully dissociated sample of this amount (pH {_c(limit_pH, lang)}). Check V₀, c and the turning point.")})
    if role == "titrant" and (u_known["strong_base"] or u_known["strong_acid"]):
        for V, p in zip(Veqs[:1], pHeqs[:1]):
            if p is None or m > 1:                       # with several turning points the first one may lie on either side
                continue
            if unknown_acid and p < kw / 2 - 0.6:
                checks.append({"level": "warn", "text": _t(lang, f"Am Wendepunkt liegt der pH ({_c(p, lang)}) im Sauren. Beim ersten Äquivalenzpunkt einer Säure mit starker Base ist das nur bei mehrprotonigen Säuren möglich.",
                                                           f"The pH at the turning point ({_c(p, lang)}) is acidic. At a first equivalence point of an acid with a strong base this is only possible for polyprotic acids.")})
            if not unknown_acid and p > kw / 2 + 0.6:
                checks.append({"level": "warn", "text": _t(lang, f"Am Wendepunkt liegt der pH ({_c(p, lang)}) im Basischen. Beim ersten Äquivalenzpunkt einer Base mit starker Säure ist das nur bei mehrwertigen Basen möglich.",
                                                           f"The pH at the turning point ({_c(p, lang)}) is basic. At a first equivalence point of a base with a strong acid this is only possible for polyvalent bases.")})

    # generic curve through the measurements
    c_gen = conc(1)                                      # the first turning point is the first step of the generic substance

    def build_generic(u):
        return build_for(u, c_gen)

    est = 4.5 if unknown_acid else 9.0
    if p0 is not None and role == "titrant":
        h0 = 10 ** -p0 if unknown_acid else 10 ** (p0 - kw)
        if c_gen > h0 * 1.02:
            K = h0 * h0 / (c_gen - h0)
            est = -math.log10(K) if unknown_acid else kw + math.log10(K)
        else:
            est = PK_LOW if unknown_acid else PK_HIGH
    # step j of an acid with m protons: j = m goes first (lowest pKa); of a base: j = 1 goes first (highest pKa)
    guess = [max(PK_LOW, min(PK_HIGH, est + 2.5 * (m - 1 - i) if unknown_acid else est - 2.5 * i)) for i in range(m)]
    pk_fit = _fit(unknown_acid, m, build_generic, fit_data, guess) if data else guess
    at_fit = build_generic(_generic(unknown_acid, m, pk_fit))
    fit_rms = _misfit(at_fit, data) if data else None
    pts = []
    for k in range(CURVE_POINTS):
        V = V_end * k / (CURVE_POINTS - 1)
        pts.append([round(V, 5), round(at_fit(V), 4)])
    strong_like = bool(data) and all(x <= PK_LOW + 0.3 for x in pk_fit) if unknown_acid else bool(data) and all(x >= PK_HIGH - 0.3 for x in pk_fit)
    if data and fit_rms is not None and fit_rms > 0.5:
        checks.append({"level": "warn", "text": _t(lang, f"Auch eine frei angepasste Säure oder Base trifft die Messwerte nur auf ±{_c(fit_rms, lang)} pH. Die Angaben passen vermutlich nicht zusammen (Mischung, Einheit, Ablesefehler).",
                                                   f"Even a freely fitted acid or base matches the measured values only to ±{_c(fit_rms, lang)} pH. The inputs probably do not belong together (mixture, unit, reading error).")})

    # candidates
    rows, tested = [], 0
    if data and candidates:
        for cand in _candidates(unknown_acid, kw):
            best = None
            for k in range(1, cand["steps"] + 1):
                if k + m - 1 > cand["steps"]:
                    break
                c_x = conc(k)
                if role == "titrant" and not _quick(cand, c_x, p0, kw, unknown_acid):
                    continue
                tested += 1
                try:
                    at = build_for(cand["unit"], c_x)
                    rms = _misfit(at, coarse)
                    span = 0.05 * Veqs[0]
                    jump = abs(at(Veqs[0] + span) - at(Veqs[0] - span))
                except AB.AcidBaseError:
                    continue
                score = math.sqrt(rms * rms + (0.25 ** 2 if jump < 0.6 else 0.0))
                if best is None or score < best["score"]:
                    best = {"k": k, "c": c_x, "rms": rms, "score": score, "jump": jump, "at": at}
            if best is None or best["score"] > SHOWN * 1.5:
                continue
            at = best.pop("at")
            best["_cand"], best["_at"] = cand, at
            rows.append(best)
        rows.sort(key=lambda r: r["score"])
        first_pass, rows = rows[:40], []
        for best in first_pass:                          # the closest ones against all measured points
            cand, at = best.pop("_cand"), best.pop("_at")
            if len(data) > len(coarse):
                best["rms"] = _misfit(at, data)
                best["score"] = math.sqrt(best["rms"] ** 2 + (0.25 ** 2 if best["jump"] < 0.6 else 0.0))
            if best["score"] > SHOWN:
                continue
            pred = {"pH0": at(0.0), "pHeq": [at(V) for V in Veqs], "pHf": at(V_f) if V_f is not None else None}
            rows.append({"id": cand["id"], "key": cand.get("key"), "name": cand["en"] if lang == "en" else cand["de"],
                         "formula": _pretty_formula(cand["formula"]), "strong": bool(cand.get("strong")), "form": _form(cand, lang),
                         "pKa": [round(x, 3) for x in cand["pk"]], "src": cand.get("src") or [], "T": cand.get("T") or [],
                         "k": best["k"], "c": best["c"], "rms": best["rms"], "score": best["score"], "jump": best["jump"],
                         "weak_jump": best["jump"] < 0.6, "pred": pred,
                         "d_pH0": None if p0 is None else pred["pH0"] - p0,
                         "d_pHeq": [None if p is None else q - p for p, q in zip(pHeqs, pred["pHeq"])],
                         "d_pHf": None if pf is None or derived_Vf or pred["pHf"] is None else pred["pHf"] - pf,
                         "_unit": cand["unit"]})
    rows.sort(key=lambda r: r["score"])
    strong = next((r for r in rows if r["strong"]), None)
    if strong and strong is not rows[0] and strong["score"] <= rows[0]["score"] + 0.05:
        rows.remove(strong)                              # within the noise, the simplest explanation goes first
        rows.insert(0, strong)
    rows = rows[:max(1, int(limit))]
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["rating"] = "good" if r["score"] <= GOOD else "possible" if r["score"] <= POSSIBLE else "weak"
        r["rating_text"] = {"good": _t(lang, "passt", "fits"), "possible": _t(lang, "möglich", "possible"),
                            "weak": _t(lang, "schwach", "weak")}[r["rating"]]
    for r in rows[:CANDIDATE_CURVES]:
        at = build_for(r["_unit"], r["c"])
        r["curve"] = [[round(V_end * k / 120, 4), round(at(V_end * k / 120), 3)] for k in range(121)]
    for r in rows:
        r.pop("_unit", None)

    if not candidates:
        message = ""
    elif not data:
        message = _t(lang, "Für einen Stoffvorschlag fehlt mindestens ein pH-Wert (pH₀, pH am Wendepunkt, pH_f mit V_f oder eine Messreihe).",
                     "To suggest substances at least one pH value is needed (pH₀, pH at the turning point, pH_f with V_f, or a measured series).")
    elif not rows:
        message = _t(lang, "Kein Stoff der Sammlung passt zu diesen Werten.", "No substance in the collection fits these values.")
    elif rows[0]["rating"] == "weak":
        message = _t(lang, "Kein Stoff passt gut; die Liste nennt die nächsten.", "No substance fits well; the list shows the closest.")
    else:
        same = sum(1 for r in rows if r["score"] <= rows[0]["score"] + 0.05)
        message = (_t(lang, f"{same} Kandidaten sind mit diesen Werten nicht zu unterscheiden.",
                      f"{same} candidates cannot be told apart with these values.") if same > 1 else "")

    eq_rows = []
    bounds = [0.0] + Veqs + [V_end]
    for i, V in enumerate(Veqs):
        # a pH read off the steep part at an automatically found volume is no measurement of the turning point
        e = {"V": V, "pH": at_fit(V), "measured": None if turn_auto else pHeqs[i]}
        e["indicators"] = AB._indicator_fit(at_fit, V, bounds[i], bounds[i + 2])
        eq_rows.append(e)

    used_src = sorted({s for r in rows for s in r["src"]})
    refs = list(dict.fromkeys(AB.REFS + used_src + (["kell1975"] if T != 25 else [])))
    titrant_label = known if role == "titrant" else _t(lang, "Unbekannte", "Unknown")
    return {"mode": "unknown", "points": pts, "equivalence": eq_rows, "V0": V_0, "c_t": c_k if role == "titrant" else conc(1),
            "titrant": titrant_label, "T_C": T, "pKw": kw, "indicator_refs": ["harris"], "refs": refs,
            "notes": notes + [n for n in u_known["notes"]],
            "unknown": {
                "role": role, "known": known, "c_known": c_k, "z_known": z, "unknown_type": "acid" if unknown_acid else "base",
                "titrant_base": titrant_base, "V_turn": Veqs, "pH_turn": pHeqs, "pH0": p0, "pHf": pf, "Vf": V_f, "Vf_derived": derived_Vf,
                "V_end": V_end, "n_eq": E1, "c_eq": E1 / V_0 if role == "titrant" else E1 / Veqs[0],
                "c_by_steps": [{"k": k, "c": conc(k)} for k in range(1, 4)],
                "pKa_fit": [round(x, 3) for x in (reversed(pk_fit) if unknown_acid else pk_fit)], "fit_rms": fit_rms, "strong_like": strong_like, "steps_fit": m,
                "checks": checks, "candidates": rows, "tested": tested, "message": message,
                "series": [[round(a, 4), round(b, 4)] for a, b in _thin(series, 400)] if series else None,
                "series_name": str(series_name or "")[:120], "series_n": len(series) if series else 0, "turn_auto": turn_auto,
                "compared": len(data),
                "half": [{"V": (a + b) / 2, "pH": _interp(series, (a + b) / 2)} for a, b in zip([0.0] + Veqs, Veqs)] if series else [],
                "caveat": _t(lang, "Vorschläge aus dem Vergleich mit Literatur-pKa, keine Identifikation. Stoffe mit ähnlichem pKa und alle starken Säuren bzw. Basen lassen sich so nicht trennen.",
                             "Suggestions from a comparison with literature pKa, not an identification. Substances with similar pKa, and all strong acids or bases, cannot be separated this way."),
            }}


def _form(c: dict, lang: str) -> str:
    q = c.get("charge")
    if not q:
        return ""
    if q < 0:
        return _t(lang, f"als Salz, Anion {abs(q) if abs(q) > 1 else ''}−", f"as salt, anion {abs(q) if abs(q) > 1 else ''}−")
    return _t(lang, f"als Salz, Kation {q if q > 1 else ''}+", f"as salt, cation {q if q > 1 else ''}+")


def _c(x: float, lang: str, nd: int = 2) -> str:
    s = f"{x:.{nd}f}"
    return s if lang == "en" else s.replace(".", ",")
