"""Bibliothekssuche und Mischungsanalyse.

Trefferqualität (HQI, 0–100, 100 = deckungsgleich), berechnet nur im gemeinsamen, gewählten Bereich:
  corr     Korrelation:            HQI = 100 · r²   (r: Pearson-Korrelation, negative r zählen als 0)
  euclid   Euklidischer Abstand:   HQI = 100 · (1 − d²/2) der auf Länge 1 normierten Spektren (= Kosinus)
  dcorr    1. Ableitung, Korrelation;  deuclid  1. Ableitung, euklidisch (betonen Bandenlagen, unempfindlich
           gegen Basislinien)
  peaks    Peaksuche: Anteil der Banden, die sich innerhalb der Toleranz entsprechen (beidseitig gewichtet); Banden
           von Probe und Referenz werden mit denselben Parametern gesucht (PEAK_PARAMS, auch dasselbe S/N-Kriterium)
Deckt eine Referenz den gewählten Bereich nur teilweise ab, sinkt der HQI anteilig (unter 90 % Abdeckung).
Steht dasselbe Spektrum in zwei mitgelieferten Bibliotheken, zählt es einmal (repeats).

Mischungen: Für jede Teilmenge von 1 bis K (Standard 3, höchstens 4) Kandidaten wird das Spektrum als gewichtete
Summe der Referenzen mit freiem Achsenabschnitt angepasst; die Gewichte müssen positiv sein. Gelöst wird je Teilmenge
das NNLS-Problem (nicht-negative kleinste Quadrate, Problemstellung nach Lawson & Hanson 1974) exakt durch Aufzählen
aller Trägermengen (vollständige Suche über Teilmengen, nicht der aktive-Mengen-Algorithmus von Lawson & Hanson).
HQI = 100 · R² der Anpassung. Die Anteile sind Flächenanteile: Anteil der Komponente an der Fläche des angepassten,
normierten Absorbanzspektrums (spektraler Beitrag), keine Massen- oder Volumenanteile.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
from labnum import moving_mean, nnls_small

from .library import GRID, Library, deriv

ALGOS = {
    "corr": ("Korrelation", "Correlation"),
    "euclid": ("Euklidischer Abstand", "Euclidean distance"),
    "dcorr": ("1. Ableitung, Korrelation", "First derivative, correlation"),
    "deuclid": ("1. Ableitung, euklidisch", "First derivative, Euclidean"),
    "peaks": ("Peaksuche", "Peak search"),
}
DEFAULT_EXCLUDE = [[2400.0, 2280.0]]          # CO₂

# Peaksuche: Banden zweier Spektren entsprechen sich, wenn |Δν̃| ≤ PEAK_TOL + PEAK_TOL_REL · ν̃ (6 cm⁻¹ + 0,4 %, also
# ≈ 8 cm⁻¹ bei 500, 10 bei 1000, 18 bei 3000 cm⁻¹). Mit der Wellenzahl wachsend, weil Banden oberhalb 2800 cm⁻¹ (O–H,
# N–H, C–H) breiter sind und ihre Lage stärker von Wasserstoffbrücken und Probenzustand abhängt. Ohne externe Quelle.
PEAK_TOL, PEAK_TOL_REL = 6.0, 0.004
# gleiche Bandensuche für Probe und Referenz (Prominenz 1,5 %, Abstand 6 cm⁻¹, höchstens 40, S/N ≥ 10)
PEAK_PARAMS = {"prominence": 1.5, "distance": 6, "max": 40, "snr": 10.0}


def peak_tolerance(x) -> np.ndarray:
    return PEAK_TOL + PEAK_TOL_REL * np.asarray(x, float)


def region_mask(include=None, exclude=None) -> np.ndarray:
    inc = [r for r in (include or []) if r and len(r) == 2]
    m = np.zeros(len(GRID), bool) if inc else np.ones(len(GRID), bool)
    for a, b in inc:
        lo, hi = sorted((float(a), float(b)))
        m |= (GRID >= lo) & (GRID <= hi)
    for r in exclude or []:
        if r and len(r) == 2:
            lo, hi = sorted((float(r[0]), float(r[1])))
            m &= ~((GRID >= lo) & (GRID <= hi))
    return m


def _scores(q: np.ndarray, L: np.ndarray, mask: np.ndarray, kind: str, mats=None):
    """HQI und Abdeckung für alle Zeilen von L, je Zeile im gemeinsamen belegten Bereich.

    mats: (L0, W, L0²) aus Library.mats(); dann nur Matrix-Vektor-Produkte, ohne Kopien der ganzen Bibliothek."""
    wq = np.isfinite(q) & mask
    nq = int(wq.sum())
    if nq < 10 or not len(L):
        return np.zeros(len(L)), np.zeros(len(L))
    if mats is None:
        W = np.isfinite(L)
        L0 = np.where(W, L, 0).astype(np.float32)
        mats = (L0, W.astype(np.float32), L0 * L0)
    L0, Wf, L2 = mats
    m = wq.astype(np.float32)
    q0 = np.where(wq, q, 0.0).astype(np.float32)
    n = (Wf @ m).astype(np.float64)
    sql = (L0 @ q0).astype(np.float64)
    sqq = (Wf @ (q0 * q0)).astype(np.float64)
    sll = (L2 @ m).astype(np.float64)
    with np.errstate(invalid="ignore", divide="ignore"):
        if kind == "corr":
            sq = (Wf @ q0).astype(np.float64)
            sl = (L0 @ m).astype(np.float64)
            cov = sql - sq * sl / n
            vq = sqq - sq * sq / n
            vl = sll - sl * sl / n
            r = cov / np.sqrt(vq * vl)
            hqi = 100 * np.clip(np.nan_to_num(r), 0, 1) ** 2
        else:
            cos = sql / np.sqrt(sqq * sll)
            hqi = 100 * np.clip(np.nan_to_num(cos), 0, 1)
    cov_frac = n / nq
    hqi = hqi * np.minimum(1.0, cov_frac / 0.9)
    hqi[n < 10] = 0
    return hqi, cov_frac


def _peak_scores(q: np.ndarray, lib: Library, mask: np.ndarray):
    from . import peaks as PK
    v = np.isfinite(q) & mask
    p = PK.find(GRID[v], np.nan_to_num(q[v]).astype(float), "A", PEAK_PARAMS)
    qx = np.array([a["x"] for a in p])
    qw = np.array([a["rel"] for a in p])
    lo, hi = GRID[v].min(), GRID[v].max()
    out = np.zeros(len(lib.entries))
    cover = np.ones(len(lib.entries))
    if not len(qx):
        return out, cover
    for i, (lx, lw) in enumerate(lib.peaklists()):
        lx, lw = np.asarray(lx), np.asarray(lw)
        sel = (lx >= lo) & (lx <= hi) & mask[np.clip(np.searchsorted(GRID, lx), 0, len(GRID) - 1)] if len(lx) else []
        lx, lw = (lx[sel], lw[sel]) if len(lx) else (lx, lw)
        if not len(lx):
            continue
        dq = np.abs(qx[:, None] - lx[None, :])
        tq = peak_tolerance(qx[:, None])
        mq = (dq <= tq).any(1)
        ml = (dq <= tq).any(0)
        a = float((qw * mq).sum() / qw.sum())
        b = float((lw * ml).sum() / lw.sum())
        out[i] = 100 * np.sqrt(a * b)
    return out, cover


def lib_scores(q: np.ndarray, lib: Library, mask: np.ndarray, algo: str):
    if algo == "peaks":
        return _peak_scores(q, lib, mask)
    if algo in ("dcorr", "deuclid"):
        return _scores(deriv(q), lib.D, mask, "corr" if algo == "dcorr" else "euclid", lib.mats("D"))
    return _scores(q, lib.G, mask, algo, lib.mats("G"))


def repeats(libs: list[Library]) -> list[list[bool]]:
    """Je Bibliothek und Eintrag: True, wenn dasselbe Spektrum desselben Stoffs schon in einer früheren steht.

    Nur mitgelieferte Bibliotheken: Die vollständige Open-Specy-Bibliothek und ihr nachgeladener Teil überschneiden
    sich. Eigene Einträge werden nie übergangen, auch nicht als Kopie einer mitgelieferten Referenz."""
    seen, out = set(), []
    for lib in libs:
        keys = lib.spectrum_keys()
        out.append([k is not None and k in seen for k in keys])
        seen.update(k for k in keys if k is not None)
    return out


def search(q: np.ndarray, libs: list[Library], algo: str = "corr", include=None, exclude=None, n: int = 25,
           category: str | None = None, n_overlay: int = 10, collapse: bool = False) -> dict:
    """collapse: je Stoff (Eintragsfeld "group", sonst je Eintrag) nur den besten Treffer zeigen; "similar" zählt
    die weiteren Spektren desselben Stoffs unter den Treffern."""
    mask = region_mask(include, exclude)
    hits = []
    rep = repeats(libs)
    for lib, skip in zip(libs, rep):
        if not lib.entries:
            continue
        hqi, cov = lib_scores(q, lib, mask, algo)
        for i, e in enumerate(lib.entries):
            if skip[i] or (category and e.get("category") != category):
                continue
            hits.append({"lib": lib.id, "lib_name": lib.name, "id": e["id"], "name": e["name"],
                         "category": e.get("category", ""), "cas": e.get("cas", ""), "source": e.get("source", ""),
                         "comment": e.get("comment", ""), **lib.cite_fields(e),
                         "hqi": round(float(hqi[i]), 2), "coverage": round(float(min(1.0, cov[i])), 3), "_i": i, "_lib": lib,
                         "_g": lib.substance_key(e)})
    hits.sort(key=lambda h: -h["hqi"])
    if collapse:
        best, out = {}, []
        for h in hits:
            g = h["_g"]
            if g in best:
                best[g]["similar"] += 1
                continue
            h["similar"] = 0
            best[g] = h
            out.append(h)
        hits = out
    hits = hits[:n]
    for h in hits:
        h.pop("_g", None)
    wq = np.isfinite(q) & mask
    for k, h in enumerate(hits):
        lib, i = h.pop("_lib"), h.pop("_i")
        if k < n_overlay:
            h["y"] = scaled_overlay(q, lib.G[i], wq)
    for k, h in enumerate(hits):
        h["rank"] = k + 1
    return {"algo": algo, "hits": hits, "mask": mask, "query": q, "repeated": any(any(r) for r in rep)}


def scaled_overlay(q: np.ndarray, l: np.ndarray, wq: np.ndarray) -> np.ndarray:
    """Referenz auf die Höhe des Suchspektrums gebracht (kleinste Quadrate im gemeinsamen Bereich)."""
    m = wq & np.isfinite(l)
    if m.sum() < 5:
        return l
    a = float(np.dot(q[m], l[m]) / (np.dot(l[m], l[m]) or 1.0))
    return (l * a).astype(np.float32)


# ----------------------------------------------------------------------------- Mischungen
def _gkey(c):
    lib, i = c[1], c[2]
    return lib.substance_key(lib.entries[i])


def _distinct(cands, k):
    """Die besten k Kandidaten, je Stoff nur einer (sonst füllen zehn PE-Spektren die ganze Auswahl)."""
    out, seen = [], set()
    for c in cands:
        g = _gkey(c)
        if g in seen:
            continue
        seen.add(g)
        out.append(c)
        if len(out) >= k:
            break
    return out


WEAK_FIT_HQI = 80.0          # below this R² (as HQI) the fit counts as weak (rule of thumb of this module, not from a standard)
UNEXPLAINED_REL = 0.15       # a smoothed residual above this share of the sample's range is an unexplained band (same)


def doubt_warnings(components: list[dict]) -> list[dict]:
    """The notes on doubtful references among the components, each with the name of its reference."""
    return [{"kind": "doubtful_reference", "de": f"{c['name']}: {c['doubt']['de']}", "en": f"{c['name']}: {c['doubt']['en']}"}
            for c in components if c.get("doubt")]


def fit_warnings(x: np.ndarray, y: np.ndarray, res: np.ndarray, hqi: float) -> list[dict]:
    """Quality notes for one mixture fit: weak fit overall, and a band of the sample the references leave unexplained.

    x, y: grid and sample in the fitted range; res: residual there (sample minus fit). The two limits are rules of thumb of
    this module (WEAK_FIT_HQI, UNEXPLAINED_REL); they are stated in the report text."""
    out = []
    if hqi < WEAK_FIT_HQI:
        out.append({"kind": "weak_fit",
                    "de": f"Schwache Anpassung (HQI {hqi:.0f} < {WEAK_FIT_HQI:.0f}): die Referenzen erklären das Spektrum nur teilweise; "
                          "die Anteile sind unsicher.",
                    "en": f"Weak fit (HQI {hqi:.0f} < {WEAK_FIT_HQI:.0f}): the references explain the spectrum only in part; "
                          "the shares are uncertain."})
    rng = float(np.ptp(y)) if len(y) else 0.0
    if rng > 0 and len(res) >= 9:
        sm = moving_mean(np.asarray(res, float), 9)
        i = int(np.argmax(sm))
        if sm[i] > UNEXPLAINED_REL * rng:
            out.append({"kind": "unexplained", "at": float(x[i]), "rel": float(sm[i] / rng),
                        "de": f"Unerklärter Rest bei etwa {x[i]:.0f} cm⁻¹ ({100 * sm[i] / rng:.0f} % des Wertebereichs): "
                              "eine Bande der Probe fehlt in den gewählten Referenzen.",
                        "en": f"Unexplained residual near {x[i]:.0f} cm⁻¹ ({100 * sm[i] / rng:.0f} % of the range): "
                              "a band of the sample is missing in the chosen references."})
    return out


def mixture(q: np.ndarray, libs: list[Library], include=None, exclude=None, max_components: int = 3,
            pool: int = 24, top: int = 8) -> dict:
    mask = region_mask(include, exclude)
    wq = np.isfinite(q) & mask
    # Kandidaten: beste Einzeltreffer plus beste Treffer für den Rest nach Abzug des besten Einzeltreffers
    cands = []
    rep = repeats(libs)
    for lib, skip in zip(libs, rep):
        if not lib.entries:
            continue
        hqi, cov = _scores(q, lib.G, mask, "corr", lib.mats("G"))
        for i in range(len(lib.entries)):
            if cov[i] >= 0.9 and not skip[i]:
                cands.append((float(hqi[i]), lib, i))
    if not cands:
        return {"combos": [], "note": "Keine Referenz deckt den Bereich des Spektrums ab."}
    cands.sort(key=lambda c: -c[0])
    chosen = _distinct(cands, pool)
    best = chosen[0]
    l0 = best[1].G[best[2]]
    m0 = wq & np.isfinite(l0)
    a = float(np.dot(q[m0], l0[m0]) / (np.dot(l0[m0], l0[m0]) or 1))
    resid = np.where(np.isfinite(l0), q - a * l0, q)
    resid = np.clip(resid, 0, None).astype(np.float32)
    seen = {_gkey(c) for c in chosen}
    rc = []
    for lib, skip in zip(libs, rep):
        if not lib.entries:
            continue
        hqi, cov = _scores(resid, lib.G, mask, "corr", lib.mats("G"))
        for i in range(len(lib.entries)):
            if cov[i] >= 0.9 and not skip[i] and _gkey((0, lib, i)) not in seen:
                rc.append((float(hqi[i]), lib, i))
    rc.sort(key=lambda c: -c[0])
    chosen += _distinct(rc, max(4, pool // 3))
    X = np.array([c[1].G[c[2]] for c in chosen], dtype=np.float64)
    m = wq & np.all(np.isfinite(X), axis=0)
    if m.sum() < 20:
        return {"combos": [], "note": "Zu wenig gemeinsamer Bereich."}
    y = q[m].astype(np.float64)
    Xm = X[:, m]
    yc = y - y.mean()
    Xc = Xm - Xm.mean(1, keepdims=True)
    Gm = Xc @ Xc.T
    bm = Xc @ yc
    sst = float(yc @ yc) or 1.0
    k_max = max(1, min(int(max_components), 4))
    P = len(chosen)
    if k_max == 4:
        P = min(P, 16)
    results = []
    for k in range(1, k_max + 1):
        for S in combinations(range(P), k):
            S = list(S)
            w, gain = nnls_small(Gm[np.ix_(S, S)], bm[S])
            if np.count_nonzero(w) != k:
                continue
            r2 = gain / sst
            results.append((100 * r2, S, w))
    # nach Wertung mit Sparsamkeitsabzug sortieren, bevor gekürzt wird; sonst verdrängen viele "beste Paare + x"
    # mit minimal höherem HQI die eigentliche Lösung aus der Liste
    results.sort(key=lambda t: -(t[0] - 2.0 * (len(t[1]) - 1)))
    combos, seen_sets = [], set()
    for hqi, S, w in results:
        key = frozenset(S)
        if key in seen_sets:
            continue
        seen_sets.add(key)
        comps = []
        for j, wj in zip(S, w):
            lib, i = chosen[j][1], chosen[j][2]
            comps.append({"lib": lib.id, "lib_name": lib.name, "id": lib.entries[i]["id"], "name": lib.entries[i]["name"],
                          "source": lib.entries[i].get("source", ""), **lib.cite_fields(lib.entries[i]),
                          "weight": float(wj), "_j": j})
        # Flächenanteil (spektraler Beitrag): Anteil der Komponente an der Fläche der angepassten Summe der normierten
        # Referenzen im gemeinsamen Bereich – keine Massen- oder Volumenanteile
        tot = sum(c["weight"] * float(np.sum(np.clip(Xm[c["_j"]], 0, None))) for c in comps) or 1.0
        for c in comps:
            c["frac"] = c["weight"] * float(np.sum(np.clip(Xm[c.pop("_j")], 0, None))) / tot
            c["frac_kind"] = "area"
        combos.append({"hqi": round(hqi, 2), "n": len(S), "components": comps, "_S": S, "_w": w})
        if len(combos) >= top * 3:
            break
    # Mehr Komponenten nur, wenn sie spürbar besser passen (Sparsamkeit)
    for c in combos:
        c["score"] = c["hqi"] - 2.0 * (c["n"] - 1)
    combos.sort(key=lambda c: -c["score"])
    combos = combos[:top]
    for c in combos:
        S, w = c.pop("_S"), c.pop("_w")
        comp_full = []
        for j, wj in zip(S, w):
            comp_full.append((X[j] * wj).astype(np.float32))
        fit = np.sum(comp_full, axis=0)
        off = float(np.mean(y) - np.mean(fit[m]))
        c["fit"] = (fit + off).astype(np.float32)
        c["offset"] = off
        for comp, yy in zip(c["components"], comp_full):
            comp["y"] = yy
        res = np.full(len(GRID), np.nan, dtype=np.float32)
        res[m] = (y - (fit[m] + off)).astype(np.float32)
        c["residual"] = res
        c["warnings"] = fit_warnings(GRID[m], y, res[m], c["hqi"]) + doubt_warnings(c["components"])
    return {"combos": combos, "mask": mask, "query": q, "note": ""}
