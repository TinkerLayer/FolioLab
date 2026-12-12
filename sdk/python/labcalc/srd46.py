"""Definitionen der Gleichgewichtskonstanten in NIST SRD 46 lesen.

Eine Konstante steht dort als Quotient von Teilchen aus Metall M, vollständig deprotoniertem Liganden L, H und O:
„[MHL]/[M][HL]“, „[M₂L₂]/[ML]²“, „[ML₂]/[M(OH)L₂][H]“, „[M][L]²/[ML₂(s)]“. parse_def() macht daraus Teilchen (p, q, h) =
MₚL_qHₕ mit stöchiometrischen Zahlen. Sauerstoff zählt als Wasser minus zwei H (OH = H₋₁, O = H₋₂), Wasser fällt weg; damit
geht jede Definition in M, L und H auf. Geht sie nicht auf (andere Teilchen, beschädigter Text), ist das Ergebnis None.

Umrechnung der Ionenstärke (Konzentrationskonstanten, Davies 1962, bis I ≈ 0,5 mol/L):
    lg K(I₂) = lg K(I₁) + Δz²·(D(I₂) − D(I₁)),   D = A(√I/(1+√I) − 0,3 I),   Δz² = Σ ν z² (Produkte − Edukte)
"""
from __future__ import annotations

import re
from fractions import Fraction
from functools import lru_cache

_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
_TOK = re.compile(r"([MLHO])|(\()|(\))|(-?)((?:[₀-₉]+(?:\.[₀-₉0-9]+)?))")
_PHASE = re.compile(r"\((s|g|aq|am|cr|s,\s*[^)]*)\)$")


def _species(body: str):
    """„M₂(H-₁L)L“ -> ((p, q, h), Phase) oder None."""
    m = _PHASE.search(body)
    phase = ""
    if m:
        phase = "g" if m.group(1) == "g" else ("" if m.group(1) == "aq" else "s")
        body = body[:m.start()]
    stack, last, i = [{}], None, 0
    while i < len(body):
        t = _TOK.match(body, i)
        if not t:
            return None
        i = t.end()
        if t.group(1):
            last = {t.group(1): Fraction(1)}
        elif t.group(2):
            stack.append({})
            last = None
            continue
        elif t.group(3):
            if len(stack) < 2:
                return None
            last = stack.pop()
        else:
            return None                                       # Zahl ohne Zeichen davor
        n = re.match(r"(-?)([₀-₉]+(?:\.[₀-₉0-9]+)?)", body[i:])
        k = Fraction(1)
        if n:
            k = Fraction(n.group(2).translate(_SUB)) * (-1 if n.group(1) else 1)
            i += n.end()
        for e, c in last.items():
            stack[-1][e] = stack[-1].get(e, Fraction(0)) + c * k
    if len(stack) != 1 or not stack[0]:
        return None
    c = stack[0]
    return (c.get("M", Fraction(0)), c.get("L", Fraction(0)), c.get("H", Fraction(0)) - 2 * c.get("O", Fraction(0))), phase


def _side(txt: str):
    out, pos = [], 0
    for m in re.finditer(r"\[([^\[\]]+)\]([⁰¹²³⁴⁵⁶⁷⁸⁹]+(?:\.[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?)?", txt):
        if m.start() != pos:
            return None
        pos = m.end()
        s = _species(m.group(1))
        if s is None:
            return None
        out.append((s[0], s[1], Fraction(m.group(2).translate(_SUP)) if m.group(2) else Fraction(1)))
    return out if out and pos == len(txt) else None


@lru_cache(maxsize=None)
def parse_def(text: str, oh: bool = False):
    """„[M][L]²/[ML₂(s)]“ -> (((p, q, h), Phase, ν), …) mit ν > 0 im Zähler; None, wenn nicht lesbar oder nicht ausgeglichen.
    oh: der Ligand ist Hydroxid (L = H₋₁); nur dann gehen Oxide auf („[M][L]²/[MO(s)]“)."""
    t = re.sub(r"\s+", "", text or "")
    if t.count("/") != 1:
        return None
    a, b = t.split("/")
    if b and not b.startswith("["):                            # „[M][L]²/ML₂(H₂O)(s)“: Klammer fehlt in der Quelle
        b = f"[{b}]"
    num, den = _side(a), _side(b)
    if not num or not den:
        return None
    out = [(s, ph, n) for s, ph, n in num] + [(s, ph, -n) for s, ph, n in den]
    if oh:
        out = [((s[0], Fraction(0), s[2] - s[1]), ph, n) for s, ph, n in out]
    if any(sum(n * s[k] for s, _, n in out) for k in range(3)):
        return None
    return tuple(out)


def charge(sp, zM: int, zL: int):
    return sp[0] * zM + sp[1] * zL + sp[2]


def dz2(parsed, zM: int, zL: int) -> float:
    """Σ ν z² über die gelösten Teilchen (Feststoffe und Gase tragen nichts bei)."""
    return float(sum(n * charge(s, zM, zL) ** 2 for s, ph, n in parsed if not ph))


def shift(lgK: float, dz2_: float, I_from: float, I_to: float, T_C: float = 25.0) -> float:
    """lg K von I_from auf I_to (Davies); ohne Prüfung des Bereichs."""
    from . import activity as ACT
    D = lambda I: -ACT.log_gamma(1, I, "davies", None, T_C)      # noqa: E731
    return lgK + dz2_ * (D(I_to) - D(I_from))


def at_ionic_strength(values: list[dict], I: float, T: float = 25.0) -> dict | None:
    """Wert für die Ionenstärke I aus mehreren Werten derselben Konstante (jeder mit I, T_C, value, dz2).
    Reihenfolge: bei I gemessen; sonst der nächste Wert, mit Davies umgerechnet (beide I ≤ 0,5 mol/L); sonst der nächste
    Wert unverändert. Feld „I_mode“: „measured“, „converted“ oder „nearest“; „value_src“ ist der Tabellenwert."""
    from . import activity as ACT
    vals = [v for v in values if v.get("I") is not None]
    if not vals:
        return None
    near = min(abs((v["T_C"] if v.get("T_C") is not None else T) - T) for v in vals)
    vals = [v for v in vals if abs((v["T_C"] if v.get("T_C") is not None else T) - T) <= max(2.5, near + 1e-9)]
    lim = ACT.LIMIT["davies"]

    def rank(v):
        exact = abs(v["I"] - I) <= 1e-3 + 0.02 * I
        conv = I <= lim and v["I"] <= lim and v.get("dz2") is not None
        return (0 if exact else 1 if conv else 2, abs(v["I"] ** 0.5 - I ** 0.5),
                abs((v["T_C"] if v.get("T_C") is not None else T) - T))
    best = min(vals, key=rank)
    r = rank(best)[0]
    if r == 1:
        return dict(best, value=round(shift(best["value"], best["dz2"], best["I"], I, T), 3), value_src=best["value"],
                    I_mode="converted")
    return dict(best, value_src=best["value"], I_mode="measured" if r == 0 else "nearest")
