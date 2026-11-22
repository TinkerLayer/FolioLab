"""Kleine Statistik ohne SciPy: unvollständige Betafunktion, Student-t (Verteilung und Quantil).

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
