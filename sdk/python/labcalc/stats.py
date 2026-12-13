"""Kleine Statistik ohne SciPy: unvollständige Betafunktion, Student-t (Verteilung und Quantil), Ausreissertests nach
Grubbs und Dixon und die Kennzahlen einer Messreihe. Datenaufbereitung, Zugversuch, Titration und Gehaltsbestimmung
benutzen dieselben Funktionen.

Gleiche Verfahren wie in der Datenaufbereitung (DP-08): Kettenbruch für I_x(a, b) nach Press, W. H.; Teukolsky, S. A.;
Vetterling, W. T.; Flannery, B. P.: Numerical Recipes: The Art of Scientific Computing, 3. Auflage, Cambridge
University Press 2007, Abschnitt 6.4 (sources.REFS["press2007"]); Quantil durch Bisektion auf der Verteilungsfunktion
(Fehler < 1e-12).
"""
from __future__ import annotations

import math


def _betacf(a, b, x):
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(c) > 1e-300 else 1e300
        de = d * c
        h *= de
        if abs(de - 1.0) < 1e-15:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularisierte unvollständige Betafunktion I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log1p(-x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1 - x) / b


def t_cdf(t: float, df: float) -> float:
    ib = betainc(df / 2, 0.5, df / (df + t * t))
    return 1 - 0.5 * ib if t > 0 else 0.5 * ib


def _bisect(cdf, p: float, bound: float, relative: bool = False) -> float:
    lo, hi = -bound, bound
    for _ in range(300):
        mid = (lo + hi) / 2
        if cdf(mid) < p:
            lo = mid
        else:
            hi = mid
        if hi - lo < (1e-12 * max(1.0, abs(mid)) if relative else 1e-12):
            break
    return (lo + hi) / 2


def t_ppf(p: float, df: float) -> float:
    """Quantil der Student-t-Verteilung mit df Freiheitsgraden.

    NaN für p ausserhalb des offenen Intervalls (0, 1), df <= 0 oder NaN (früher kam bei p ausserhalb ± 1000
    als Zahl zurück). df = inf ist die Normalverteilung. Sehr schwere Ränder (kleines df, p nahe 0 oder 1, Quantil
    jenseits von 1000) werden mit grösserem Suchbereich gelöst, statt bei ± 1000 abzuschneiden."""
    try:
        p, df = float(p), float(df)
    except (TypeError, ValueError):
        return math.nan
    if not (0.0 < p < 1.0) or not (df > 0):
        return math.nan
    if math.isinf(df):
        return _bisect(lambda x: 0.5 * math.erfc(-x / math.sqrt(2)), p, 1e2)
    r = _bisect(lambda x: t_cdf(x, df), p, 1e3)
    if abs(r) > 1e3 - 1e-6:                      # the search interval was too small
        r = _bisect(lambda x: t_cdf(x, df), p, 1e12, relative=True)
    return r


def t_crit(p_two_sided: float, df: float) -> float:
    """Zweiseitiger kritischer Wert der Student-t-Verteilung: der Faktor k mit P(|T| <= k) = p_two_sided bei df
    Freiheitsgraden (p_two_sided = 0,95 gibt den Wert für das 95-%-Intervall, df = 10 gibt 2,228). NaN bei p_two_sided
    ausserhalb (0, 1) oder df <= 0."""
    try:
        p = float(p_two_sided)
    except (TypeError, ValueError):
        return math.nan
    if not (0.0 < p < 1.0):
        return math.nan
    return t_ppf(0.5 + p / 2.0, df)


# ----------------------------------------------------------------------------- outlier tests
class StatsError(ValueError):
    pass


def _de(x, nd=3) -> str:
    return f"{x:.{nd}g}".replace(".", ",") if isinstance(x, float) and math.isfinite(x) else str(x)


def grubbs_crit(n: int, alpha: float, sided: str = "two") -> float:
    a = alpha / (2 * n) if sided == "two" else alpha / n
    t = t_ppf(1 - a, n - 2)
    return (n - 1) / math.sqrt(n) * math.sqrt(t * t / (n - 2 + t * t))


def grubbs(x, alpha: float = 0.05, sided: str = "two", iterate: bool = True) -> list[dict]:
    """Grubbs' test (Grubbs 1969; NIST/SEMATECH e-Handbook, Grubbs' test): G = max |x − mean| / s against the critical
    value from Student's t. `sided`: two | max | min.
    `iterate` (default): the sequential procedure – the flagged value is set aside and the rest tested again with
    the same α in every step (α per step, until a step is not significant). The error rate of the whole procedure is
    not controlled at α: once a real outlier has been set aside, each further step can flag a good value with
    probability α, and masking/swamping are not controlled (ASTM E178 discusses repeated application).
    `iterate=False`: a single test of the most extreme value."""
    import numpy as np
    x = np.asarray(x, float)
    idx = np.where(np.isfinite(x))[0]
    out = []
    while idx.size >= 3:
        v = x[idx]
        m, s = v.mean(), v.std(ddof=1)
        if not s > 0:
            break
        d = v - m if sided == "max" else m - v if sided == "min" else np.abs(v - m)
        j = int(np.argmax(d))
        G, n = float(d[j] / s), idx.size
        crit = grubbs_crit(n, alpha, sided)
        if G <= crit:
            break
        out.append({"i": int(idx[j]), "G": G, "crit": crit, "n": n})
        idx = np.delete(idx, j)
        if not iterate:
            break
    return out


# Critical values of r10 for n = 3 … 10 as tabulated by Rorabacher (1991) (values as reproduced in the code since
# DP-08; the publication was not available offline, so the transcription is NOT checked against it). α is the
# TWO-SIDED level: the larger of the two end ratios is compared, P(max(Q_low, Q_high) > Q_crit) = α. An independent
# numerical computation for a normal parent (methods page, section Dixon Q; test_dixon_table_matches_null_distribution)
# reproduces the table within 0.003, except n = 4, α = 0.01 (0.926 here, ≈ 0.921 computed) – kept, not replaced.
DIXON_Q = {0.10: [0.941, 0.765, 0.642, 0.560, 0.507, 0.468, 0.437, 0.412],
           0.05: [0.970, 0.829, 0.710, 0.625, 0.568, 0.526, 0.493, 0.466],
           0.01: [0.994, 0.926, 0.821, 0.740, 0.680, 0.634, 0.598, 0.568]}
# One-sided test of a named end at level α uses the two-sided column 2α (P of both ends exceeding is 0 for Q > 0.5
# and below 10⁻⁴ otherwise for these n), so only α = 0.05, 0.025, 0.005 are tabulated one-sided.
DIXON_ONE = {0.05: 0.10, 0.025: 0.05, 0.005: 0.01}


def _alpha_key(alpha: float, table) -> float | None:
    return next((a for a in table if abs(a - alpha) < 1e-12), None)


def dixon(x, alpha: float = 0.05, sided: str = "two") -> list[dict]:
    """Dixon's Q test (r10 = gap/range; Dean & Dixon 1951, critical values Rorabacher 1991) for 3 … 10 values.
    sided="two" (default): the end with the larger ratio is tested at the two-sided α (0.10, 0.05, 0.01);
    "max" / "min": only the highest / lowest value, one-sided α (0.05, 0.025, 0.005). Other α are refused, never replaced."""
    import numpy as np
    x = np.asarray(x, float)
    idx = np.where(np.isfinite(x))[0]
    n = idx.size
    if sided not in ("two", "max", "min"):
        raise StatsError(f"Dixon: Seite „{sided}“ unbekannt (zweiseitig, nur Maximum, nur Minimum)")
    if sided == "two":
        a2 = _alpha_key(alpha, DIXON_Q)
        if a2 is None:
            raise StatsError(f"Dixon: α = {_de(float(alpha))} ist für den zweiseitigen Test nicht tabelliert "
                             f"(nur 0,10, 0,05 oder 0,01) – kein Ersatzwert")
    else:
        a1 = _alpha_key(alpha, DIXON_ONE)
        if a1 is None:
            raise StatsError(f"Dixon: α = {_de(float(alpha))} ist für den einseitigen Test nicht tabelliert "
                             f"(nur 0,05, 0,025 oder 0,005) – kein Ersatzwert")
        a2 = DIXON_ONE[a1]
    if not 3 <= n <= 10:
        raise StatsError(f"Dixon-Q-Test nur für 3 bis 10 Werte (hier {n}) – Grubbs verwenden")
    o = idx[np.argsort(x[idx], kind="stable")]
    v = x[o]
    rng = v[-1] - v[0]
    if rng <= 0:
        return []
    crit = DIXON_Q[a2][n - 3]
    lo, hi = (0, float((v[1] - v[0]) / rng)), (n - 1, float((v[-1] - v[-2]) / rng))
    if sided == "max":
        j, q = hi
    elif sided == "min":
        j, q = lo
    else:
        j, q = hi if hi[1] >= lo[1] else lo
    return [{"i": int(o[j]), "Q": q, "crit": crit, "n": n}] if q > crit else []


# ----------------------------------------------------------------------------- one series of results
def summary(values, p: float = 0.95) -> dict | None:
    """Mean, s (n − 1), relative s in %, half width of the confidence interval t(p, n − 1)·s/√n, min and max of the finite
    values. None without any value; s, rsd and ci are None below two values."""
    xs = []
    for v in values or []:
        try:
            f = float(v)
        except (TypeError, ValueError):
            continue
        if math.isfinite(f):
            xs.append(f)
    n = len(xs)
    if not n:
        return None
    mean = sum(xs) / n
    out = {"n": n, "mean": mean, "s": None, "rsd": None, "ci": None, "t": None, "min": min(xs), "max": max(xs)}
    if n >= 2:
        s = math.sqrt(sum((x - mean) ** 2 for x in xs) / (n - 1))
        t = t_crit(p, n - 1)
        out.update(s=s, t=t, ci=t * s / math.sqrt(n), rsd=(100 * s / abs(mean)) if mean else None)
    return out


def outliers(values, alpha: float = 0.05) -> dict:
    """Grubbs' test (single pass, two-sided) and Dixon's Q (3 … 10 values) of one series, with the numbers of both tests
    whether or not they flag a value: {"n", "alpha", "grubbs": {"i", "G", "crit", "flag"}, "dixon": {"i", "Q", "crit",
    "flag"}}. A test that does not apply (fewer than 3 values, no scatter, more than 10 for Dixon) is None. Nothing is
    removed; i is the position in ``values``."""
    xs = [float(v) for v in values]
    n = len(xs)
    out = {"n": n, "alpha": alpha, "grubbs": None, "dixon": None}
    if n < 3 or not all(math.isfinite(x) for x in xs):
        return out
    m = sum(xs) / n
    s = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    if not s > 1e-13 * max(abs(m), 1e-300):
        return out
    i = max(range(n), key=lambda k: abs(xs[k] - m))
    G, crit = abs(xs[i] - m) / s, grubbs_crit(n, alpha)
    out["grubbs"] = {"i": i, "G": G, "crit": crit, "flag": G > crit}
    if n <= 10 and _alpha_key(alpha, DIXON_Q) is not None:
        o = sorted(range(n), key=lambda k: xs[k])
        rng = xs[o[-1]] - xs[o[0]]
        lo, hi = (xs[o[1]] - xs[o[0]]) / rng, (xs[o[-1]] - xs[o[-2]]) / rng
        j, Q = (o[-1], hi) if hi >= lo else (o[0], lo)
        crit = DIXON_Q[_alpha_key(alpha, DIXON_Q)][n - 3]
        out["dixon"] = {"i": j, "Q": Q, "crit": crit, "flag": Q > crit}
    return out


SCATTER_MAX = 2.0                                        # %: default limit of scatter_note, a setting of Folio Lab and not taken from a standard


def scatter_note(st: dict | None, limit: float = SCATTER_MAX, lang: str = "de") -> str:
    """The sentence for replicates whose relative standard deviation is above ``limit`` in % ("" otherwise). st: n, mean, s,
    min, max as in summary(). It is the only check left for two values, where no outlier test exists."""
    if not st or not st.get("s") or not st.get("mean") or st["n"] < 2:
        return ""
    rsd, lo, hi = 100 * st["s"] / abs(st["mean"]), st["min"], st["max"]
    if rsd <= limit:
        return ""
    en = lang == "en"
    f = lambda x, d: f"{x:.{d}g}" if en else f"{x:.{d}g}".replace(".", ",")                   # noqa: E731
    by = (f"; the largest value is {f(hi / lo, 3)} times the smallest" if en else f"; der grösste Wert ist das {f(hi / lo, 3)}fache des kleinsten") if lo > 0 else ""
    two = ("" if st["n"] > 2 else " Two values do not show which of them is wrong." if en else " Aus zwei Werten geht nicht hervor, welcher falsch ist.")
    if en:
        return (f"The replicates scatter widely: relative standard deviation {f(rsd, 2)} % (limit {f(limit, 2)} %){by}. The mean is not reliable; "
                f"find the cause and repeat.{two}")
    return (f"Die Bestimmungen streuen stark: relative Standardabweichung {f(rsd, 2)} % (Grenze {f(limit, 2)} %){by}. Der Mittelwert ist nicht belastbar; "
            f"suche die Ursache und wiederhole.{two}")


def outlier_note(ot: dict | None, names, lang: str = "de") -> str:
    """The sentence for a flagged value ("" without one). names: what each value of the series is called."""
    hit = [(label, ot[k]["i"]) for k, label in (("grubbs", "Grubbs"), ("dixon", "Dixon")) if ot and ot[k] and ot[k]["flag"]]
    if not hit:
        return ""
    by = {}
    for label, i in hit:
        by.setdefault(i, []).append(label)
    if lang == "en":
        return " ".join(f"{names[i]} is an outlier according to {' and '.join(v)} (95 %). It still counts; exclude it only for a reason "
                        "found in the experiment." for i, v in by.items())
    return " ".join(f"{names[i]} ist nach {' und '.join(v)} ein Ausreisser (95 %). Der Wert zählt weiter mit; schliesse ihn nur mit einem Grund "
                    "aus dem Versuch aus." for i, v in by.items())
