"""Matrixoperationen für den Rechner: Zerlegungen, Unterräume, Spektrum, Normen, Matrixfunktionen, verallgemeinerte
Inverse, Matrixgleichungen und spezielle Matrizen.

Grundsätze
- Laufzeit nur numpy; sympy (und das mitgelieferte mpmath) wird erst in den exakten Funktionen geladen.
- Ganzzahlige und rationale Eingaben werden in den exakten Verfahren (Smith, Hermite, Jordan, Frobenius, charpoly,
  minpoly, Rangentscheidungen) mit Brüchen gerechnet. Als rational gilt ein Eintrag, wenn er der nächste Gleitkommawert
  eines Bruchs mit Nenner bis 10^6 ist (bis auf wenige Einheiten der letzten Stelle).
- Lieber eine klare Fehlermeldung als ein stillschweigend falsches Ergebnis. Exponentielle Verfahren haben Grössenlimits.
- Indizes in der Oberfläche zählen ab 1.

Konventionen: Polynome als Koeffizientenvektor, höchste Potenz zuerst. A = P·L·U, A = Q·R, A = U·S·Vᴴ, A = U·T·Uᴴ,
A = Q·H·Qᴴ, A = V·D·V⁻¹, A = P·J·P⁻¹, A = P·C·P⁻¹, U·A·V = S (Smith), U·A = H (Hermite, Zeilenform).
"""
from __future__ import annotations

import cmath
import functools
import itertools
import math
import random
from fractions import Fraction

import numpy as np

from . import expr as E

_EPS = float(np.finfo(float).eps)
EXACT_MAX = 12            # Jordan, Frobenius, Vielfachheiten: exakte Rechnung bis n × n
POLY_MAX = 24             # charpoly, minpoly exakt bis n × n
NORMAL_MAX = 30           # Smith, Hermite bis m, n
PERM_MAX = 16             # Permanente (Ryser, 2^n Terme)
COMPOUND_MAX = 250000     # Zellen der Compound-Matrix
BUILD_MAX = 2000          # Seitenlänge der Konstruktoren
POLY_MAX_RATIONAL = 16    # dasselbe bei echten Brüchen (die Nenner wachsen stark)
SCHUR_MAX = 200           # Seitenlänge der iterativen Schur-Verfahren
QZ_MAX = 120              # Seitenlänge von QZ (care, dare: 2n)
NUMRAD_MAX = 64           # numerischer Radius (viele Eigenwertprobleme)


# ----------------------------------------------------------------------------- Argumente prüfen
def _bad(who, msg):
    raise E.CalcError(f"{who}: {msg}")


def _numeric(x, who):
    if isinstance(x, str):
        _bad(who, "Zahl oder Matrix erwartet, nicht Text")
    a = np.asarray(x)
    if a.dtype.kind in "biuf":
        a = a.astype(float)
    elif a.dtype.kind == "c":
        a = a.astype(complex)
    else:
        _bad(who, "Zahl oder Matrix erwartet")
    if not np.all(np.isfinite(a)):
        _bad(who, "alle Einträge müssen endlich sein")
    return a


def _mat(x, who):
    """Matrix als Kopie; Zahl -> 1×1, Vektor -> Spalte."""
    a = _numeric(x, who)
    if a.ndim == 0:
        a = a.reshape(1, 1)
    elif a.ndim == 1:
        a = a.reshape(-1, 1)
    elif a.ndim != 2:
        _bad(who, "braucht eine Matrix")
    if a.size == 0:
        _bad(who, "die Matrix ist leer")
    return np.array(a)


def _sqm(x, who):
    a = _mat(x, who)
    if a.shape[0] != a.shape[1]:
        _bad(who, f"braucht eine quadratische Matrix, nicht {a.shape[0]}×{a.shape[1]}")
    return a


def _vector(x, who):
    a = _numeric(x, who)
    if a.ndim == 0:
        return a.reshape(1)
    if a.ndim == 2 and 1 in a.shape:
        return a.ravel()
    if a.ndim != 1 or a.size == 0:
        _bad(who, "braucht einen Vektor")
    return np.array(a)


def _real(x, who, what="Wert"):
    a = _numeric(x, who)
    if a.ndim != 0 and a.size != 1:
        _bad(who, f"{what} muss eine Zahl sein")
    z = complex(a.ravel()[0])
    if z.imag != 0:
        _bad(who, f"{what} muss reell sein")
    return z.real


def _scalar(x, who, what="Wert"):
    a = _numeric(x, who)
    if a.size != 1:
        _bad(who, f"{what} muss eine Zahl sein")
    z = complex(a.ravel()[0])
    return z.real if z.imag == 0 else z


def _int(x, who, what="Argument", lo=None, hi=None):
    v = _real(x, who, what)
    if v != math.floor(v):
        _bad(who, f"{what} muss ganzzahlig sein")
    k = int(v)
    if lo is not None and k < lo:
        _bad(who, f"{what} muss mindestens {lo} sein")
    if hi is not None and k > hi:
        _bad(who, f"{what} darf höchstens {hi} sein")
    return k


def _index(x, n, who, what="Index"):
    """Index ab 1 -> ab 0."""
    k = _int(x, who, what)
    if not 1 <= k <= n:
        _bad(who, f"{what} {k} liegt ausserhalb von 1 bis {n}")
    return k - 1


def _same(A, B, who):
    if A.shape != B.shape:
        _bad(who, f"Grössen {A.shape[0]}×{A.shape[1]} und {B.shape[0]}×{B.shape[1]} passen nicht")


def _num(z):
    """Skalares Ergebnis: reell, wenn der Imaginärteil gegenüber dem Betrag nur Rundungsrauschen ist."""
    z = complex(z)
    return z.real if abs(z.imag) <= 1e-14 * abs(z) else z


def _realify(X, real, tol=1e-8):
    """Reelle Eingabe bei einer Funktion mit reellem Hauptwert: den Rundungs-Imaginärteil entfernen."""
    X = np.asarray(X)
    if not np.iscomplexobj(X):
        return X
    if not np.any(X.imag):
        return X.real
    if real and np.max(np.abs(X.imag)) <= tol * max(np.max(np.abs(X)), 1e-300):
        return X.real
    return X


def _opnorm1(A):
    return float(np.max(np.sum(np.abs(A), axis=0))) if A.size else 0.0


def _svals(A):
    return np.linalg.svd(A, compute_uv=False)


def _svd_tol(A, s=None):
    s = _svals(A) if s is None else s
    return max(A.shape) * _EPS * (s[0] if s.size else 0.0)


def _num_rank(A):
    s = _svals(A)
    return int(np.sum(s > _svd_tol(A, s))) if s.size else 0


def _pinv(A):
    U, s, Vh = np.linalg.svd(A, full_matrices=False)
    keep = s > _svd_tol(A, s)
    return (Vh[keep].conj().T / s[keep]) @ U[:, keep].conj().T


def _solve(A, B, who):
    try:
        return np.linalg.solve(A, B)
    except np.linalg.LinAlgError as e:
        raise E.CalcError(f"{who}: Matrix ist singulär") from e


# ----------------------------------------------------------------------------- exakte Arithmetik (Brüche)
class _G:
    """Gaußsche rationale Zahl a + b·i mit exakten Brüchen."""
    __slots__ = ("re", "im")

    def __init__(self, re, im=0):
        self.re, self.im = Fraction(re), Fraction(im)

    @staticmethod
    def of(v):
        return v if isinstance(v, _G) else _G(v)

    def __add__(self, o):
        o = _G.of(o)
        return _G(self.re + o.re, self.im + o.im)

    __radd__ = __add__

    def __neg__(self):
        return _G(-self.re, -self.im)

    def __sub__(self, o):
        o = _G.of(o)
        return _G(self.re - o.re, self.im - o.im)

    def __rsub__(self, o):
        return _G.of(o) - self

    def __mul__(self, o):
        o = _G.of(o)
        return _G(self.re * o.re - self.im * o.im, self.re * o.im + self.im * o.re)

    __rmul__ = __mul__

    def __truediv__(self, o):
        o = _G.of(o)
        d = o.re * o.re + o.im * o.im
        if d == 0:
            raise ZeroDivisionError("Division durch 0")
        return _G((self.re * o.re + self.im * o.im) / d, (self.im * o.re - self.re * o.im) / d)

    def __rtruediv__(self, o):
        return _G.of(o) / self

    def __eq__(self, o):
        o = _G.of(o)
        return self.re == o.re and self.im == o.im

    def __ne__(self, o):
        return not self == o

    def __hash__(self):
        return hash((self.re, self.im))

    def __bool__(self):
        return bool(self.re) or bool(self.im)

    def __complex__(self):
        return complex(float(self.re), float(self.im))

    def conjugate(self):
        return _G(self.re, -self.im)


def _frac(x):
    """Bruch zu einem Gleitkommawert, oder None, wenn der Wert nicht als einfacher Bruch erkennbar ist."""
    x = float(x)
    if x == math.floor(x):
        return Fraction(int(x))
    f = Fraction(x).limit_denominator(10 ** 6)
    return f if abs(float(f) - x) <= 4 * _EPS * abs(x) else None


def _exact(A):
    """Matrix als Listen von Brüchen (bei komplexen Einträgen _G); None, wenn ein Eintrag nicht rational erkennbar ist."""
    a = np.asarray(A)
    out = []
    if np.iscomplexobj(a) and np.any(a.imag):
        for row in a:
            r = []
            for z in row:
                p, q = _frac(z.real), _frac(z.imag)
                if p is None or q is None:
                    return None
                r.append(_G(p, q))
            out.append(r)
        return out
    for row in np.real(a):
        r = []
        for v in row:
            p = _frac(v)
            if p is None:
                return None
            r.append(p)
        out.append(r)
    return out


def _is_gauss(F):
    return any(isinstance(v, _G) for row in F for v in row)


def _all_int(F):
    return all(not isinstance(v, _G) and v.denominator == 1 for row in F for v in row)


def _fnum(v):
    """Exakter Wert -> float/complex."""
    try:
        if isinstance(v, _G):
            return complex(float(v.re), float(v.im))
        return float(v)
    except OverflowError as e:
        raise E.CalcError("Der exakte Wert ist für eine Gleitkommazahl zu gross") from e


def _farr(F, rows=None, cols=None):
    """Listen exakter Werte -> numpy-Feld."""
    if not F or not F[0]:
        return np.zeros((len(F) if rows is None else rows, 0 if cols is None else cols))
    vals = [[_fnum(v) for v in r] for r in F]
    cplx = any(isinstance(v, complex) and v.imag != 0 for r in vals for v in r)
    return np.array(vals, dtype=complex if cplx else float) if cplx else np.array(np.real(vals), dtype=float)


def _fvec(v):
    vals = [_fnum(x) for x in v]
    if any(isinstance(x, complex) and x.imag != 0 for x in vals):
        return np.array(vals, dtype=complex)
    return np.array(np.real(vals), dtype=float)


def _fid(n):
    return [[Fraction(int(i == j)) for j in range(n)] for i in range(n)]


def _fmul(A, B):
    p = len(B[0])
    zero = Fraction(0)
    out = []
    for row in A:
        o = [zero] * p
        for k, a in enumerate(row):
            if a:
                for j, b in enumerate(B[k]):
                    if b:
                        o[j] = o[j] + a * b
        out.append(o)
    return out


def _gauss(M, iszero=lambda v: not v, mag=None):
    """Reduzierte Stufenform über einem Körper: (R, Pivotspalten). ``mag``: Betrag für Spaltenpivotisierung (numerisch)."""
    R = [list(r) for r in M]
    m = len(R)
    n = len(R[0]) if m else 0
    piv = []
    r = 0
    for c in range(n):
        if r >= m:
            break
        p = None
        if mag is None:
            for i in range(r, m):
                if not iszero(R[i][c]):
                    p = i
                    break
        else:
            best = None
            for i in range(r, m):
                a = mag(R[i][c])
                if best is None or a > best:
                    best, p = a, i
            if iszero(R[p][c]):
                p = None
        if p is None:
            continue
        R[r], R[p] = R[p], R[r]
        d = R[r][c]
        R[r] = [v / d for v in R[r]]
        pr = R[r]
        for i in range(m):
            if i != r:
                f = R[i][c]
                if f != 0:
                    R[i] = [a - f * b for a, b in zip(R[i], pr)]
                    R[i][c] = f - f
        piv.append(c)
        r += 1
    return R, piv


def _frank(M):
    return len(_gauss(M)[1])


def _fnull(M, iszero=lambda v: not v, mag=None):
    """Basis des Kerns (Liste von Vektoren) aus der reduzierten Stufenform."""
    R, piv = _gauss(M, iszero, mag)
    n = len(M[0])
    zero = M[0][0] * 0
    one = zero + 1
    free = [c for c in range(n) if c not in set(piv)]
    out = []
    for f in free:
        v = [zero] * n
        v[f] = one
        for k, c in enumerate(piv):
            v[c] = -R[k][f]
        out.append(v)
    return out


def _fdet(M):
    R = [list(r) for r in M]
    n = len(R)
    det = R[0][0] * 0 + 1 if n else Fraction(1)
    for c in range(n):
        p = next((i for i in range(c, n) if R[i][c]), None)
        if p is None:
            return det * 0
        if p != c:
            R[c], R[p] = R[p], R[c]
            det = -det
        d = R[c][c]
        det = det * d
        for i in range(c + 1, n):
            f = R[i][c]
            if f:
                q = f / d
                R[i] = [a - q * b for a, b in zip(R[i], R[c])]
    return det


def _finv(M):
    n = len(M)
    aug = [list(r) + e for r, e in zip(M, _fid(n))]
    R, piv = _gauss(aug)
    if piv[:n] != list(range(n)):
        return None
    return [r[n:] for r in R[:n]]


def _fcharpoly(A):
    """Charakteristisches Polynom det(xI − A), Faddeev–LeVerrier, höchste Potenz zuerst."""
    n = len(A)
    zero = Fraction(0)
    M = [[zero] * n for _ in range(n)]
    coeffs = [Fraction(1)]
    for k in range(1, n + 1):
        M = _fmul(A, M)
        for i in range(n):
            M[i][i] = M[i][i] + coeffs[-1]
        AM = _fmul(A, M)
        tr = zero
        for i in range(n):
            tr = tr + AM[i][i]
        coeffs.append(-tr / k)
    return coeffs


def _fminpoly(A):
    """Minimalpolynom: erste lineare Abhängigkeit unter I, A, A², …; höchste Potenz zuerst, normiert."""
    n = len(A)
    P = _fid(n)
    basis = []
    for d in range(n + 1):
        v = [x for r in P for x in r]
        combo = [Fraction(0)] * d + [Fraction(1)]              # niedrigste Potenz zuerst
        for piv, w, cw in basis:
            if v[piv]:
                f = v[piv] / w[piv]
                v = [a - f * b for a, b in zip(v, w)]
                for t, b in enumerate(cw):
                    combo[t] = combo[t] - f * b
        piv = next((t for t, x in enumerate(v) if x), None)
        if piv is None:
            return combo[::-1]
        basis.append((piv, v, combo))
        P = _fmul(P, A)
    raise E.CalcError("minpoly: interner Fehler (Cayley–Hamilton verletzt)")


def _fpolyval(p, A):
    """p(A) nach Horner; p mit höchster Potenz zuerst."""
    n = len(A)
    out = [[p[0] if i == j else Fraction(0) for j in range(n)] for i in range(n)]
    for c in p[1:]:
        out = _fmul(out, A)
        for i in range(n):
            out[i][i] = out[i][i] + c
    return out


def _pmul(a, b):
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i + j] = out[i + j] + x * y
    return out


def _ptrim(p):
    k = 0
    while k < len(p) - 1 and not p[k]:
        k += 1
    return p[k:]


def _prem(a, b):
    a = list(_ptrim(a))
    b = _ptrim(b)
    while len(a) >= len(b) and any(a):
        f = a[0] / b[0]
        for t in range(len(b)):
            a[t] = a[t] - f * b[t]
        a = a[1:] if len(a) > 1 else [Fraction(0)]
        a = _ptrim(a)
        if len(a) == 1 and not a[0]:
            break
    return a


def _pgcd(a, b):
    a, b = _ptrim(a), _ptrim(b)
    while any(b):
        a, b = b, _prem(a, b)
    return [c / a[0] for c in a]


def _squarefree(p):
    """Keine mehrfache Nullstelle: ggT(p, p′) konstant."""
    d = len(p) - 1
    if d <= 1:
        return True
    dp = [c * (d - k) for k, c in enumerate(p[:-1])]
    return len(_pgcd(p, dp)) == 1


def _sympy(who):
    try:
        import sympy
    except ImportError as e:
        raise E.CalcError(f"{who}: braucht das Paket sympy (exakte Arithmetik)") from e
    return sympy


def _have_sympy():
    try:
        import mpmath  # noqa: F401  (kommt mit sympy)
        import sympy  # noqa: F401
    except ImportError:
        return False
    return True


def _mpmath(who):
    _sympy(who)
    try:
        import mpmath
    except ImportError as e:
        raise E.CalcError(f"{who}: braucht das Paket mpmath (kommt mit sympy)") from e
    return mpmath


def _factor(coeffs, gauss, who):
    """Zerlegung in irreduzible, normierte Faktoren über ℚ bzw. ℚ(i): [(Koeffizienten, Vielfachheit), …]."""
    sp = _sympy(who)
    x = sp.Symbol("x")

    def to_sp(v):
        if isinstance(v, _G):
            return sp.Rational(v.re.numerator, v.re.denominator) + sp.I * sp.Rational(v.im.numerator, v.im.denominator)
        v = Fraction(v)
        return sp.Rational(v.numerator, v.denominator)

    def from_sp(c):
        a, b = c.as_real_imag()
        p = Fraction(int(a.p), int(a.q))
        if b == 0:
            return _G(p) if gauss else p
        return _G(p, Fraction(int(b.p), int(b.q)))

    P = sp.Poly([to_sp(c) for c in coeffs], x, domain=sp.QQ_I if gauss else sp.QQ)
    out = []
    for fac, mult in P.factor_list()[1]:
        cs = [from_sp(c) for c in fac.all_coeffs()]
        out.append(([c / cs[0] for c in cs], int(mult)))
    return out


def _exact_or_refuse(M, who):
    F = _exact(M)
    if F is None:
        _bad(who, "braucht exakte (ganzzahlige oder rationale) Einträge; die Grösse ist für Gleitkommawerte nicht "
                  "stetig und daher numerisch nicht sinnvoll")
    return F


def _rank(M):
    """Rang: exakt bei rationalen Einträgen, sonst über die Singulärwerte."""
    if min(M.shape) <= 40:
        F = _exact(M)
        if F is not None:
            return _frank(F)
    return _num_rank(M)


def _is_singular(M):
    """Dreiecksmatrix: exakt über die Diagonale (auch stark abgestufte Werte wie diag(1e-20, 1)); sonst über den Rang."""
    if not np.any(np.tril(M, -1)) or not np.any(np.triu(M, 1)):
        return bool(np.any(np.diag(M) == 0))
    return _rank(M) < M.shape[0]


def _index_of(M):
    """Index: kleinstes k mit rang(A^k) = rang(A^(k+1))."""
    n = M.shape[0]
    F = _exact(M) if n <= 40 else None
    if F is not None:
        P, r, k = _fid(n), n, 0
        while True:
            P = _fmul(P, F)
            q = _frank(P)
            if q == r:
                return k
            r, k = q, k + 1
    if not _is_singular(M):
        return 0
    base = float(_svals(M)[0])
    P, r, k = np.eye(n, dtype=M.dtype), n, 0
    while True:
        P = P @ M
        s = _svals(P)
        q = int(np.sum(s > n * _EPS * max(float(s[0]), base ** (k + 1))))   # Rauschen der Potenzen zählt nicht
        if q == r:
            return k
        r, k = q, k + 1


# ----------------------------------------------------------------------------- Grundoperationen
def _det_any(M):
    if M.shape[0] == 0:
        return 1.0
    F = _exact(M) if M.shape[0] <= 40 else None
    if F is not None:
        return _fnum(_fdet(F))
    return np.linalg.det(M)


def _f_ctranspose(c, A):
    return _mat(A, "ctranspose").conj().T


def _f_minor(c, A, i, j):
    M = _sqm(A, "minor")
    if M.shape[0] < 2:
        _bad("minor", "braucht mindestens eine 2×2-Matrix")
    p, q = _index(i, M.shape[0], "minor", "Zeile"), _index(j, M.shape[1], "minor", "Spalte")
    return _num(_det_any(np.delete(np.delete(M, p, axis=0), q, axis=1)))


def _f_cofactor(c, A, i, j):
    M = _sqm(A, "cofactor")
    p, q = _index(i, M.shape[0], "cofactor", "Zeile"), _index(j, M.shape[1], "cofactor", "Spalte")
    if M.shape[0] == 1:
        return 1.0
    return _num((-1) ** (p + q) * _det_any(np.delete(np.delete(M, p, axis=0), q, axis=1)))


def _idx_list(x, n, who, what):
    v = _vector(x, who)
    return [_index(k, n, who, what) for k in v]


def _f_submatrix(c, A, rows, cols=None):
    M = _mat(A, "submatrix")
    r = _idx_list(rows, M.shape[0], "submatrix", "Zeile")
    k = r if cols is None else _idx_list(cols, M.shape[1], "submatrix", "Spalte")
    if cols is None and M.shape[0] != M.shape[1]:
        _bad("submatrix", "ohne Spaltenangabe (Hauptuntermatrix) nur für quadratische Matrizen")
    return M[np.ix_(r, k)]


def _ryser(M):
    """Permanente nach Ryser mit Gray-Code; M: Listen ganzer Zahlen (exakt)."""
    n = len(M)
    rs = [0] * n
    total = 0
    prev = 0
    for k in range(1, 1 << n):
        g = k ^ (k >> 1)
        diff = g ^ prev
        col = diff.bit_length() - 1
        if g & diff:
            for t in range(n):
                rs[t] += M[t][col]
        else:
            for t in range(n):
                rs[t] -= M[t][col]
        prev = g
        p = 1
        for v in rs:
            p *= v
            if p == 0:
                break
        if p:
            total += p if (n - bin(g).count("1")) % 2 == 0 else -p
    return total


def _dyadic(a):
    """Gleitkommawerte exakt als ganze Zahlen mal 2^(-e): (Ganzzahl-Listen, e)."""
    fr = [[Fraction(float(v)) for v in row] for row in a]
    e = max(f.denominator for row in fr for f in row)
    e = e.bit_length() - 1
    return [[int(f * (1 << e)) for f in row] for row in fr], e


def _f_perm(c, A):
    M = _sqm(A, "perm")
    n = M.shape[0]
    if n > PERM_MAX:
        _bad("perm", f"Permanente nur bis {PERM_MAX}×{PERM_MAX} (Aufwand wächst mit 2^n)")
    if not np.iscomplexobj(M) or not np.any(M.imag):
        ints, e = _dyadic(np.real(M))
        return _big_ratio(_ryser(ints), e * n)
    # komplex: Real- und Imaginärteil exakt, Produkt als Paar
    re_, e1 = _dyadic(M.real)
    im_, e2 = _dyadic(M.imag)
    e = max(e1, e2)
    re_ = [[v << (e - e1) for v in r] for r in re_]
    im_ = [[v << (e - e2) for v in r] for r in im_]
    rs, si = [0] * n, [0] * n
    tr, ti = 0, 0
    prev = 0
    for k in range(1, 1 << n):
        g = k ^ (k >> 1)
        diff = g ^ prev
        col = diff.bit_length() - 1
        sgn = 1 if g & diff else -1
        for t in range(n):
            rs[t] += sgn * re_[t][col]
            si[t] += sgn * im_[t][col]
        prev = g
        p, q = 1, 0
        for a, b in zip(rs, si):
            p, q = p * a - q * b, p * b + q * a
        if (n - bin(g).count("1")) % 2:
            p, q = -p, -q
        tr += p
        ti += q
    return _num(complex(_big_ratio(tr, e * n), _big_ratio(ti, e * n)))


def _big_ratio(v, e):
    try:
        return float(Fraction(v, 1 << e))
    except OverflowError as ex:
        raise E.CalcError("Das Ergebnis ist für eine Gleitkommazahl zu gross") from ex


def _f_nullity(c, A):
    M = _mat(A, "nullity")
    return float(M.shape[1] - _rank(M))


def _f_mpow(c, A, k):
    M = _sqm(A, "mpow")
    k = _int(k, "mpow", "Exponent")
    n = M.shape[0]
    if k == 0:
        return np.eye(n)
    F = _exact(M) if abs(k) <= 256 and n <= 24 else None
    if F is not None and (k < 0 or not _all_int(F)) and (abs(k) > 16 or n > 12):
        F = None                                                # Brüche: Nenner wachsen zu stark, numerisch rechnen
    if F is not None:
        if k < 0:
            F = _finv(F)
            if F is None:
                _bad("mpow", "negative Potenz einer singulären Matrix gibt es nicht")
        R = _fid(n)
        e = abs(k)
        B = F
        while e:
            if e & 1:
                R = _fmul(R, B)
            e >>= 1
            if e:
                B = _fmul(B, B)
        return _farr(R)
    if k < 0 and _num_rank(M) < n:
        _bad("mpow", "negative Potenz einer singulären Matrix gibt es nicht")
    with np.errstate(all="ignore"):
        X = np.linalg.matrix_power(M, k)
    if not np.all(np.isfinite(X)):
        _bad("mpow", "das Ergebnis ist für Gleitkommazahlen zu gross")
    return X


def _f_commutator(c, A, B):
    X, Y = _sqm(A, "commutator"), _sqm(B, "commutator")
    _same(X, Y, "commutator")
    return X @ Y - Y @ X


def _f_anticommutator(c, A, B):
    X, Y = _sqm(A, "anticommutator"), _sqm(B, "anticommutator")
    _same(X, Y, "anticommutator")
    return X @ Y + Y @ X


def _f_hadamard(c, A, B):
    X, Y = _mat(A, "hadamard"), _mat(B, "hadamard")
    _same(X, Y, "hadamard")
    return X * Y


def _f_hadamard_pow(c, A, p):
    M = _mat(A, "hadamard_pow")
    e = _scalar(p, "hadamard_pow", "Exponent")
    if np.real(e) < 0 and np.any(M == 0):
        _bad("hadamard_pow", "negativer Exponent bei einem Eintrag 0")
    whole = not isinstance(e, complex) and float(e) == math.floor(float(e))
    if not whole and not np.iscomplexobj(M) and np.any(M < 0):
        M = M.astype(complex)
    if isinstance(e, complex):
        M = M.astype(complex)
    with np.errstate(all="ignore"):
        X = M ** e
    if not np.all(np.isfinite(X)):
        _bad("hadamard_pow", "das Ergebnis ist nicht endlich")
    return X


def _f_hadamard_inv(c, A):
    M = _mat(A, "hadamard_inv")
    if np.any(M == 0):
        _bad("hadamard_inv", "ein Eintrag ist 0, die Hadamard-Inverse existiert nicht")
    return 1 / M


def _f_kronsum(c, A, B):
    X, Y = _sqm(A, "kronsum"), _sqm(B, "kronsum")
    return np.kron(X, np.eye(Y.shape[0])) + np.kron(np.eye(X.shape[0]), Y)


def _f_dsum(c, *args):
    parts = [_mat(a, "dsum") for a in args]
    m = sum(p.shape[0] for p in parts)
    n = sum(p.shape[1] for p in parts)
    out = np.zeros((m, n), dtype=complex if any(np.iscomplexobj(p) for p in parts) else float)
    r = k = 0
    for p in parts:
        out[r:r + p.shape[0], k:k + p.shape[1]] = p
        r += p.shape[0]
        k += p.shape[1]
    return out


def _f_frobenius_inner(c, A, B):
    X, Y = _mat(A, "frobenius_inner"), _mat(B, "frobenius_inner")
    _same(X, Y, "frobenius_inner")
    return _num(np.sum(X.conj() * Y))


def _f_vec(c, A):
    return _mat(A, "vec").ravel(order="F")


def _f_unvec(c, v, m=None, n=None):
    a = _vector(v, "unvec")
    if m is None:
        s = math.isqrt(a.size)
        if s * s != a.size:
            _bad("unvec", "ohne Grössenangabe muss die Länge eine Quadratzahl sein")
        m, n = s, s
    else:
        m = _int(m, "unvec", "Zeilenzahl", 1)
        n = _int(n, "unvec", "Spaltenzahl", 1) if n is not None else a.size // m
    if m * n != a.size:
        _bad("unvec", f"{a.size} Werte passen nicht in {m}×{n}")
    return a.reshape((m, n), order="F")


def _f_vech(c, A):
    M = _sqm(A, "vech")
    return np.concatenate([M[j:, j] for j in range(M.shape[0])])


def _f_reshape(c, A, m, n):
    M = _mat(A, "reshape")
    p, q = _int(m, "reshape", "Zeilenzahl", 1), _int(n, "reshape", "Spaltenzahl", 1)
    if p * q != M.size:
        _bad("reshape", f"{M.size} Einträge passen nicht in {p}×{q}")
    return M.ravel(order="F").reshape((p, q), order="F")


def _stack(args, axis, who):
    parts = [_mat(a, who) for a in args]
    other = 1 - axis
    if len({p.shape[other] for p in parts}) != 1:
        _bad(who, "die Grössen passen nicht zusammen")
    return np.concatenate(parts, axis=axis)


def _f_hstack(c, *args):
    return _stack(args, 1, "hstack")


def _f_vstack(c, *args):
    parts = [_numeric(a, "vstack") for a in args]
    parts = [p.reshape(1, -1) if p.ndim == 1 else p for p in parts]         # Vektoren als Zeilen
    return _stack(parts, 0, "vstack")


def _f_tril(c, A, k=0):
    return np.tril(_mat(A, "tril"), _int(k, "tril", "Diagonale"))


def _f_triu(c, A, k=0):
    return np.triu(_mat(A, "triu"), _int(k, "triu", "Diagonale"))


def _f_diagpart(c, A, k=0):
    M = _mat(A, "diagpart")
    d = _int(k, "diagpart", "Diagonale")
    if not -M.shape[0] < d < M.shape[1]:
        _bad("diagpart", "diese Nebendiagonale gibt es nicht")
    return np.array(np.diagonal(M, d))


def _f_flipud(c, A):
    return np.flipud(_mat(A, "flipud")).copy()


def _f_fliplr(c, A):
    return np.fliplr(_mat(A, "fliplr")).copy()


def _f_rot90(c, A, k=1):
    return np.rot90(_mat(A, "rot90"), _int(k, "rot90", "Anzahl")).copy()


def _f_schur_complement(c, A, b, C=None, D=None):
    """schur_complement(M, k): Komplement des führenden k×k-Blocks; schur_complement(A, B, C, D) = D − C·A⁻¹·B."""
    who = "schur_complement"
    if C is None and D is None:
        M = _sqm(A, who)
        k = _int(b, who, "Blockgrösse", 1, M.shape[0] - 1)
        P, Q, R, S = M[:k, :k], M[:k, k:], M[k:, :k], M[k:, k:]
    elif C is None or D is None:
        _bad(who, "braucht (M, k) oder (A, B, C, D)")
    else:
        P, Q, R, S = _sqm(A, who), _mat(b, who), _mat(C, who), _sqm(D, who)
        if Q.shape != (P.shape[0], S.shape[0]) or R.shape != (S.shape[0], P.shape[0]):
            _bad(who, "die Blockgrössen passen nicht zusammen")
    if _rank(P) < P.shape[0]:
        _bad(who, "der Block A ist singulär, das Schur-Komplement existiert nicht")
    return S - R @ _solve(P, Q, who)


def _f_compound(c, A, k):
    M = _mat(A, "compound")
    m, n = M.shape
    k = _int(k, "compound", "Ordnung", 1, min(m, n))
    nr, nc = math.comb(m, k), math.comb(n, k)
    if nr * nc > COMPOUND_MAX:
        _bad("compound", f"zu gross ({nr}×{nc}); höchstens {COMPOUND_MAX} Zellen")
    rows = list(itertools.combinations(range(m), k))
    cols = list(itertools.combinations(range(n), k))
    F = _exact(M) if nr * nc <= 4000 else None
    if F is not None:
        return _farr([[_fdet([[F[i][j] for j in cc] for i in rr]) for cc in cols] for rr in rows])
    out = np.empty((nr, nc), dtype=complex if np.iscomplexobj(M) else float)
    for p, rr in enumerate(rows):
        stack = np.array([M[np.ix_(rr, cc)] for cc in cols])
        out[p] = np.linalg.det(stack)
    return out


# ----------------------------------------------------------------------------- elementare Zeilen- und Spaltenumformungen
def _f_rowswap(c, A, i, j):
    M = _mat(A, "rowswap")
    p, q = _index(i, M.shape[0], "rowswap", "Zeile"), _index(j, M.shape[0], "rowswap", "Zeile")
    M[[p, q]] = M[[q, p]]
    return M


def _f_colswap(c, A, i, j):
    M = _mat(A, "colswap")
    p, q = _index(i, M.shape[1], "colswap", "Spalte"), _index(j, M.shape[1], "colswap", "Spalte")
    M[:, [p, q]] = M[:, [q, p]]
    return M


def _f_rowscale(c, A, i, s):
    M = _mat(A, "rowscale")
    p = _index(i, M.shape[0], "rowscale", "Zeile")
    f = _scalar(s, "rowscale", "Faktor")
    if f == 0:
        _bad("rowscale", "der Faktor 0 ist keine elementare Umformung")
    if isinstance(f, complex):
        M = M.astype(complex)
    M[p] = M[p] * f
    return M


def _f_colscale(c, A, i, s):
    M = _mat(A, "colscale")
    p = _index(i, M.shape[1], "colscale", "Spalte")
    f = _scalar(s, "colscale", "Faktor")
    if f == 0:
        _bad("colscale", "der Faktor 0 ist keine elementare Umformung")
    if isinstance(f, complex):
        M = M.astype(complex)
    M[:, p] = M[:, p] * f
    return M


def _f_rowadd(c, A, i, j, s):
    """Zeile i ← Zeile i + s · Zeile j."""
    M = _mat(A, "rowadd")
    p, q = _index(i, M.shape[0], "rowadd", "Zeile"), _index(j, M.shape[0], "rowadd", "Zeile")
    if p == q:
        _bad("rowadd", "die beiden Zeilen müssen verschieden sein")
    f = _scalar(s, "rowadd", "Faktor")
    if isinstance(f, complex):
        M = M.astype(complex)
    M[p] = M[p] + f * M[q]
    return M


def _f_coladd(c, A, i, j, s):
    """Spalte i ← Spalte i + s · Spalte j."""
    M = _mat(A, "coladd")
    p, q = _index(i, M.shape[1], "coladd", "Spalte"), _index(j, M.shape[1], "coladd", "Spalte")
    if p == q:
        _bad("coladd", "die beiden Spalten müssen verschieden sein")
    f = _scalar(s, "coladd", "Faktor")
    if isinstance(f, complex):
        M = M.astype(complex)
    M[:, p] = M[:, p] + f * M[:, q]
    return M


def _echelon(M):
    """Zeilenstufenform (ohne Normierung) und Pivotspalten; exakt bei rationalen Einträgen."""
    F = _exact(M) if min(M.shape) <= 40 else None
    m, n = M.shape
    if F is not None:
        R = [list(r) for r in F]
        piv, r = [], 0
        for k in range(n):
            if r >= m:
                break
            p = next((i for i in range(r, m) if R[i][k]), None)
            if p is None:
                continue
            R[r], R[p] = R[p], R[r]
            for i in range(r + 1, m):
                if R[i][k]:
                    f = R[i][k] / R[r][k]
                    R[i] = [a - f * b for a, b in zip(R[i], R[r])]
            piv.append(k)
            r += 1
        return _farr(R), piv
    R = M.astype(complex if np.iscomplexobj(M) else float).copy()
    tol = max(m, n) * _EPS * max(float(np.max(np.abs(R))), 1e-300)
    piv, r = [], 0
    for k in range(n):
        if r >= m:
            break
        p = r + int(np.argmax(np.abs(R[r:, k])))
        if abs(R[p, k]) <= tol:
            R[r:, k] = 0
            continue
        if p != r:
            R[[r, p]] = R[[p, r]]
        f = R[r + 1:, k] / R[r, k]
        R[r + 1:, k:] -= np.outer(f, R[r, k:])
        R[r + 1:, k] = 0
        piv.append(k)
        r += 1
    return R, piv


def _f_ref(c, A):
    return _echelon(_mat(A, "ref"))[0]


def _f_pivots(c, A):
    return np.array(_echelon(_mat(A, "pivots"))[1], dtype=float) + 1


# ----------------------------------------------------------------------------- Zerlegungen: LU, Cholesky, LDLᴴ, QR, SVD
def _d_lu(A):
    M = _mat(A, "lu")
    m, n = M.shape
    k = min(m, n)
    U = M.astype(complex if np.iscomplexobj(M) else float).copy()
    L = np.zeros((m, k), dtype=U.dtype)
    piv = np.arange(m)
    for c in range(k):
        p = c + int(np.argmax(np.abs(U[c:, c])))
        if p != c:
            U[[c, p]] = U[[p, c]]
            L[[c, p]] = L[[p, c]]
            piv[[c, p]] = piv[[p, c]]
        L[c, c] = 1
        if U[c, c] != 0:
            L[c + 1:, c] = U[c + 1:, c] / U[c, c]
            U[c + 1:, c:] -= np.outer(L[c + 1:, c], U[c, c:])
        U[c + 1:, c] = 0
    P = np.zeros((m, m))
    P[piv, np.arange(m)] = 1
    return {"P": P, "L": L, "U": U[:k]}


def _hermitian(M, who, tol=None):
    t = 100 * _EPS * max(float(np.max(np.abs(M))), 1e-300) if tol is None else tol
    if np.max(np.abs(M - M.conj().T)) > t:
        _bad(who, "die Matrix muss symmetrisch bzw. hermitesch sein")


def _d_chol(A):
    M = _sqm(A, "chol")
    _hermitian(M, "chol")
    H = (M + M.conj().T) / 2
    try:
        L = np.linalg.cholesky(H)
    except np.linalg.LinAlgError as e:
        raise E.CalcError("chol: die Matrix ist nicht positiv definit") from e
    return {"L": L, "LH": L.conj().T}


def _d_ldl(A):
    """P·L·D·Lᴴ·Pᵀ mit Bunch–Parlett-Pivotisierung; D hat 1×1- und 2×2-Blöcke, auch für indefinite Matrizen."""
    M = _sqm(A, "ldl")
    _hermitian(M, "ldl")
    n = M.shape[0]
    W = ((M + M.conj().T) / 2).astype(complex if np.iscomplexobj(M) else float)
    L = np.eye(n, dtype=W.dtype)
    D = np.zeros((n, n), dtype=W.dtype)
    perm = np.arange(n)
    alpha = (1 + math.sqrt(17)) / 8
    scale = max(float(np.max(np.abs(W))), 1e-300)
    tol = n * _EPS * scale

    def swap(a, b):
        if a == b:
            return
        W[[a, b]] = W[[b, a]]
        W[:, [a, b]] = W[:, [b, a]]
        perm[[a, b]] = perm[[b, a]]
        L[[a, b], :k] = L[[b, a], :k]

    k = 0
    while k < n:
        sub = np.abs(W[k:, k:])
        d = np.abs(np.diag(W)[k:])
        mu1 = float(np.max(d))
        off = sub - np.diag(d)
        mu0 = float(np.max(off)) if off.size else 0.0
        if max(mu0, mu1) <= tol:
            break                                               # der Rest ist (numerisch) null
        if mu1 >= alpha * mu0:
            r = k + int(np.argmax(d))
            swap(k, r)
            p = W[k, k]
            D[k, k] = p
            if k + 1 < n:
                L[k + 1:, k] = W[k + 1:, k] / p
                W[k + 1:, k + 1:] -= np.outer(L[k + 1:, k], p * L[k + 1:, k].conj())
                W[k + 1:, k] = 0
                W[k, k + 1:] = 0
            k += 1
        else:
            i, j = np.unravel_index(int(np.argmax(off)), off.shape)
            a, b = k + min(i, j), k + max(i, j)
            swap(k, a)
            swap(k + 1, b)
            E2 = W[k:k + 2, k:k + 2].copy()
            D[k:k + 2, k:k + 2] = E2
            if k + 2 < n:
                Y = np.linalg.solve(E2.T, W[k + 2:, k:k + 2].T).T
                L[k + 2:, k:k + 2] = Y
                W[k + 2:, k + 2:] -= Y @ E2 @ Y.conj().T
                W[k + 2:, k:k + 2] = 0
                W[k:k + 2, k + 2:] = 0
            k += 2
    P = np.zeros((n, n))
    P[perm, np.arange(n)] = 1
    return {"P": P, "L": L, "D": D}


def _d_qr(A):
    M = _mat(A, "qr")
    Q, R = np.linalg.qr(M, mode="complete")
    for k in range(min(M.shape)):                               # Diagonale von R reell und nichtnegativ
        r = R[k, k]
        if r != 0:
            ph = r / abs(r)
            R[k, k:] = R[k, k:] * np.conj(ph)
            Q[:, k] = Q[:, k] * ph
            R[k, k] = abs(r)
    return {"Q": Q, "R": np.triu(R)}


def _d_svd(A):
    M = _mat(A, "svd")
    U, s, Vh = np.linalg.svd(M, full_matrices=True)
    S = np.zeros(M.shape)
    S[np.arange(s.size), np.arange(s.size)] = s
    return {"U": U, "S": S, "V": Vh.conj().T}


# ----------------------------------------------------------------------------- Hessenberg, Schur, QZ
def _hess(A):
    """A = Q·H·Qᴴ (Householder)."""
    H = np.array(A, dtype=complex if np.iscomplexobj(A) else float)
    n = H.shape[0]
    Q = np.eye(n, dtype=H.dtype)
    for k in range(n - 2):
        x = H[k + 1:, k].copy()
        if not np.any(x[1:]):
            continue
        nx = np.linalg.norm(x)
        ph = x[0] / abs(x[0]) if x[0] != 0 else 1.0
        v = x.copy()
        v[0] = v[0] + ph * nx
        v = v / np.linalg.norm(v)
        H[k + 1:, k:] -= 2 * np.outer(v, v.conj() @ H[k + 1:, k:])
        H[:, k + 1:] -= 2 * np.outer(H[:, k + 1:] @ v, v.conj())
        Q[:, k + 1:] -= 2 * np.outer(Q[:, k + 1:] @ v, v.conj())
        H[k + 2:, k] = 0
    return H, Q


def _d_hess(A):
    M = _sqm(A, "hess")
    H, Q = _hess(M)
    return {"Q": Q, "H": H}


def _rot(x, y):
    """Unitäre 2×2-Matrix G mit G·[x, y]ᵀ = [r, 0]ᵀ."""
    r = math.hypot(abs(x), abs(y))
    if r == 0:
        return np.eye(2, dtype=complex)
    return np.array([[np.conj(x), np.conj(y)], [-y, x]], dtype=complex) / r


def _rotc(a, b):
    """Unitäre 2×2-Matrix W mit [a, b]·W = [0, r]."""
    r = math.hypot(abs(a), abs(b))
    if r == 0:
        return np.eye(2, dtype=complex)
    return np.array([[b, np.conj(a)], [-a, np.conj(b)]], dtype=complex) / r


def _schur_c(A, who="schur"):
    """Komplexe Schur-Zerlegung A = U·T·Uᴴ: Hessenberg-Reduktion, QR-Iteration mit Wilkinson-Shift."""
    n = A.shape[0]
    if n > SCHUR_MAX:
        _bad(who, f"höchstens {SCHUR_MAX}×{SCHUR_MAX}")
    H, Q = _hess(np.asarray(A, dtype=complex))
    H = H.astype(complex)
    Q = Q.astype(complex)
    scale = float(np.linalg.norm(H)) or 1.0
    hi, it = n - 1, 0
    while hi > 0:
        l = hi
        while l > 0:
            s = abs(H[l - 1, l - 1]) + abs(H[l, l])
            if abs(H[l, l - 1]) <= _EPS * (s if s else scale):
                H[l, l - 1] = 0
                break
            l -= 1
        if l == hi:
            hi -= 1
            it = 0
            continue
        it += 1
        if it > 200:
            _bad(who, "die QR-Iteration konvergiert nicht")
        a, b, e, d = H[hi - 1, hi - 1], H[hi - 1, hi], H[hi, hi - 1], H[hi, hi]
        if it % 11 == 0:
            mu = d + abs(e)                                     # Ausnahme-Shift gegen Stagnation
        else:
            root = cmath.sqrt((a - d) * (a - d) / 4 + b * e)
            m1, m2 = (a + d) / 2 + root, (a + d) / 2 - root
            mu = m1 if abs(m1 - d) < abs(m2 - d) else m2
        x, y = H[l, l] - mu, H[l + 1, l]
        for k in range(l, hi):
            G = _rot(x, y)
            st = k - 1 if k > l else l
            H[[k, k + 1], st:] = G @ H[[k, k + 1], st:]
            if k > l:
                H[k + 1, k - 1] = 0
            top = min(k + 3, hi + 1)
            Gh = G.conj().T
            H[:top, [k, k + 1]] = H[:top, [k, k + 1]] @ Gh
            Q[:, [k, k + 1]] = Q[:, [k, k + 1]] @ Gh
            if k < hi - 1:
                x, y = H[k + 1, k], H[k + 2, k]
    return np.triu(H), Q


def _d_schur(A):
    M = _sqm(A, "schur")
    T, U = _schur_c(M)
    return {"U": U, "T": T}


def _house(x):
    v = np.array(x, dtype=float)
    s = float(np.linalg.norm(v))
    if s == 0:
        return None
    v[0] += math.copysign(s, v[0])
    return v / np.linalg.norm(v)


def _split22(H, Q, k):
    """2×2-Block mit reellen Eigenwerten durch eine Drehung auf Dreiecksform bringen."""
    a, b, e, d = H[k, k], H[k, k + 1], H[k + 1, k], H[k + 1, k + 1]
    p = (a - d) / 2
    disc = p * p + b * e
    if disc < 0:
        return
    z = p + math.copysign(math.sqrt(disc), p)
    r = math.hypot(z, e)
    cs, sn = z / r, e / r
    G = np.array([[cs, sn], [-sn, cs]])
    H[[k, k + 1], k:] = G @ H[[k, k + 1], k:]
    H[:k + 2, [k, k + 1]] = H[:k + 2, [k, k + 1]] @ G.T
    Q[:, [k, k + 1]] = Q[:, [k, k + 1]] @ G.T
    H[k + 1, k] = 0


def _schur_r(A, who="rschur"):
    """Reelle Schur-Form A = Q·T·Qᵀ: Francis-Doppelshift; T quasi-obere Dreiecksmatrix."""
    n = A.shape[0]
    if n > SCHUR_MAX:
        _bad(who, f"höchstens {SCHUR_MAX}×{SCHUR_MAX}")
    H, Q = _hess(np.asarray(A, dtype=float))
    scale = float(np.linalg.norm(H)) or 1.0
    hi, it = n - 1, 0
    while hi > 0:
        l = hi
        while l > 0:
            s = abs(H[l - 1, l - 1]) + abs(H[l, l])
            if abs(H[l, l - 1]) <= _EPS * (s if s else scale):
                H[l, l - 1] = 0
                break
            l -= 1
        if l == hi:
            hi -= 1
            it = 0
            continue
        if l == hi - 1:
            _split22(H, Q, l)
            hi -= 2
            it = 0
            continue
        it += 1
        if it > 200:
            _bad(who, "die QR-Iteration konvergiert nicht")
        m = hi - 1
        s = H[m, m] + H[hi, hi]
        t = H[m, m] * H[hi, hi] - H[m, hi] * H[hi, m]
        if it % 11 == 0:                                        # Ausnahme-Shift
            w = abs(H[hi, hi - 1]) + abs(H[hi - 1, hi - 2])
            s, t = 1.5 * w, w * w
        x = H[l, l] * H[l, l] + H[l, l + 1] * H[l + 1, l] - s * H[l, l] + t
        y = H[l + 1, l] * (H[l, l] + H[l + 1, l + 1] - s)
        z = H[l + 1, l] * H[l + 2, l + 1]
        for k in range(l, hi - 1):
            v = _house([x, y, z])
            if v is not None:
                st = k - 1 if k > l else l
                idx = [k, k + 1, k + 2]
                H[idx, st:] -= 2 * np.outer(v, v @ H[idx, st:])
                top = min(k + 4, hi + 1)
                H[:top, idx] -= 2 * np.outer(H[:top, idx] @ v, v)
                Q[:, idx] -= 2 * np.outer(Q[:, idx] @ v, v)
                if k > l:
                    H[k + 1, k - 1] = 0
                    H[k + 2, k - 1] = 0
            x, y = H[k + 1, k], H[k + 2, k]
            z = H[k + 3, k] if k < hi - 2 else 0.0
        v = _house([x, y])
        if v is not None:
            idx = [hi - 1, hi]
            H[idx, hi - 2:] -= 2 * np.outer(v, v @ H[idx, hi - 2:])
            H[:hi + 1, idx] -= 2 * np.outer(H[:hi + 1, idx] @ v, v)
            Q[:, idx] -= 2 * np.outer(Q[:, idx] @ v, v)
            H[hi, hi - 2] = 0
    # alles unterhalb der ersten Nebendiagonale ist null, die Nebendiagonale nur in 2×2-Blöcken
    return np.triu(H, -1), Q


def _d_rschur(A):
    M = _sqm(A, "rschur")
    if np.iscomplexobj(M) and np.any(M.imag):
        _bad("rschur", "nur für reelle Matrizen (sonst schur_T, schur_U)")
    T, Q = _schur_r(np.real(M))
    return {"Q": Q, "T": T}


def _qz(A, B, who="qz"):
    """Verallgemeinerte Schur-Zerlegung A = Q·S·Zᴴ, B = Q·T·Zᴴ (komplex, Einzelshift, nach Moler–Stewart)."""
    n = A.shape[0]
    if n > QZ_MAX:
        _bad(who, f"QZ höchstens {QZ_MAX}×{QZ_MAX} (bei care und dare: n ≤ {QZ_MAX // 2})")
    Q, T = np.linalg.qr(np.asarray(B, dtype=complex), mode="complete")
    Q = Q.astype(complex)
    T = np.triu(T).astype(complex)
    S = Q.conj().T @ np.asarray(A, dtype=complex)
    Z = np.eye(n, dtype=complex)
    for j in range(n - 2):                                      # Hessenberg-Dreiecksform
        for i in range(n - 1, j + 1, -1):
            G = _rot(S[i - 1, j], S[i, j])
            S[[i - 1, i], j:] = G @ S[[i - 1, i], j:]
            S[i, j] = 0
            T[[i - 1, i], i - 1:] = G @ T[[i - 1, i], i - 1:]
            Q[:, [i - 1, i]] = Q[:, [i - 1, i]] @ G.conj().T
            W = _rotc(T[i, i - 1], T[i, i])
            T[:i + 1, [i - 1, i]] = T[:i + 1, [i - 1, i]] @ W
            T[i, i - 1] = 0
            S[:, [i - 1, i]] = S[:, [i - 1, i]] @ W
            Z[:, [i - 1, i]] = Z[:, [i - 1, i]] @ W
    anorm = float(np.linalg.norm(S)) or 1.0
    bnorm = float(np.linalg.norm(T)) or 1.0
    btol = _EPS * bnorm

    def deflate_inf(h):
        """T[h,h] = 0: S[h,h−1] durch eine Spaltendrehung beseitigen."""
        W = _rotc(S[h, h - 1], S[h, h])
        S[:h + 1, [h - 1, h]] = S[:h + 1, [h - 1, h]] @ W
        S[h, h - 1] = 0
        T[:h, [h - 1, h]] = T[:h, [h - 1, h]] @ W
        T[h, h] = 0
        Z[:, [h - 1, h]] = Z[:, [h - 1, h]] @ W

    hi, it, total = n - 1, 0, 0
    while hi > 0:
        l = hi
        while l > 0:
            s = abs(S[l - 1, l - 1]) + abs(S[l, l])
            if abs(S[l, l - 1]) <= _EPS * (s if s else anorm):
                S[l, l - 1] = 0
                break
            l -= 1
        if l == hi:
            hi -= 1
            it = 0
            continue
        if abs(T[hi, hi]) <= btol:
            deflate_inf(hi)
            hi -= 1
            it = 0
            continue
        zero = next((q for q in range(l, hi) if abs(T[q, q]) <= btol), None)
        if zero is not None:                                    # die Null auf der Diagonale von T nach unten schieben
            T[zero, zero] = 0
            for q in range(zero, hi):
                G = _rot(T[q, q + 1], T[q + 1, q + 1])
                T[[q, q + 1], q + 1:] = G @ T[[q, q + 1], q + 1:]
                T[q + 1, q + 1] = 0
                st = q - 1 if q > l else l
                S[[q, q + 1], st:] = G @ S[[q, q + 1], st:]
                Q[:, [q, q + 1]] = Q[:, [q, q + 1]] @ G.conj().T
                if q > l:
                    W = _rotc(S[q + 1, q - 1], S[q + 1, q])
                    S[:q + 2, [q - 1, q]] = S[:q + 2, [q - 1, q]] @ W
                    S[q + 1, q - 1] = 0
                    T[:q, [q - 1, q]] = T[:q, [q - 1, q]] @ W
                    Z[:, [q - 1, q]] = Z[:, [q - 1, q]] @ W
            deflate_inf(hi)
            hi -= 1
            it = 0
            continue
        it += 1
        total += 1
        if it > 300 or total > 300 * n:
            _bad(who, "die QZ-Iteration konvergiert nicht")
        a11, a12, a21, a22 = S[hi - 1, hi - 1], S[hi - 1, hi], S[hi, hi - 1], S[hi, hi]
        b11, b12, b22 = T[hi - 1, hi - 1], T[hi - 1, hi], T[hi, hi]
        m11 = a11 / b11
        m21 = a21 / b11
        m12 = (a12 - m11 * b12) / b22
        m22 = (a22 - m21 * b12) / b22
        if it % 11 == 0:
            mu = m22 + abs(m21)
        else:
            root = cmath.sqrt((m11 - m22) * (m11 - m22) / 4 + m12 * m21)
            u1, u2 = (m11 + m22) / 2 + root, (m11 + m22) / 2 - root
            mu = u1 if abs(u1 - m22) < abs(u2 - m22) else u2
        x, y = S[l, l] - mu * T[l, l], S[l + 1, l]
        for k in range(l, hi):
            G = _rot(x, y)
            st = k - 1 if k > l else l
            S[[k, k + 1], st:] = G @ S[[k, k + 1], st:]
            if k > l:
                S[k + 1, k - 1] = 0
            T[[k, k + 1], k:] = G @ T[[k, k + 1], k:]
            Q[:, [k, k + 1]] = Q[:, [k, k + 1]] @ G.conj().T
            W = _rotc(T[k + 1, k], T[k + 1, k + 1])
            T[:k + 2, [k, k + 1]] = T[:k + 2, [k, k + 1]] @ W
            T[k + 1, k] = 0
            top = min(k + 3, hi + 1)
            S[:top, [k, k + 1]] = S[:top, [k, k + 1]] @ W
            Z[:, [k, k + 1]] = Z[:, [k, k + 1]] @ W
            if k < hi - 1:
                x, y = S[k + 1, k], S[k + 2, k]
    return np.triu(S), np.triu(T), Q, Z


def _qz_swap(S, T, Q, Z, k):
    """Benachbarte Eigenwerte k, k+1 des Dreiecksbüschels vertauschen."""
    idx = [k, k + 1]
    s11, s12, s22 = S[k, k], S[k, k + 1], S[k + 1, k + 1]
    t11, t12, t22 = T[k, k], T[k, k + 1], T[k + 1, k + 1]
    f = s22 * t11 - t22 * s11
    g = s22 * t12 - t22 * s12
    r = math.hypot(abs(f), abs(g))
    if r == 0:
        return
    x1, x2 = g / r, -f / r
    Zr = np.array([[x1, -np.conj(x2)], [x2, np.conj(x1)]], dtype=complex)
    S[:k + 2, idx] = S[:k + 2, idx] @ Zr
    T[:k + 2, idx] = T[:k + 2, idx] @ Zr
    Z[:, idx] = Z[:, idx] @ Zr
    ys = S[idx, k].copy()
    yt = T[idx, k].copy()
    sn = float(np.linalg.norm(S)) or 1.0
    tn = float(np.linalg.norm(T)) or 1.0
    y = ys if np.linalg.norm(ys) / sn >= np.linalg.norm(yt) / tn else yt
    ry = float(np.linalg.norm(y))
    if ry == 0:
        return
    y1, y2 = y[0] / ry, y[1] / ry
    Qr = np.array([[y1, -np.conj(y2)], [y2, np.conj(y1)]], dtype=complex)
    Qh = Qr.conj().T
    S[idx, k:] = Qh @ S[idx, k:]
    T[idx, k:] = Qh @ T[idx, k:]
    Q[:, idx] = Q[:, idx] @ Qr
    S[k + 1, k] = 0
    T[k + 1, k] = 0


def _qz_order(S, T, Q, Z, keep):
    """Ausgewählte Eigenwerte nach vorn; gibt deren Anzahl zurück."""
    n = S.shape[0]
    flags = [bool(keep(S[i, i], T[i, i])) for i in range(n)]
    pos = 0
    for i in range(n):
        if flags[i]:
            for k in range(i - 1, pos - 1, -1):
                _qz_swap(S, T, Q, Z, k)
                flags[k], flags[k + 1] = flags[k + 1], flags[k]
            pos += 1
    return pos


def _qz_parts(A, B):
    X, Y = _sqm(A, "qz"), _sqm(B, "qz")
    _same(X, Y, "qz")
    S, T, Q, Z = _qz(X, Y)
    return {"Q": Q, "Z": Z, "S": S, "T": T}


def _d_polar(A):
    M = _mat(A, "polar")
    W, s, Vh = np.linalg.svd(M, full_matrices=False)
    V = Vh.conj().T
    return {"U": W @ Vh, "P": (V * s) @ Vh, "H": (W * s) @ W.conj().T}


def _is_hermitian(M):
    return np.max(np.abs(M - M.conj().T)) <= 10 * _EPS * max(float(np.max(np.abs(M))), 1e-300)


def _diagonalizable_exact(M):
    if M.shape[0] > EXACT_MAX:
        return None
    F = _exact(M)
    if F is None:
        return None
    return _squarefree(_fminpoly(F))


def _d_eig(A):
    M = _sqm(A, "eig")
    n = M.shape[0]
    if _is_hermitian(M):
        w, V = np.linalg.eigh((M + M.conj().T) / 2)
        return {"V": V, "D": np.diag(w)}
    known = _diagonalizable_exact(M)
    if known is False:
        _bad("eig", "die Matrix ist nicht diagonalisierbar (defekt); nimm die Jordan-Form (jordan_J, jordan_P)")
    w, V = np.linalg.eig(M)
    if known is None and (not np.all(np.isfinite(V)) or np.linalg.cond(V) > 1e10):
        _bad("eig", "die Matrix ist numerisch nicht diagonalisierbar (Eigenvektoren fast abhängig); nimm die Jordan-Form")
    if np.linalg.norm(M @ V - V * w) > 1e-8 * max(float(np.linalg.norm(M)), 1e-300) * n:
        _bad("eig", "die Eigenzerlegung ist numerisch nicht zuverlässig")
    return {"V": _realify(V, False), "D": np.diag(_realify(w, False))}


# ----------------------------------------------------------------------------- Normalformen über ℤ und ℚ
def _intmat(A, who):
    M = _mat(A, who)
    if np.iscomplexobj(M) and np.any(M.imag):
        _bad(who, "nur für ganzzahlige Matrizen")
    M = np.real(M)
    if np.any(M != np.floor(M)):
        _bad(who, "nur für ganzzahlige Matrizen")
    if max(M.shape) > NORMAL_MAX:
        _bad(who, f"höchstens {NORMAL_MAX} Zeilen und Spalten")
    return [[int(v) for v in row] for row in M]


def _iid(n):
    return [[int(i == j) for j in range(n)] for i in range(n)]


def _iarr(M, rows, cols, who=None):
    """Ganze Zahlen -> float; mit ``who`` Fehler, sobald ein Wert nicht mehr exakt darstellbar ist (über 2^53)."""
    if not M:
        return np.zeros((rows, cols))
    if who and any(abs(v) > 2 ** 53 for r in M for v in r):
        _bad(who, "ein exakter Eintrag ist grösser als 2^53 und passt nicht unverfälscht in eine Gleitkommazahl")
    try:
        return np.array([[float(v) for v in r] for r in M], dtype=float)
    except OverflowError as e:
        raise E.CalcError("Der exakte Wert ist für eine Gleitkommazahl zu gross") from e


def _near(a, b):
    """Ganzzahliger Quotient mit symmetrischem Rest: hält die Einträge der Transformationen klein."""
    return (2 * a + abs(b)) // (2 * abs(b)) * (1 if b > 0 else -1)


def _imul(A, B):
    Bt = list(zip(*B))
    return [[sum(a * b for a, b in zip(row, col) if a and b) for col in Bt] for row in A]


def _is_diag(S):
    return all(not v or i == j for i, r in enumerate(S) for j, v in enumerate(r))


def _smith(M):
    """Smith-Normalform über ℤ: U·M·V = S mit unimodularen U, V und d₁ | d₂ | …

    Erst abwechselnd Zeilen- und Spalten-Hermite-Form bis zur Diagonale (hält U und V klein), dann die Teilbarkeitskette."""
    m, n = len(M), len(M[0])
    S = [list(r) for r in M]
    U, V = _iid(m), _iid(n)
    for _ in range(4 * (m + n)):
        if _is_diag(S):
            break
        S, U1 = _hermite(S)
        U = _imul(U1, U)
        if _is_diag(S):
            break
        H, V1 = _hermite([list(r) for r in zip(*S)])
        S = [list(r) for r in zip(*H)]
        V = _imul(V, [list(r) for r in zip(*V1)])
    S, U2, V2 = _smith_core(S)
    return S, _imul(U2, U), _imul(V, V2)


def _smith_core(M):
    """Elimination mit kleinstem Pivot; stellt auch die Teilbarkeit d₁ | d₂ | … her."""
    m, n = len(M), len(M[0])
    S = [list(r) for r in M]
    U, V = _iid(m), _iid(n)

    def swap_rows(a, b):
        S[a], S[b] = S[b], S[a]
        U[a], U[b] = U[b], U[a]

    def swap_cols(a, b):
        for r in S:
            r[a], r[b] = r[b], r[a]
        for r in V:
            r[a], r[b] = r[b], r[a]

    def add_row(a, b, q):                                       # Zeile a += q · Zeile b
        S[a] = [x + q * y for x, y in zip(S[a], S[b])]
        U[a] = [x + q * y for x, y in zip(U[a], U[b])]

    def add_col(a, b, q):
        for r in S:
            r[a] += q * r[b]
        for r in V:
            r[a] += q * r[b]

    t = 0
    while t < min(m, n):
        best = None
        for i in range(t, m):
            for j in range(t, n):
                if S[i][j] and (best is None or abs(S[i][j]) < abs(S[best[0]][best[1]])):
                    best = (i, j)
        if best is None:
            break
        swap_rows(t, best[0])
        swap_cols(t, best[1])
        while True:
            again = False
            for i in range(t + 1, m):
                if S[i][t]:
                    add_row(i, t, -_near(S[i][t], S[t][t]))
                    if S[i][t]:
                        swap_rows(t, i)
                        again = True
            for j in range(t + 1, n):
                if S[t][j]:
                    add_col(j, t, -_near(S[t][j], S[t][t]))
                    if S[t][j]:
                        swap_cols(t, j)
                        again = True
            if again:
                continue
            if any(S[i][t] for i in range(t + 1, m)) or any(S[t][j] for j in range(t + 1, n)):
                continue
            bad = next(((i, j) for i in range(t + 1, m) for j in range(t + 1, n) if S[i][j] % S[t][t]), None)
            if bad is None:
                break
            add_row(t, bad[0], 1)
        if S[t][t] < 0:
            S[t] = [-x for x in S[t]]
            U[t] = [-x for x in U[t]]
        t += 1
    return S, U, V


def _d_smith(A, keys=("U", "S", "V")):
    M = _intmat(A, "smith")
    S, U, V = _smith(M)
    m, n = len(M), len(M[0])
    parts = {"U": (U, m, m), "S": (S, m, n), "V": (V, n, n)}
    return {k: _iarr(parts[k][0], parts[k][1], parts[k][2], f"smith ({k})") for k in keys}


def _hermite(M):
    """Hermite-Normalform (Zeilen): U·M = H, Pivots positiv, Einträge über einem Pivot in [0, Pivot)."""
    m, n = len(M), len(M[0])
    H = [list(r) for r in M]
    U = _iid(m)
    r = 0
    for c in range(n):
        if r >= m:
            break
        while True:
            nz = [i for i in range(r, m) if H[i][c]]
            if len(nz) <= 1:
                break
            p = min(nz, key=lambda i: abs(H[i][c]))
            for i in nz:
                if i != p:
                    q = H[i][c] // H[p][c]
                    H[i] = [x - q * y for x, y in zip(H[i], H[p])]
                    U[i] = [x - q * y for x, y in zip(U[i], U[p])]
        if not nz:
            continue
        p = nz[0]
        H[r], H[p] = H[p], H[r]
        U[r], U[p] = U[p], U[r]
        if H[r][c] < 0:
            H[r] = [-x for x in H[r]]
            U[r] = [-x for x in U[r]]
        for i in range(r):
            q = H[i][c] // H[r][c]
            if q:
                H[i] = [x - q * y for x, y in zip(H[i], H[r])]
                U[i] = [x - q * y for x, y in zip(U[i], U[r])]
        r += 1
    return H, U


def _d_hermite(A, keys=("U", "H")):
    M = _intmat(A, "hermite")
    H, U = _hermite(M)
    parts = {"U": (U, len(M), len(M)), "H": (H, len(M), len(M[0]))}
    return {k: _iarr(parts[k][0], parts[k][1], parts[k][2], f"hermite ({k})") for k in keys}


def _structure(F, f, mult):
    """Blockgrössen zu einem irreduziblen Faktor f: {Grösse: Anzahl}, aus den Rängen von f(A)^k."""
    n = len(F)
    d = len(f) - 1
    fA = _fpolyval(f, F)
    ranks = [n]
    Mk = None
    while True:
        Mk = fA if Mk is None else _fmul(Mk, fA)
        ranks.append(_frank(Mk))
        if ranks[-1] == n - d * mult or ranks[-1] == ranks[-2]:
            break
    atleast = [(ranks[k - 1] - ranks[k]) // d for k in range(1, len(ranks))] + [0]
    return {k + 1: atleast[k] - atleast[k + 1] for k in range(len(atleast) - 1) if atleast[k] - atleast[k + 1] > 0}


def _exact_small(M, who):
    if M.shape[0] > EXACT_MAX:
        _bad(who, f"exakte Rechnung nur bis {EXACT_MAX}×{EXACT_MAX}")
    return _exact_or_refuse(M, who)


def _chains(N, blocks, iszero, mag, zero, one):
    """Jordan-Ketten für einen Eigenwert: N = A − λI, blocks = {Grösse: Anzahl}. Spalten in Kettenfolge."""
    n = len(N)
    smax = max(blocks)
    idn = [[one if i == j else zero for j in range(n)] for i in range(n)]
    powers = [idn]
    for _ in range(smax):
        powers.append(_mp_mul(powers[-1], N, zero))
    kernels = {s: _fnull(powers[s], iszero, mag) for s in range(1, smax + 1)}

    def reduce(v, basis):
        v = list(v)
        for piv, w in basis:
            if not iszero(v[piv]):
                f = v[piv] / w[piv]
                v = [a - f * b for a, b in zip(v, w)]
                v[piv] = zero
        return v

    def lead(v):
        if mag is None:
            return next((t for t, x in enumerate(v) if not iszero(x)), None)
        t = max(range(n), key=lambda q: mag(v[q]))
        return None if iszero(v[t]) else t

    tops = []
    for s in range(smax, 0, -1):
        need = blocks.get(s, 0)
        if not need:
            continue
        basis = []
        seed = list(kernels.get(s - 1, [])) if s > 1 else []
        for t, top in tops:
            if t > s:
                seed.append(_mp_vec(powers[t - s], top, zero))
        for v in seed:
            r = reduce(v, basis)
            p = lead(r)
            if p is not None:
                basis.append((p, r))
        for cand in kernels[s]:
            if not need:
                break
            r = reduce(cand, basis)
            p = lead(r)
            if p is not None:
                basis.append((p, r))
                tops.append((s, cand))
                need -= 1
        if need:
            raise E.CalcError("jordan: Ketten konnten nicht aufgebaut werden")
    cols = []
    sizes = []
    for s, top in tops:
        sizes.append(s)
        for e in range(s - 1, -1, -1):
            cols.append(_mp_vec(powers[e], top, zero))
    return cols, sizes


def _mp_mul(A, B, zero):
    p = len(B[0])
    out = []
    for row in A:
        o = [zero] * p
        for k, a in enumerate(row):
            if a != 0:
                for j, b in enumerate(B[k]):
                    if b != 0:
                        o[j] = o[j] + a * b
        out.append(o)
    return out


def _mp_vec(A, v, zero):
    out = []
    for row in A:
        s = zero
        for a, b in zip(row, v):
            if a != 0 and b != 0:
                s = s + a * b
        out.append(s)
    return out


def _sort_key(z):
    z = complex(z)
    return (round(z.real, 9), round(z.imag, 9))


def _jordan(M, who="jordan"):
    F = _exact_small(M, who)
    n = len(F)
    gauss = _is_gauss(F)
    facs = _factor(_fcharpoly(F), gauss, who)
    mm = _mpmath(who).MPContext()
    mm.dps = 80
    groups = []
    for f, mult in facs:
        blocks = _structure(F, f, mult)
        d = len(f) - 1
        if d == 1:
            lam = -f[1] / f[0]
            N = [[F[i][j] - (lam if i == j else 0) for j in range(n)] for i in range(n)]
            zero = N[0][0] * 0
            cols, sizes = _chains(N, blocks, lambda v: not v, None, zero, zero + 1)
            groups.append((_fnum(lam), sizes, [[_fnum(x) for x in col] for col in cols]))
            continue
        to_mp = (lambda v: mm.mpc(mm.mpf(v.re.numerator) / v.re.denominator, mm.mpf(v.im.numerator) / v.im.denominator))\
            if gauss else (lambda v: mm.mpf(Fraction(v).numerator) / Fraction(v).denominator)
        try:
            roots = mm.polyroots([to_mp(c) for c in f], maxsteps=500, extraprec=400)
        except mm.NoConvergence as e:
            raise E.CalcError(f"{who}: Eigenwerte konvergieren nicht") from e
        tol = mm.mpf(10) ** (-40)
        Fm = [[to_mp(v) for v in r] for r in F]
        for lam in roots:
            lam = mm.mpc(lam)
            N = [[Fm[i][j] - (lam if i == j else 0) for j in range(n)] for i in range(n)]
            cols, sizes = _chains(N, blocks, lambda v: abs(v) < tol, lambda v: abs(v), mm.mpc(0), mm.mpc(1))
            groups.append((complex(lam), sizes, [[complex(x) for x in col] for col in cols]))
    groups.sort(key=lambda g: _sort_key(g[0]))
    J = np.zeros((n, n), dtype=complex)
    P = np.zeros((n, n), dtype=complex)
    k = 0
    for lam, sizes, cols in groups:
        c = 0
        for s in sizes:
            for t in range(s):
                J[k + t, k + t] = lam
                if t:
                    J[k + t - 1, k + t] = 1
                P[:, k + t] = cols[c]
                c += 1
            k += s
    tiny = 1e-13 * max(float(np.max(np.abs(M))), 1.0)
    J.imag[np.abs(J.imag) <= tiny] = 0
    P.imag[np.abs(P.imag) <= 1e-13 * max(float(np.max(np.abs(P))), 1.0)] = 0
    return {"P": _realify(P, False), "J": _realify(J, False)}


def _d_jordan(A):
    return _jordan(_sqm(A, "jordan"))


def _invariants(F, who):
    """Invariantenteiler d₁ | d₂ | … | d_r über dem Grundkörper (normiert, höchste Potenz zuerst)."""
    n = len(F)
    gauss = _is_gauss(F)
    expo = []
    for f, mult in _factor(_fcharpoly(F), gauss, who):
        blocks = _structure(F, f, mult)
        es = sorted((s for s, cnt in blocks.items() for _ in range(cnt)), reverse=True)
        expo.append((f, es))
    r = max((len(es) for _, es in expo), default=0)
    out = []
    for t in range(r):
        d = [Fraction(1)]
        for f, es in expo:
            if t < len(es):
                for _ in range(es[t]):
                    d = _pmul(d, f)
        out.append(d)
    out.reverse()
    if sum(len(d) - 1 for d in out) != n:
        raise E.CalcError(f"{who}: interner Fehler bei den Invariantenteilern")
    return out


def _d_frobenius(A):
    """A = P·C·P⁻¹; C aus Begleitmatrizen (Einsen unter der Diagonale, letzte Spalte −Koeffizienten), d₁ | d₂ | …"""
    who = "frobenius"
    M = _sqm(A, who)
    F = _exact_small(M, who)
    n = len(F)
    inv = _invariants(F, who)
    zero = Fraction(0)
    C = [[zero] * n for _ in range(n)]
    k = 0
    for d in inv:
        deg = len(d) - 1
        for t in range(deg):
            if t:
                C[k + t][k + t - 1] = Fraction(1)
            C[k + t][k + deg - 1] = -d[deg - t]
        k += deg
    # P: je Block ein Vektor aus ker d(A), daraus die Krylov-Spalten; reproduzierbar gewählt
    kernels = [_fnull(_fpolyval(d, F)) for d in inv]
    rng = random.Random(0)
    P = None
    for attempt in range(200):
        cols = []
        for d, ker in zip(inv, kernels):
            v = [zero] * n
            for b in ker:
                w = rng.randint(-3 - attempt, 3 + attempt) or 1
                v = [x + w * y for x, y in zip(v, b)]
            for _ in range(len(d) - 1):
                cols.append(v)
                v = [sum((F[i][j] * v[j] for j in range(n)), zero) for i in range(n)]
        Pt = [[cols[j][i] for j in range(n)] for i in range(n)]
        if _frank(Pt) == n:
            P = Pt
            break
    if P is None:
        raise E.CalcError(f"{who}: keine Transformationsmatrix gefunden")
    return {"P": _farr(P), "C": _farr(C)}


def _rankfact(M, who="rankfact"):
    F = _exact(M) if min(M.shape) <= 40 else None
    if F is not None:
        R, piv = _gauss(F)
        if not piv:
            _bad(who, "die Nullmatrix hat keine Rangfaktorisierung")
        return _farr([[F[i][j] for j in piv] for i in range(len(F))]), _farr(R[:len(piv)])
    tol = max(M.shape) * _EPS * float(np.max(_svals(M)))
    R, piv = _gauss(M.tolist(), iszero=lambda v: abs(v) <= tol, mag=abs)
    if not piv:
        _bad(who, "die Nullmatrix hat keine Rangfaktorisierung")
    return M[:, piv].copy(), np.array(R[:len(piv)], dtype=M.dtype)


def _d_rankfact(A):
    C, F = _rankfact(_mat(A, "rankfact"))
    return {"C": C, "F": F}


# ----------------------------------------------------------------------------- Unterräume
def _basis_arr(vs, n):
    """Liste exakter Spaltenvektoren -> n×k-Feld (k = 0: leere Matrix)."""
    if not vs:
        return np.zeros((n, 0))
    return _farr([[v[i] for v in vs] for i in range(n)])


def _f_nullspace(c, A):
    M = _mat(A, "nullspace")
    F = _exact(M) if min(M.shape) <= 40 else None
    if F is not None:
        return _basis_arr(_fnull(F), M.shape[1])
    return _onb_null(M)


def _onb_null(M):
    U, s, Vh = np.linalg.svd(M, full_matrices=True)
    r = int(np.sum(s > _svd_tol(M, s)))
    return Vh[r:].conj().T


def _onb_col(M):
    U, s, Vh = np.linalg.svd(M, full_matrices=False)
    r = int(np.sum(s > _svd_tol(M, s)))
    return U[:, :r]


def _f_colspace(c, A):
    M = _mat(A, "colspace")
    return M[:, _echelon(M)[1]].copy()


def _f_rowspace(c, A):
    """Basis des Zeilenraums als Spalten (die von null verschiedenen Zeilen der reduzierten Stufenform, transponiert)."""
    M = _mat(A, "rowspace")
    F = _exact(M) if min(M.shape) <= 40 else None
    if F is not None:
        R, piv = _gauss(F)
        return _basis_arr(R[:len(piv)], M.shape[1])
    return _onb_col(M.conj().T)


def _f_leftnull(c, A):
    M = _mat(A, "leftnull")
    F = _exact(M.T) if min(M.shape) <= 40 else None
    if F is not None:
        return _basis_arr(_fnull([[v.conjugate() for v in r] for r in F]), M.shape[0])
    return _onb_null(M.conj().T)


def _f_orth(c, A):
    return _onb_col(_mat(A, "orth"))


def _f_onb_null(c, A):
    return _onb_null(_mat(A, "onb_null"))


def _f_onb_row(c, A):
    return _onb_col(_mat(A, "onb_row").conj().T)


def _f_onb_left(c, A):
    return _onb_null(_mat(A, "onb_left").conj().T)


def _f_gramschmidt(c, A):
    """Modifiziertes Gram–Schmidt mit Nachorthogonalisierung; abhängige Spalten fallen weg."""
    M = _mat(A, "gramschmidt").astype(complex if np.iscomplexobj(A) else float)
    tol = max(M.shape) * _EPS * max(float(np.max(np.linalg.norm(M, axis=0))), 1e-300)
    Q = []
    dropped = 0
    for k in range(M.shape[1]):
        v = M[:, k].copy()
        for _ in range(2):
            for q in Q:
                v -= q * np.vdot(q, v)
        nv = float(np.linalg.norm(v))
        if nv <= tol:
            dropped += 1
            continue
        Q.append(v / nv)
    if dropped and hasattr(c, "note"):
        c.note(f"gramschmidt: {dropped} linear abhängige Spalte(n) entfernt")
    if not Q:
        return np.zeros((M.shape[0], 0))
    return np.column_stack(Q)


# ----------------------------------------------------------------------------- Spektrum
def _f_charpoly(c, A):
    M = _sqm(A, "charpoly")
    n = M.shape[0]
    F = _exact(M) if n <= POLY_MAX else None
    if F is not None:
        return _fvec(_fcharpoly(F))
    if n > SCHUR_MAX:
        _bad("charpoly", f"höchstens {SCHUR_MAX}×{SCHUR_MAX}")
    if hasattr(c, "note"):
        c.note("charpoly: numerisch über die Eigenwerte berechnet")
    p = np.poly(np.linalg.eigvals(M))
    return _realify(p, not np.iscomplexobj(M))


def _f_minpoly(c, A):
    M = _sqm(A, "minpoly")
    if M.shape[0] > POLY_MAX:
        _bad("minpoly", f"exakte Rechnung nur bis {POLY_MAX}×{POLY_MAX}")
    F = _exact_or_refuse(M, "minpoly")
    if M.shape[0] > POLY_MAX_RATIONAL and not _all_int(F):
        _bad("minpoly", f"exakte Rechnung mit Brüchen nur bis {POLY_MAX_RATIONAL}×{POLY_MAX_RATIONAL}")
    return _fvec(_fminpoly(F))


def _f_specrad(c, A):
    return float(np.max(np.abs(np.linalg.eigvals(_sqm(A, "specrad")))))


def _f_singvals(c, A):
    return _svals(_mat(A, "singvals"))


def _eig_table(M, who):
    """[(λ, algebraisch, geometrisch), …]; exakt bei rationalen Einträgen, sonst mit Häufung der Eigenwerte."""
    n = M.shape[0]
    F = _exact(M) if n <= EXACT_MAX and _have_sympy() else None     # ohne sympy: numerisch
    out = []
    if F is not None:
        mm = _mpmath(who).MPContext()
        mm.dps = 60
        for f, mult in _factor(_fcharpoly(F), _is_gauss(F), who):
            d = len(f) - 1
            geo = (n - _frank(_fpolyval(f, F))) // d
            if d == 1:
                out.append((_fnum(-f[1] / f[0]), mult, geo))
            else:
                to_mp = (lambda v: mm.mpc(mm.mpf(v.re.numerator) / v.re.denominator,
                                          mm.mpf(v.im.numerator) / v.im.denominator)) if isinstance(f[0], _G) \
                    else (lambda v: mm.mpf(Fraction(v).numerator) / Fraction(v).denominator)
                for z in mm.polyroots([to_mp(v) for v in f], maxsteps=500, extraprec=300):
                    w = complex(z)
                    out.append((w.real if abs(w.imag) <= 1e-30 else w, mult, geo))
        out.sort(key=lambda r: _sort_key(r[0]))
        return out, True
    w = np.linalg.eigvals(M)
    scale = max(float(np.linalg.norm(M, 2)), 1e-300)
    tol = 1e-6 * scale
    left = list(w)
    while left:
        z = left[0]
        group = [v for v in left if abs(v - z) <= tol]
        left = [v for v in left if abs(v - z) > tol]
        lam = complex(np.mean(group))
        lam = lam.real if abs(lam.imag) <= 1e-10 * scale else lam
        geo = M.shape[0] - _num_rank_tol(M - lam * np.eye(n), 1e-7 * scale)
        out.append((lam, len(group), max(geo, 1)))
    out.sort(key=lambda r: _sort_key(r[0]))
    return out, False


def _num_rank_tol(M, tol):
    return int(np.sum(_svals(M) > tol))


def _note_numeric(c, exact, who):
    if not exact and hasattr(c, "note"):
        c.note(f"{who}: numerisch; Eigenwerte im Abstand bis 1e-6·‖A‖ gelten als gleich")


def _f_eigmult(c, A):
    """Tabelle je verschiedenem Eigenwert: λ, algebraische und geometrische Vielfachheit."""
    tab, exact = _eig_table(_sqm(A, "eigmult"), "eigmult")
    _note_numeric(c, exact, "eigmult")
    cplx = any(isinstance(r[0], complex) and r[0].imag != 0 for r in tab)
    return np.array([[r[0], r[1], r[2]] for r in tab], dtype=complex if cplx else float)


def _mult_of(c, A, lam, pos, who):
    tab, exact = _eig_table(_sqm(A, who), who)
    _note_numeric(c, exact, who)
    z = complex(_scalar(lam, who, "Eigenwert"))
    for row in tab:
        if abs(complex(row[0]) - z) <= 1e-9 * max(1.0, abs(z)):
            return float(row[pos])
    return 0.0


def _f_algmult(c, A, lam):
    return _mult_of(c, A, lam, 1, "algmult")


def _f_geomult(c, A, lam):
    return _mult_of(c, A, lam, 2, "geomult")


def _inertia(M, who):
    _hermitian(M, who)
    n = M.shape[0]
    F = _exact(M) if n <= POLY_MAX else None
    if F is not None:
        cp = [v.re if isinstance(v, _G) else v for v in _fcharpoly(F)]     # hermitesch: reelle Koeffizienten
        zero = 0
        while zero < n and cp[n - zero] == 0:
            zero += 1
        core = cp[:n - zero + 1]

        def changes(seq):
            s = [v for v in seq if v != 0]
            return sum(1 for a, b in zip(s, s[1:]) if (a > 0) != (b > 0))

        pos = changes(core)                                     # alle Wurzeln reell: Descartes ist exakt
        neg = n - zero - pos
        return pos, neg, zero
    w = np.linalg.eigvalsh((M + M.conj().T) / 2)
    tol = n * _EPS * max(float(np.max(np.abs(w))), 1e-300)
    return int(np.sum(w > tol)), int(np.sum(w < -tol)), int(np.sum(np.abs(w) <= tol))


def _f_inertia(c, A):
    return np.array(_inertia(_sqm(A, "inertia"), "inertia"), dtype=float)


def _f_signature(c, A):
    p, q, _z = _inertia(_sqm(A, "signature"), "signature")
    return float(p - q)


def _f_gershgorin(c, A):
    """Zeilenkreise: je Zeile Mittelpunkt und Radius."""
    M = _sqm(A, "gershgorin")
    d = np.diag(M)
    rad = np.sum(np.abs(M), axis=1) - np.abs(d)
    return np.column_stack([d, rad])


def _pencil_exact(F, G, who):
    """Koeffizienten von det(A − t·B) (höchste Potenz zuerst, Grad n) durch Interpolation an n+1 Stellen."""
    n = len(F)
    xs = [Fraction(k) for k in range(n + 1)]
    ys = []
    for t in xs:
        ys.append(_fdet([[F[i][j] - t * G[i][j] for j in range(n)] for i in range(n)]))
    coeffs = [Fraction(0)] * (n + 1)                            # niedrigste Potenz zuerst
    for k, xk in enumerate(xs):
        basis = [Fraction(1)]
        denom = Fraction(1)
        for q, xq in enumerate(xs):
            if q != k:
                basis = [(basis[t - 1] if t else 0) - xq * (basis[t] if t < len(basis) else 0)
                         for t in range(len(basis) + 1)]
                denom *= xk - xq
        for t, b in enumerate(basis):
            coeffs[t] = coeffs[t] + ys[k] * b / denom
    return coeffs[::-1]


def _geig_exact(F, G, who):
    n = len(F)
    gauss = _is_gauss(F) or _is_gauss(G)
    p = _pencil_exact(F, G, who)
    if not any(p):
        _bad(who, "das Matrixbüschel ist singulär (det(A − λB) ≡ 0), die Eigenwerte sind nicht definiert")
    p = _ptrim(p)
    deg = len(p) - 1
    vals = []
    if deg:
        mm = _mpmath(who).MPContext()
        mm.dps = 60
        lead = p[0]
        for f, mult in _factor([c / lead for c in p], gauss, who):
            if len(f) == 2:
                vals += [_fnum(-f[1] / f[0])] * mult
            else:
                to_mp = (lambda v: mm.mpc(mm.mpf(_G.of(v).re.numerator) / _G.of(v).re.denominator,
                                          mm.mpf(_G.of(v).im.numerator) / _G.of(v).im.denominator))
                for z in mm.polyroots([to_mp(v) for v in f], maxsteps=500, extraprec=300):
                    w = complex(z)
                    vals += [w.real if abs(w.imag) <= 1e-30 else w] * mult
    return vals, n - deg


def _f_geig(c, A, B):
    """Eigenwerte von A·x = λ·B·x; unendliche Eigenwerte (singuläres B) stehen als inf am Ende."""
    X, Y = _sqm(A, "geig"), _sqm(B, "geig")
    _same(X, Y, "geig")
    n = X.shape[0]
    F = _exact(X) if n <= POLY_MAX and _have_sympy() else None  # ohne sympy: QZ
    G = _exact(Y) if F is not None else None
    if F is not None and G is not None:
        vals, ninf = _geig_exact(F, G, "geig")
    else:
        S, T, _Q, _Z = _qz(X, Y, "geig")
        at = 10 * n * _EPS * max(float(np.linalg.norm(X)), 1e-300)
        bt = 10 * n * _EPS * max(float(np.linalg.norm(Y)), 1e-300)
        vals, ninf = [], 0
        for a, b in zip(np.diag(S), np.diag(T)):
            if abs(b) <= bt:
                if abs(a) <= at:
                    _bad("geig", "das Matrixbüschel ist singulär (α = β = 0), die Eigenwerte sind nicht definiert")
                ninf += 1
            else:
                vals.append(complex(a / b))
        scale = max((abs(v) for v in vals), default=1.0)
        vals = [v.real if abs(v.imag) <= 1e-12 * max(abs(v), scale * 1e-3) else v for v in vals]
    vals.sort(key=_sort_key)
    if any(isinstance(v, complex) and v.imag != 0 for v in vals):
        return np.array(vals + [complex(math.inf, 0)] * ninf, dtype=complex)
    return np.array([float(np.real(v)) for v in vals] + [math.inf] * ninf, dtype=float)


def _fov_f(A, th):
    """λ_max von H(θ) = (e^{iθ}A + e^{−iθ}Aᴴ)/2 für viele θ."""
    th = np.atleast_1d(th)
    z = np.exp(1j * th)[:, None, None]
    H = (z * A + np.conj(z) * A.conj().T) / 2
    return np.linalg.eigvalsh(H)[:, -1]


def _numrad(A):
    """Numerischer Radius: Gitter, Verfeinerung und Niveau-Test nach Mengi–Overton (keine Stelle mit grösserem Wert)."""
    n = A.shape[0]
    if n > NUMRAD_MAX:
        _bad("numrad", f"höchstens {NUMRAD_MAX}×{NUMRAD_MAX}")
    if not np.any(A):
        return 0.0
    if n == 1:
        return float(abs(A[0, 0]))
    grid =np.linspace(0, 2 * np.pi, max(720, 32 * n), endpoint=False)
    f = _fov_f(A, grid)
    h = grid[1] - grid[0]

    def refine(t0):
        g = (math.sqrt(5) - 1) / 2
        a, b = t0 - h, t0 + h
        x1, x2 = b - g * (b - a), a + g * (b - a)
        f1, f2 = float(_fov_f(A, x1)[0]), float(_fov_f(A, x2)[0])
        for _ in range(60):
            if f1 < f2:
                a, x1, f1 = x1, x2, f2
                x2 = a + g * (b - a)
                f2 = float(_fov_f(A, x2)[0])
            else:
                b, x2, f2 = x2, x1, f1
                x1 = b - g * (b - a)
                f1 = float(_fov_f(A, x1)[0])
        return max(f1, f2)

    peaks = [i for i in range(len(f)) if f[i] >= f[i - 1] and f[i] >= f[(i + 1) % len(f)]]
    peaks = sorted(peaks, key=lambda i: f[i], reverse=True)[:12]
    best = max(float(np.max(f)), max(refine(grid[i]) for i in peaks))
    scale = float(np.linalg.norm(A, 2))
    base = int(np.argmin(f))                                    # Bezug θ₀: dort ist H(θ₀) weit unter dem Niveau
    R = np.exp(1j * grid[base]) * A
    for _ in range(30):
        level = best + 1e-10 * scale
        C2 = R + R.conj().T - 2 * level * np.eye(n)
        C1 = 2 * (R - R.conj().T)
        C0 = R + R.conj().T + 2 * level * np.eye(n)
        try:
            top = np.linalg.solve(C2, np.column_stack([C0, C1]))
        except np.linalg.LinAlgError:
            break
        comp = np.block([[np.zeros((n, n)), np.eye(n)], [-top[:, :n], -top[:, n:]]])
        s = np.linalg.eigvals(comp)
        on = s[np.abs(s.real) <= 1e-7 * np.maximum(1.0, np.abs(s))]
        if on.size < 2:
            break
        zs = (on + 1) / (on - 1)
        th = np.sort(np.mod(np.angle(zs) + grid[base], 2 * np.pi))
        mids = (th + np.roll(th, -1)) / 2
        mids[-1] = (th[-1] + th[0] + 2 * np.pi) / 2
        vals = _fov_f(A, mids)
        k = int(np.argmax(vals))
        if vals[k] <= best + 1e-11 * scale:
            break
        best = max(float(vals[k]), refine(mids[k]))
    return best


def _f_numrad(c, A):
    return _numrad(_sqm(A, "numrad"))


def _f_fov(c, A, m=72):
    """Randpunkte des Wertebereichs W(A) (Stützgeraden nach Johnson), m Richtungen."""
    M = _sqm(A, "fov").astype(complex)
    k = _int(m, "fov", "Anzahl", 3, 2000)
    th = np.linspace(0, 2 * np.pi, k, endpoint=False)
    z = np.exp(1j * th)[:, None, None]
    H = (z * M + np.conj(z) * M.conj().T) / 2
    _w, V = np.linalg.eigh(H)
    x = V[:, :, -1]
    return np.array([np.vdot(v, M @ v) for v in x], dtype=complex)


def _f_rayleigh(c, A, x):
    M = _sqm(A, "rayleigh")
    v = _vector(x, "rayleigh")
    if v.size != M.shape[0]:
        _bad("rayleigh", "die Länge des Vektors passt nicht zur Matrix")
    d = np.vdot(v, v)
    if d == 0:
        _bad("rayleigh", "der Nullvektor hat keinen Rayleigh-Quotienten")
    return _num(np.vdot(v, M @ v) / d)


# ----------------------------------------------------------------------------- Normen und Kondition
def _pname(p, who):
    if isinstance(p, str):
        s = p.strip().lower()
        names = {"1": 1, "2": 2, "inf": "inf", "∞": "inf", "fro": "fro", "f": "fro", "max": "max", "nuc": "nuc"}
        if s not in names:
            _bad(who, "Norm 1, 2, inf, \"fro\", \"max\" oder \"nuc\" erwartet")
        return names[s]
    v = float(np.real(p))
    if v == 1:
        return 1
    if v == 2:
        return 2
    if math.isinf(v) and v > 0:
        return "inf"
    _bad(who, "Norm 1, 2, inf, \"fro\", \"max\" oder \"nuc\" erwartet")


def _mnorm(M, p):
    if p == 1:
        return float(np.max(np.sum(np.abs(M), axis=0)))
    if p == 2:
        return float(_svals(M)[0])
    if p == "inf":
        return float(np.max(np.sum(np.abs(M), axis=1)))
    if p == "fro":
        return float(np.linalg.norm(M, "fro"))
    if p == "max":
        return float(np.max(np.abs(M)))
    return float(np.sum(_svals(M)))


def _f_mnorm(c, A, p=2.0):
    M = _mat(A, "mnorm")
    return _mnorm(M, _pname(p, "mnorm"))


def _norm_fn(p, who):
    return lambda c, A: _mnorm(_mat(A, who), p)


def _f_schatten(c, A, p):
    M = _mat(A, "schatten")
    if isinstance(p, str) or np.size(p) != 1 or np.iscomplexobj(p):
        _bad("schatten", "p muss eine reelle Zahl sein")
    q = float(np.asarray(p).ravel()[0])                         # inf ist hier erlaubt (Spektralnorm)
    if math.isnan(q) or q < 1:
        _bad("schatten", "p muss mindestens 1 sein")
    s = _svals(M)
    if math.isinf(q):
        return float(s[0])
    top = float(s[0])
    if top == 0:
        return 0.0
    return float(top * np.sum((s / top) ** q) ** (1 / q))


def _f_kyfan(c, A, k):
    M = _mat(A, "kyfan")
    s = _svals(M)
    return float(np.sum(s[:_int(k, "kyfan", "k", 1, s.size)]))


def _f_condp(c, A, p=2.0):
    M = _mat(A, "condp")
    q = _pname(p, "condp")
    if q == 2:
        s = _svals(M)
        return float(s[0] / s[-1]) if s[-1] > _svd_tol(M, s) else math.inf
    if M.shape[0] != M.shape[1]:
        _bad("condp", "diese Norm braucht eine quadratische Matrix; für rechteckige nur die 2-Norm")
    if _rank(M) < M.shape[0]:
        return math.inf
    return _mnorm(M, q) * _mnorm(np.linalg.inv(M), q)


def _f_lognorm(c, A, p=2.0):
    """Logarithmische Norm μ(A) zur 1-, 2- oder ∞-Norm."""
    M = _sqm(A, "lognorm")
    q = _pname(p, "lognorm")
    if q == 2:
        return float(np.linalg.eigvalsh((M + M.conj().T) / 2)[-1])
    if q not in (1, "inf"):
        _bad("lognorm", "nur für die Normen 1, 2 und inf")
    B = M if q == "inf" else M.T
    d = np.real(np.diag(B))
    return float(np.max(d + np.sum(np.abs(B), axis=1) - np.abs(np.diag(B))))


# ----------------------------------------------------------------------------- Matrixfunktionen
_PADE = {3: (120., 60., 12., 1.),
         5: (30240., 15120., 3360., 420., 30., 1.),
         7: (17297280., 8648640., 1995840., 277200., 25200., 1512., 56., 1.),
         9: (17643225600., 8821612800., 2075673600., 302702400., 30270240., 2162160., 110880., 3960., 90., 1.),
         13: (64764752532480000., 32382376266240000., 7771770303897600., 1187353796428800., 129060195264000.,
              10559470521600., 670442572800., 33522128640., 1323241920., 40840800., 960960., 16380., 182., 1.)}
_THETA = {3: 1.495585217958292e-2, 5: 2.539398330063230e-1, 7: 9.504178996162932e-1, 9: 2.097847961257068e0,
          13: 4.25e0}


def _expm(A, who="expm"):
    """Padé-Skalieren-und-Quadrieren (Higham 2005, Skalierung nach Al-Mohy–Higham 2009)."""
    n = A.shape[0]
    I = np.eye(n, dtype=A.dtype)
    if not np.any(A):
        return I.copy()
    A2 = A @ A
    A4 = A2 @ A2
    A6 = A4 @ A2
    d4, d6 = _opnorm1(A4) ** 0.25, _opnorm1(A6) ** (1 / 6)
    eta1 = max(d4, d6)

    def uv(m, B, pw):
        b = _PADE[m]
        if m == 13:
            P2, P4, P6 = pw
            W1 = b[13] * P6 + b[11] * P4 + b[9] * P2
            W2 = b[7] * P6 + b[5] * P4 + b[3] * P2 + b[1] * I
            Z1 = b[12] * P6 + b[10] * P4 + b[8] * P2
            Z2 = b[6] * P6 + b[4] * P4 + b[2] * P2 + b[0] * I
            return B @ (P6 @ W1 + W2), P6 @ Z1 + Z2
        U = b[1] * I
        V = b[0] * I
        for k in range(1, (m - 1) // 2 + 1):
            P = pw[k - 1]
            U = U + b[2 * k + 1] * P
            V = V + b[2 * k] * P
        return B @ U, V

    def finish(U, V, s):
        R = _solve(V - U, V + U, who)
        for _ in range(s):
            R = R @ R
            if not np.all(np.isfinite(R)):
                _bad(who, "das Ergebnis ist für Gleitkommazahlen zu gross")
        return R

    if eta1 <= _THETA[3]:
        return finish(*uv(3, A, [A2]), 0)
    if eta1 <= _THETA[5]:
        return finish(*uv(5, A, [A2, A4]), 0)
    A8 = A4 @ A4
    eta3 = max(d6, _opnorm1(A8) ** 0.125)
    if eta3 <= _THETA[7]:
        return finish(*uv(7, A, [A2, A4, A6]), 0)
    if eta3 <= _THETA[9]:
        return finish(*uv(9, A, [A2, A4, A6, A8]), 0)
    eta4 = max(_opnorm1(A8) ** 0.125, _opnorm1(A8 @ A2) ** 0.1)
    eta5 = min(eta3, eta4)
    s = max(int(math.ceil(math.log2(eta5 / _THETA[13]))), 0)
    if s > 1000:
        _bad(who, "die Norm ist zu gross")
    B = A / 2.0 ** s
    f2, f4, f6 = 4.0 ** -s, 16.0 ** -s, 64.0 ** -s
    return finish(*uv(13, B, (A2 * f2, A4 * f4, A6 * f6)), s)


def _f_expm(c, A):
    return _expm(_sqm(A, "expm"))


def _negative_root_exact(M):
    """Rationale reelle Matrix: hat das charakteristische Polynom eine Nullstelle < 0? None, wenn nicht entscheidbar."""
    n = M.shape[0]
    if n > POLY_MAX or (np.iscomplexobj(M) and np.any(M.imag)):
        return None
    F = _exact(np.real(M))
    if F is None:
        return None
    try:
        import sympy as sp
    except ImportError:
        return None
    x = sp.Symbol("x")
    cp = [sp.Rational(c.numerator, c.denominator) for c in _fcharpoly(F)]
    P = sp.Poly(cp, x, domain=sp.QQ)
    if P.eval(0) == 0:
        P = sp.Poly(sp.quo(P, sp.Poly(x, x, domain=sp.QQ) ** (n - len(_ptrim_low(cp)) + 1), x), x, domain=sp.QQ)
    return P.degree() > 0 and P.count_roots(None, 0) > 0


def _ptrim_low(cp):
    """Koeffizienten ohne die Nullen am niedrigen Ende (höchste Potenz zuerst)."""
    k = len(cp)
    while k > 1 and cp[k - 1] == 0:
        k -= 1
    return cp[:k]


def _spectrum_check(T, who, what, M=None):
    """Eigenwerte auf der negativen reellen Achse: kein Hauptwert. Rationale Matrizen werden exakt geprüft; sonst gilt
    ein Abstand bis eps^(1/k) als „auf der Achse“, weil defekte Eigenwerte um so viel aufspalten."""
    known = None if M is None else _negative_root_exact(M)
    msg = f"die Matrix hat einen Eigenwert auf der negativen reellen Achse; {what} hat dort keinen Hauptwert"
    if known is True:
        _bad(who, msg)
    if known is False:
        return
    n = T.shape[0]
    tol = max(1e-7, _EPS ** (1 / min(max(n, 2), 4)))
    for z in np.diag(T):
        if z.real < 0 and abs(z.imag) <= tol * abs(z):
            _bad(who, f"die Matrix hat den Eigenwert {z.real:.6g} auf (oder numerisch an) der negativen reellen Achse; "
                      f"{what} hat dort keinen Hauptwert")


def _sqrt_tri(T):
    """Björck–Hammarling: Wurzel einer oberen Dreiecksmatrix (Diagonale ohne negative reelle Werte und ohne 0)."""
    n = T.shape[0]
    R = np.zeros_like(T)
    for j in range(n):
        R[j, j] = cmath.sqrt(T[j, j])
        for i in range(j - 1, -1, -1):
            s = T[i, j] - R[i, i + 1:j] @ R[i + 1:j, j] if j > i + 1 else T[i, j]
            R[i, j] = s / (R[i, i] + R[j, j])
    return R


def _sqrtm_ns(M, who="sqrtm"):
    T, U = _schur_c(M, who)
    _spectrum_check(T, who, "die Wurzel", M)
    return U @ _sqrt_tri(T) @ U.conj().T


def _core_parts(M, who, what):
    """Für singuläres A mit Index 1: E = A·A# und B = A + I − E (invertierbar, gleiche Eigenwerte ≠ 0, sonst 1)."""
    if _index_of(M) > 1:
        _bad(who, f"der Eigenwert 0 ist defekt (Jordan-Block ≥ 2); {what} existiert nicht als Hauptwert")
    G = _group(M, who)
    P = M @ G
    return P, M + np.eye(M.shape[0]) - P


def _f_sqrtm(c, A):
    M = _sqm(A, "sqrtm")
    real = not np.iscomplexobj(M)
    if _is_singular(M):
        P, B = _core_parts(M, "sqrtm", "die Wurzel")
        return _realify(_sqrtm_ns(B) @ P, real)
    return _realify(_sqrtm_ns(M), real)


def _logm(M, who="logm"):
    n = M.shape[0]
    if _is_singular(M):
        _bad(who, "die Matrix ist singulär, der Logarithmus existiert nicht")
    T, U = _schur_c(M, who)
    _spectrum_check(T, who, "der Logarithmus", M)
    d0 = np.diag(T).copy()
    I = np.eye(n, dtype=complex)
    k = 0
    while _opnorm1(T - I) > 0.25:
        T = _sqrt_tri(T)
        k += 1
        if k > 100:
            _bad(who, "die Wurzeliteration konvergiert nicht")
    Y = T - I
    x, w = np.polynomial.legendre.leggauss(16)
    x, w = (x + 1) / 2, w / 2
    L = np.zeros((n, n), dtype=complex)
    for xj, wj in zip(x, w):
        L += wj * np.linalg.solve(I + xj * Y, Y)
    L *= 2.0 ** k
    L = np.triu(L)
    L[np.arange(n), np.arange(n)] = np.log(d0)
    return U @ L @ U.conj().T


def _f_logm(c, A):
    M = _sqm(A, "logm")
    return _realify(_logm(M), not np.iscomplexobj(M))


def _powm_ns(M, p, who="powm"):
    if p == 0.5:
        return _sqrtm_ns(M, who)
    q = math.floor(p)
    f = p - q
    X = _expm(f * _logm(M.astype(complex), who), who)
    return np.linalg.matrix_power(M.astype(complex), q) @ X if q else X


def _f_powm(c, A, p):
    M = _sqm(A, "powm")
    e = _real(p, "powm", "Exponent")
    if e == math.floor(e) and abs(e) <= 2 ** 31:
        return _f_mpow(c, M, e)
    real = not np.iscomplexobj(M)
    if _is_singular(M):
        if e < 0:
            _bad("powm", "negative Potenz einer singulären Matrix gibt es nicht")
        P, B = _core_parts(M, "powm", "diese Potenz")
        return _realify(_powm_ns(B, e) @ P, real)
    return _realify(_powm_ns(M, e), real)


def _taylor_sincos(M, hyper):
    """Taylorreihen von sin/cos (sinh/cosh) für ‖M‖₁ ≤ 1."""
    n = M.shape[0]
    X2 = M @ M
    sg = 1.0 if hyper else -1.0
    C = np.eye(n, dtype=M.dtype)
    S = M.copy()
    tc = C.copy()
    ts = M.copy()
    for k in range(1, 40):
        tc = sg * (tc @ X2) / ((2 * k - 1) * (2 * k))
        ts = sg * (ts @ X2) / ((2 * k) * (2 * k + 1))
        C = C + tc
        S = S + ts
        if _opnorm1(tc) + _opnorm1(ts) <= _EPS * 1e-2 * (_opnorm1(C) + _opnorm1(S)):
            break
    return S, C


def _sincos(M, who):
    if _opnorm1(M) <= 1:
        return _taylor_sincos(M, False)
    if not np.iscomplexobj(M):
        X = _expm(M.astype(complex) * 1j, who)
        return X.imag, X.real
    P = _expm(1j * M, who)
    Q = _expm(-1j * M, who)
    return (P - Q) / 2j, (P + Q) / 2


def _sinhcosh(M, who):
    if _opnorm1(M) <= 1:
        return _taylor_sincos(M, True)
    P = _expm(M, who)
    Q = _expm(-M, who)
    return (P - Q) / 2, (P + Q) / 2


def _f_sinm(c, A):
    return _sincos(_sqm(A, "sinm"), "sinm")[0]


def _f_cosm(c, A):
    return _sincos(_sqm(A, "cosm"), "cosm")[1]


def _f_tanm(c, A):
    M = _sqm(A, "tanm")
    S, C = _sincos(M, "tanm")
    s = _svals(C)
    if s[-1] <= 16 * M.shape[0] * _EPS * max(float(s[0]), float(_svals(S)[0])):
        _bad("tanm", "cos(A) ist (fast) singulär, der Tangens existiert hier nicht")
    return np.linalg.solve(C, S)


def _f_sinhm(c, A):
    return _sinhcosh(_sqm(A, "sinhm"), "sinhm")[0]


def _f_coshm(c, A):
    return _sinhcosh(_sqm(A, "coshm"), "coshm")[1]


def _f_polyvalm(c, p, A):
    co = _vector(p, "polyvalm")
    M = _sqm(A, "polyvalm")
    dtype = complex if np.iscomplexobj(co) or np.iscomplexobj(M) else float
    I = np.eye(M.shape[0], dtype=dtype)
    X = co[0] * I
    for a in co[1:]:
        X = X @ M + a * I
    return X


# ----------------------------------------------------------------------------- verallgemeinerte Inverse
def _drazin_exact(F):
    n = len(F)
    Bs, Cs = [], []
    cur = F
    while True:
        R, piv = _gauss(cur)
        r = len(piv)
        if r == 0:
            return [[Fraction(0)] * n for _ in range(n)], len(Bs)
        B = [[row[j] for j in piv] for row in cur]
        C = [list(row) for row in R[:r]]
        Bs.append(B)
        Cs.append(C)
        nxt = _fmul(C, B)
        if _frank(nxt) == r:
            core = nxt
            break
        cur = nxt
    k = len(Bs)
    inv = _finv(core)
    W = inv
    for _ in range(k):
        W = _fmul(W, inv)
    for B in reversed(Bs):
        W = _fmul(B, W)
    for C in reversed(Cs):
        W = _fmul(W, C)
    return W, k


def _drazin_num(M):
    n = M.shape[0]
    Bs, Cs = [], []
    cur = M
    floor = 16 * n * _EPS * float(_svals(M)[0])                 # Rauschen der Zwischenprodukte ist kein Rang
    while True:
        U, s, Vh = np.linalg.svd(cur, full_matrices=False)
        keep = s > max(_svd_tol(cur, s), floor)
        r = int(np.sum(keep))
        if r == 0:
            return np.zeros((n, n), dtype=M.dtype), len(Bs)
        B = U[:, keep] * s[keep]
        C = Vh[keep]
        Bs.append(B)
        Cs.append(C)
        nxt = C @ B
        sn = _svals(nxt)
        if int(np.sum(sn > max(_svd_tol(nxt, sn), floor))) == r:
            core = nxt
            break
        cur = nxt
    inv = np.linalg.inv(core)
    W = np.linalg.matrix_power(inv, len(Bs) + 1)
    for B in reversed(Bs):
        W = B @ W
    for C in reversed(Cs):
        W = W @ C
    return W, len(Bs)


def _drazin(M):
    F = _exact(M) if M.shape[0] <= 24 else None
    if F is not None:
        W, _k = _drazin_exact(F)
        return _farr(W)
    return _drazin_num(M)[0]


def _group(M, who):
    if _index_of(M) > 1:
        _bad(who, "der Index ist grösser als 1, die Gruppeninverse existiert nicht")
    return _drazin(M)


def _f_drazin(c, A):
    return _drazin(_sqm(A, "drazin"))


def _f_group_inverse(c, A):
    return _group(_sqm(A, "group_inverse"), "group_inverse")


def _f_leftinv(c, A):
    M = _mat(A, "leftinv")
    if _rank(M) < M.shape[1]:
        _bad("leftinv", "eine Linksinverse braucht vollen Spaltenrang")
    return _pinv(M)


def _f_rightinv(c, A):
    M = _mat(A, "rightinv")
    if _rank(M) < M.shape[0]:
        _bad("rightinv", "eine Rechtsinverse braucht vollen Zeilenrang")
    return _pinv(M)


def _rhs(A, b, who):
    v = _numeric(b, who)
    if v.ndim == 0:
        v = v.reshape(1)
    if v.ndim > 2 or v.shape[0] != A.shape[0]:
        _bad(who, "die rechte Seite passt nicht zur Matrix")
    return v


def _f_lstsq(c, A, b):
    M = _mat(A, "lstsq")
    return _pinv(M) @ _rhs(M, b, "lstsq")


def _f_minnorm(c, A, b):
    M = _mat(A, "minnorm")
    v = _rhs(M, b, "minnorm")
    x = _pinv(M) @ v
    res = float(np.linalg.norm(M @ x - v))
    if res > 1e-9 * max(float(np.linalg.norm(M)) * float(np.linalg.norm(x)) + float(np.linalg.norm(v)), 1e-300):
        _bad("minnorm", "das System ist nicht lösbar; die Lösung im Sinn kleinster Quadrate gibt lstsq")
    return x


# ----------------------------------------------------------------------------- Matrixgleichungen
def _sylvester(A, B, C, who):
    """A·X + X·B = C (Bartels–Stewart über die komplexe Schur-Form)."""
    R, U = _schur_c(A, who)
    S, V = _schur_c(B, who)
    F = U.conj().T @ C.astype(complex) @ V
    m, n = C.shape
    ra, sb = np.diag(R), np.diag(S)
    sep = float(np.min(np.abs(ra[:, None] + sb[None, :])))
    scale = max(float(np.linalg.norm(A)), float(np.linalg.norm(B)), 1e-300)
    if sep <= 10 * max(m, n) * _EPS * scale:
        _bad(who, "die Gleichung ist nicht eindeutig lösbar (λ(A) + λ(B) = 0 für ein Eigenwertpaar)")
    Y = np.zeros((m, n), dtype=complex)
    I = np.eye(m)
    for k in range(n):
        rhs = F[:, k] - Y[:, :k] @ S[:k, k]
        Y[:, k] = np.linalg.solve(R + S[k, k] * I, rhs)
    return U @ Y @ V.conj().T


def _f_sylvester(c, A, B, C):
    X, Y, Z = _sqm(A, "sylvester"), _sqm(B, "sylvester"), _mat(C, "sylvester")
    if Z.shape != (X.shape[0], Y.shape[0]):
        _bad("sylvester", "C muss so viele Zeilen wie A und so viele Spalten wie B haben")
    real = not (np.iscomplexobj(X) or np.iscomplexobj(Y) or np.iscomplexobj(Z))
    return _realify(_sylvester(X, Y, Z, "sylvester"), real)


def _f_lyapunov(c, A, Q):
    """A·X + X·Aᴴ = Q."""
    X, Z = _sqm(A, "lyapunov"), _sqm(Q, "lyapunov")
    _same(X, Z, "lyapunov")
    real = not (np.iscomplexobj(X) or np.iscomplexobj(Z))
    R = _sylvester(X, X.conj().T, Z, "lyapunov")
    if _is_hermitian(Z):
        R = (R + R.conj().T) / 2
    return _realify(R, real)


def _stein(A, Q, who):
    """A·X·Aᴴ − X + Q = 0 über die komplexe Schur-Form."""
    T, U = _schur_c(A, who)
    n = T.shape[0]
    C = U.conj().T @ Q.astype(complex) @ U
    d = np.diag(T)
    gap = float(np.min(np.abs(1 - d[:, None] * np.conj(d[None, :]))))
    if gap <= 10 * n * _EPS * max(1.0, float(np.max(np.abs(d))) ** 2):
        _bad(who, "die Gleichung ist nicht eindeutig lösbar (λᵢ·conj(λⱼ) = 1 für ein Eigenwertpaar)")
    Y = np.zeros((n, n), dtype=complex)
    I = np.eye(n)
    for j in range(n - 1, -1, -1):
        rhs = C[:, j] + T @ (Y[:, j + 1:] @ np.conj(T[j, j + 1:]))
        Y[:, j] = np.linalg.solve(I - np.conj(T[j, j]) * T, rhs)
    return U @ Y @ U.conj().T


def _f_dlyapunov(c, A, Q):
    X, Z = _sqm(A, "dlyapunov"), _sqm(Q, "dlyapunov")
    _same(X, Z, "dlyapunov")
    real = not (np.iscomplexobj(X) or np.iscomplexobj(Z))
    R = _stein(X, Z, "dlyapunov")
    if _is_hermitian(Z):
        R = (R + R.conj().T) / 2
    return _realify(R, real)


def _riccati_args(A, B, Q, R, who):
    a, b, q, r = _sqm(A, who), _mat(B, who), _sqm(Q, who), _sqm(R, who)
    n = a.shape[0]
    if b.shape[0] != n or q.shape[0] != n or r.shape[0] != b.shape[1]:
        _bad(who, "die Grössen von A, B, Q, R passen nicht zusammen")
    _hermitian(q, who)
    _hermitian(r, who)
    if _rank(r) < r.shape[0]:
        _bad(who, "R ist singulär")
    real = not any(np.iscomplexobj(x) for x in (a, b, q, r))
    return a, b, (q + q.conj().T) / 2, (r + r.conj().T) / 2, real


def _deflating(M, L, keep, n, who, what):
    S, T, _Q, Z = _qz(M, L, who)
    k = _qz_order(S, T, _Q, Z, keep)
    if k != n:
        _bad(who, f"keine stabilisierende Lösung: {k} statt {n} {what}")
    U1, U2 = Z[:n, :n], Z[n:, :n]
    if np.linalg.cond(U1) > 1 / (100 * _EPS):
        _bad(who, "keine stabilisierende Lösung (der Unterraum ist kein Graph)")
    return np.linalg.solve(U1.conj().T, U2.conj().T).conj().T


def _f_care(c, A, B, Q, R):
    """Aᴴ·X + X·A − X·B·R⁻¹·Bᴴ·X + Q = 0, stabilisierende Lösung."""
    who = "care"
    a, b, q, r, real = _riccati_args(A, B, Q, R, who)
    n = a.shape[0]
    G = b @ np.linalg.solve(r, b.conj().T)
    H = np.block([[a, -G], [-q, -a.conj().T]])
    w = np.linalg.eigvals(H)
    if np.min(np.abs(w.real)) <= 1e3 * _EPS * max(float(np.linalg.norm(H)), 1e-300):
        _bad(who, "die Hamilton-Matrix hat Eigenwerte auf der imaginären Achse, es gibt keine stabilisierende Lösung")
    X = _deflating(H, np.eye(2 * n), lambda s, t: (s * np.conj(t)).real < 0, n, who, "stabile Eigenwerte")
    X = (X + X.conj().T) / 2

    def resid(Y):
        return a.conj().T @ Y + Y @ a - Y @ G @ Y + q

    for _ in range(3):                                          # Newton-Schritte (Kleinman) zur Nachkorrektur
        r0 = resid(X)
        Ac = a - G @ X
        try:
            D = _sylvester(Ac.conj().T, Ac, -r0, who)
        except E.CalcError:
            break
        Xn = X + (D + D.conj().T) / 2
        if np.linalg.norm(resid(Xn)) >= np.linalg.norm(r0):
            break
        X = Xn
    return _realify(X, real)


def _f_dare(c, A, B, Q, R):
    """Aᴴ·X·A − X − Aᴴ·X·B·(R + Bᴴ·X·B)⁻¹·Bᴴ·X·A + Q = 0, stabilisierende Lösung."""
    who = "dare"
    a, b, q, r, real = _riccati_args(A, B, Q, R, who)
    n = a.shape[0]
    G = b @ np.linalg.solve(r, b.conj().T)
    I = np.eye(n)
    M = np.block([[a, np.zeros((n, n))], [-q, I]])
    L = np.block([[I, G], [np.zeros((n, n)), a.conj().T]])
    S, T, _Q, _Z = _qz(M, L, who)
    if np.any(np.abs(np.abs(np.diag(S)) - np.abs(np.diag(T))) <= 1e3 * _EPS * (np.abs(np.diag(S)) + np.abs(np.diag(T)))):
        _bad(who, "das Büschel hat Eigenwerte auf dem Einheitskreis, es gibt keine stabilisierende Lösung")
    k = _qz_order(S, T, _Q, _Z, lambda s, t: abs(s) < abs(t))
    if k != n:
        _bad(who, f"keine stabilisierende Lösung: {k} statt {n} Eigenwerte im Einheitskreis")
    U1, U2 = _Z[:n, :n], _Z[n:, :n]
    if np.linalg.cond(U1) > 1 / (100 * _EPS):
        _bad(who, "keine stabilisierende Lösung (der Unterraum ist kein Graph)")
    X = np.linalg.solve(U1.conj().T, U2.conj().T).conj().T
    X = (X + X.conj().T) / 2

    def resid(Y):
        K = np.linalg.solve(r + b.conj().T @ Y @ b, b.conj().T @ Y @ a)
        return a.conj().T @ Y @ a - Y - a.conj().T @ Y @ b @ K + q, a - b @ K

    for _ in range(3):                                          # Newton-Schritte (Hewer) zur Nachkorrektur
        r0, Ac = resid(X)
        try:
            D = _stein(Ac.conj().T, r0, who)
        except E.CalcError:
            break
        Xn = X + (D + D.conj().T) / 2
        if np.linalg.norm(resid(Xn)[0]) >= np.linalg.norm(r0):
            break
        X = Xn
    return _realify(X, real)


# ----------------------------------------------------------------------------- spezielle Matrizen
def _size(n, who, lo=1, hi=BUILD_MAX):
    return _int(n, who, "Grösse", lo, hi)


def _f_hilbert(c, n):
    k = _size(n, "hilbert")
    i = np.arange(k)
    return 1.0 / (i[:, None] + i[None, :] + 1)


def _f_invhilbert(c, n):
    k = _size(n, "invhilbert", hi=200)
    out = [[(-1) ** (i + j) * (i + j + 1) * math.comb(k + i, k - j - 1) * math.comb(k + j, k - i - 1)
            * math.comb(i + j, i) ** 2 for j in range(k)] for i in range(k)]
    if k > 12 and hasattr(c, "note"):
        c.note("invhilbert: die exakten ganzen Zahlen sind auf Gleitkommagenauigkeit gerundet")
    return _iarr(out, k, k)


def _f_vandermonde(c, x, n=None):
    """V[i, j] = x_i^(j−1): Potenzen aufsteigend."""
    v = _vector(x, "vandermonde")
    k = v.size if n is None else _size(n, "vandermonde")
    if v.size > BUILD_MAX or k > BUILD_MAX:
        _bad("vandermonde", f"höchstens {BUILD_MAX} Zeilen und Spalten")
    return np.vander(v, k, increasing=True).astype(complex if np.iscomplexobj(v) else float)


def _f_toeplitz(c, a, b=None):
    """toeplitz(erste Spalte, erste Zeile); ohne Zeile symmetrisch bzw. hermitesch."""
    col = _vector(a, "toeplitz")
    row = np.conj(col) if b is None else _vector(b, "toeplitz")
    if b is None:
        row = row.copy()
        row[0] = col[0]
    elif col[0] != row[0]:
        _bad("toeplitz", "erste Spalte und erste Zeile müssen im ersten Eintrag übereinstimmen")
    m, n = col.size, row.size
    out = np.zeros((m, n), dtype=complex if np.iscomplexobj(col) or np.iscomplexobj(row) else float)
    for i in range(m):
        for j in range(n):
            out[i, j] = col[i - j] if i >= j else row[j - i]
    return out


def _f_hankel(c, a, b=None):
    """hankel(erste Spalte, letzte Zeile); ohne Zeile mit Nullen unter der Gegendiagonale."""
    col = _vector(a, "hankel")
    row = np.zeros(col.size, dtype=col.dtype) if b is None else _vector(b, "hankel")
    if b is not None and col[-1] != row[0]:
        _bad("hankel", "letzter Eintrag der Spalte und erster der Zeile müssen übereinstimmen")
    m, n = col.size, row.size
    out = np.zeros((m, n), dtype=complex if np.iscomplexobj(col) or np.iscomplexobj(row) else float)
    for i in range(m):
        for j in range(n):
            s = i + j
            out[i, j] = col[s] if s < m else row[s - m + 1]
    return out


def _f_circulant(c, a):
    v = _vector(a, "circulant")
    n = v.size
    return np.array([[v[(i - j) % n] for j in range(n)] for i in range(n)], dtype=v.dtype)


def _f_companion(c, p):
    """Begleitmatrix des Polynoms p (höchste Potenz zuerst): erste Zeile −p[2:]/p[1], Einsen unter der Diagonale."""
    v = _vector(p, "companion")
    if v.size < 2:
        _bad("companion", "das Polynom braucht mindestens Grad 1")
    if v[0] == 0:
        _bad("companion", "der führende Koeffizient darf nicht 0 sein")
    n = v.size - 1
    out = np.zeros((n, n), dtype=v.dtype)
    out[0] = -v[1:] / v[0]
    out[np.arange(1, n), np.arange(n - 1)] = 1
    return out


def _f_cauchy(c, x, y):
    """C[i, j] = 1/(x_i − y_j)."""
    a, b = _vector(x, "cauchy"), _vector(y, "cauchy")
    d = a[:, None] - b[None, :]
    if np.any(d == 0):
        _bad("cauchy", "x_i und y_j müssen paarweise verschieden sein")
    return 1 / d


def _f_pascal(c, n, kind="sym"):
    k = _size(n, "pascal", hi=500)
    s = kind.strip().lower() if isinstance(kind, str) else ""
    if s not in ("sym", "lower", "upper"):
        _bad("pascal", 'Art "sym", "lower" oder "upper" erwartet')
    if s == "sym":
        out = [[math.comb(i + j, i) for j in range(k)] for i in range(k)]
    else:
        out = [[math.comb(i, j) for j in range(k)] for i in range(k)]
    X = _iarr(out, k, k)
    if s == "upper":
        X = X.T
    if np.max(X) > 2 ** 53 and hasattr(c, "note"):
        c.note("pascal: grosse Einträge sind auf Gleitkommagenauigkeit gerundet")
    return X


def _f_rosser(c):
    return np.array([[611, 196, -192, 407, -8, -52, -49, 29], [196, 899, 113, -192, -71, -43, -8, -44],
                     [-192, 113, 899, 196, 61, 49, 8, 52], [407, -192, 196, 611, 8, 44, 59, -23],
                     [-8, -71, 61, 8, 411, -599, 208, 208], [-52, -43, 49, 44, -599, 411, 208, 208],
                     [-49, -8, 8, 59, 208, 208, 99, -911], [29, -44, 52, -23, 208, 208, -911, 99]], dtype=float)


def _magic(n):
    if n % 2:
        i, j = np.meshgrid(np.arange(1, n + 1), np.arange(1, n + 1), indexing="ij")
        A = np.mod(i + j - (n + 3) // 2, n)
        B = np.mod(i + 2 * j - 2, n)
        return n * A + B + 1
    if n % 4 == 0:
        i, j = np.meshgrid(np.arange(1, n + 1), np.arange(1, n + 1), indexing="ij")
        K = np.mod(i, 4) // 2 == np.mod(j, 4) // 2
        M = np.arange(1, n * n + 1).reshape(n, n)
        M[K] = n * n + 1 - M[K]
        return M
    p = n // 2
    M = _magic(p)
    M = np.block([[M, M + 2 * p * p], [M + 3 * p * p, M + p * p]])
    k = (n - 2) // 4
    cols = list(range(k)) + list(range(n - k + 1, n))
    top = np.arange(p)
    for col in cols:
        M[np.r_[top, top + p], col] = M[np.r_[top + p, top], col]
    for col in (0, k):
        M[[k, k + p], col] = M[[k + p, k], col]
    return M


def _f_magic(c, n):
    k = _size(n, "magic", hi=1000)
    if k == 2:
        _bad("magic", "ein magisches Quadrat der Grösse 2 gibt es nicht")
    return _magic(k).astype(float)


def _is_prime(n):
    if n < 2:
        return False
    for p in range(2, int(math.isqrt(n)) + 1):
        if n % p == 0:
            return False
    return True


def _paley_q(q):
    chi = [0] * q
    for x in range(1, q):
        chi[x * x % q] = 1
    return np.array([[0 if i == j else (1 if chi[(i - j) % q] else -1) for j in range(q)] for i in range(q)], dtype=int)


def _hadamard_build(n, memo):
    if n in memo:
        return memo[n]
    H = None
    if n == 1:
        H = np.array([[1]])
    elif n == 2:
        H = np.array([[1, 1], [1, -1]])
    elif n % 4 == 0:
        q = n - 1
        if _is_prime(q) and q % 4 == 3:                         # Paley I
            Q = _paley_q(q)
            S = np.zeros((n, n), dtype=int)
            S[0, 1:] = 1
            S[1:, 0] = -1
            S[1:, 1:] = Q
            H = np.eye(n, dtype=int) + S
        if H is None and n % 2 == 0:
            q = n // 2 - 1
            if _is_prime(q) and q % 4 == 1:                     # Paley II
                Q = _paley_q(q)
                C = np.zeros((q + 1, q + 1), dtype=int)
                C[0, 1:] = 1
                C[1:, 0] = 1
                C[1:, 1:] = Q
                H = np.kron(C, np.array([[1, 1], [1, -1]])) + np.kron(np.eye(q + 1, dtype=int), np.array([[1, -1], [-1, -1]]))
        if H is None:
            for a in range(2, int(math.isqrt(n)) + 1):          # Kronecker-Produkt (Sylvester)
                if n % a == 0 and (a <= 2 or a % 4 == 0) and ((n // a) <= 2 or (n // a) % 4 == 0):
                    A, B = _hadamard_build(a, memo), _hadamard_build(n // a, memo)
                    if A is not None and B is not None:
                        H = np.kron(A, B)
                        break
    if H is not None and not np.array_equal(H @ H.T, n * np.eye(n, dtype=int)):
        H = None
    memo[n] = H
    return H


def _f_hadamard_matrix(c, n):
    k = _size(n, "hadamard_matrix", hi=1024)
    if k not in (1, 2) and k % 4:
        _bad("hadamard_matrix", "eine Hadamard-Matrix gibt es nur für n = 1, 2 oder Vielfache von 4")
    H = _hadamard_build(k, {})
    if H is None:
        _bad("hadamard_matrix", f"für n = {k} ist keine Konstruktion eingebaut (Sylvester, Paley I/II und Produkte)")
    return H.astype(float)


def _f_rotation2(c, angle):
    t = _real(angle, "rotation2", "Winkel") * c.aconv
    return np.array([[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]])


def _f_rotation3(c, axis, angle):
    """Drehung um eine Achse (Vektor oder "x", "y", "z") nach Rodrigues."""
    if isinstance(axis, str):
        names = {"x": [1.0, 0, 0], "y": [0, 1.0, 0], "z": [0, 0, 1.0]}
        key = axis.strip().lower()
        if key not in names:
            _bad("rotation3", 'Achse "x", "y", "z" oder ein Vektor')
        k = np.array(names[key])
    else:
        k = _vector(axis, "rotation3")
        if np.iscomplexobj(k) or k.size != 3:
            _bad("rotation3", "die Achse muss ein reeller Vektor mit 3 Einträgen sein")
    nk = float(np.linalg.norm(k))
    if nk == 0:
        _bad("rotation3", "die Achse darf nicht der Nullvektor sein")
    k = k / nk
    t = _real(angle, "rotation3", "Winkel") * c.aconv
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return math.cos(t) * np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * np.outer(k, k)


def _f_householder(c, v):
    x = _vector(v, "householder")
    d = float(np.real(np.vdot(x, x)))
    if d == 0:
        _bad("householder", "der Nullvektor definiert keine Spiegelung")
    return np.eye(x.size) - 2 * np.outer(x, x.conj()) / d


def _f_givens(c, a, b, i=None, angle=None):
    """givens(a, b): 2×2 mit G·[a, b]ᵀ = [r, 0]ᵀ; givens(n, i, j, Winkel): Drehung in der Ebene (i, j)."""
    if i is None and angle is None:
        x, y = _scalar(a, "givens"), _scalar(b, "givens")
        G = _rot(x, y)
        return G.real if not (isinstance(x, complex) or isinstance(y, complex)) else G
    if i is None or angle is None:
        _bad("givens", "braucht (a, b) oder (n, i, j, Winkel)")
    n = _size(a, "givens", 2)
    p, q = _index(b, n, "givens", "i"), _index(i, n, "givens", "j")
    if p == q:
        _bad("givens", "i und j müssen verschieden sein")
    t = _real(angle, "givens", "Winkel") * c.aconv
    G = np.eye(n)
    G[p, p] = G[q, q] = math.cos(t)
    G[p, q] = math.sin(t)
    G[q, p] = -math.sin(t)
    return G


def _f_permmatrix(c, p):
    """P mit P·A = A[p, :] für eine Permutation p (ab 1)."""
    v = _vector(p, "permmatrix")
    n = v.size
    if n > BUILD_MAX:
        _bad("permmatrix", f"höchstens {BUILD_MAX} Einträge")
    idx = [_index(k, n, "permmatrix", "Eintrag") for k in v]
    if len(set(idx)) != n:
        _bad("permmatrix", "das ist keine Permutation (ein Wert kommt doppelt vor)")
    P = np.zeros((n, n))
    P[np.arange(n), idx] = 1
    return P


def _f_commutation(c, m, n=None):
    """K mit K·vec(A) = vec(Aᵀ) für m×n-Matrizen A."""
    p = _size(m, "commutation", hi=64)
    q = p if n is None else _size(n, "commutation", hi=64)
    K = np.zeros((p * q, p * q))
    for i in range(p):
        for j in range(q):
            K[j + i * q, i + j * p] = 1
    return K


def _vech_pos(n, i, j):
    """Position von (i, j), i ≥ j, in vech (ab 0)."""
    return j * n - j * (j - 1) // 2 + i - j


def _f_duplication(c, n):
    k = _size(n, "duplication", hi=64)
    D = np.zeros((k * k, k * (k + 1) // 2))
    for i in range(k):
        for j in range(k):
            D[i + j * k, _vech_pos(k, max(i, j), min(i, j))] = 1
    return D


def _f_elimination(c, n):
    k = _size(n, "elimination", hi=64)
    L = np.zeros((k * (k + 1) // 2, k * k))
    for j in range(k):
        for i in range(j, k):
            L[_vech_pos(k, i, j), i + j * k] = 1
    return L


def _f_jordan_block(c, lam, k):
    z = _scalar(lam, "jordan_block", "Eigenwert")
    n = _size(k, "jordan_block")
    J = np.zeros((n, n), dtype=complex if isinstance(z, complex) else float)
    J[np.arange(n), np.arange(n)] = z
    J[np.arange(n - 1), np.arange(1, n)] = 1
    return J


def _f_symplectic_J(c, n):
    k = _size(n, "symplectic_J", hi=BUILD_MAX // 2)
    I = np.eye(k)
    Z = np.zeros((k, k))
    return np.block([[Z, I], [-I, Z]])


# ----------------------------------------------------------------------------- Zerlegungen: alle Faktoren
DECOMPOSITIONS = {
    "lu": _d_lu, "chol": _d_chol, "ldl": _d_ldl, "qr": _d_qr, "svd": _d_svd, "schur": _d_schur, "rschur": _d_rschur,
    "hess": _d_hess, "polar": _d_polar, "eig": _d_eig, "jordan": _d_jordan, "smith": _d_smith, "hermite": _d_hermite,
    "frobenius": _d_frobenius, "rankfact": _d_rankfact,
}


def _part(dec, key):
    if dec == "smith":                                          # nur der gefragte Faktor muss exakt darstellbar sein
        return lambda c, A: _d_smith(A, (key,))[key]
    if dec == "hermite":
        return lambda c, A: _d_hermite(A, (key,))[key]
    return lambda c, A: DECOMPOSITIONS[dec](A)[key]


def _qz_part(key):
    return lambda c, A, B: _qz_parts(A, B)[key]


# ----------------------------------------------------------------------------- Quellen
_UNCHECKED = "Angaben nicht am Original geprüft"

MATRIX_REFS = {
    "horn2013": {"type": "book", "authors": "Horn, R. A.; Johnson, C. R.", "title": "Matrix Analysis",
                 "container": "Cambridge University Press", "year": "2013", "edition": "2. Auflage", "note": _UNCHECKED},
    "golub2013": {"type": "book", "authors": "Golub, G. H.; Van Loan, C. F.", "title": "Matrix Computations",
                  "container": "Johns Hopkins University Press", "year": "2013", "edition": "4. Auflage", "note": _UNCHECKED},
    "higham2008": {"type": "book", "authors": "Higham, N. J.", "title": "Functions of Matrices: Theory and Computation",
                   "container": "SIAM", "year": "2008", "note": _UNCHECKED},
    "bengreville2003": {"type": "book", "authors": "Ben-Israel, A.; Greville, T. N. E.",
                        "title": "Generalized Inverses: Theory and Applications", "container": "Springer", "year": "2003",
                        "edition": "2. Auflage", "note": _UNCHECKED},
    "magnus2019": {"type": "book", "authors": "Magnus, J. R.; Neudecker, H.",
                   "title": "Matrix Differential Calculus with Applications in Statistics and Econometrics",
                   "container": "Wiley", "year": "2019", "edition": "3. Auflage", "note": _UNCHECKED},
    "newman1972": {"type": "book", "authors": "Newman, M.", "title": "Integral Matrices", "container": "Academic Press",
                   "year": "1972", "note": _UNCHECKED},
    "dummit2004": {"type": "book", "authors": "Dummit, D. S.; Foote, R. M.", "title": "Abstract Algebra",
                   "container": "Wiley", "year": "2004", "edition": "3. Auflage", "note": _UNCHECKED},
    "ryser1963": {"type": "book", "authors": "Ryser, H. J.", "title": "Combinatorial Mathematics",
                  "container": "Mathematical Association of America", "year": "1963", "note": _UNCHECKED},
    "bjorck1983": {"type": "article", "authors": "Björck, Å.; Hammarling, S.",
                   "title": "A Schur method for the square root of a matrix", "container": "Linear Algebra and its Applications",
                   "year": "1983", "volume": "52/53", "note": _UNCHECKED},
    "almohy2009": {"type": "article", "authors": "Al-Mohy, A. H.; Higham, N. J.",
                   "title": "A new scaling and squaring algorithm for the matrix exponential",
                   "container": "SIAM Journal on Matrix Analysis and Applications", "year": "2009", "volume": "31",
                   "note": _UNCHECKED},
    "almohy2012": {"type": "article", "authors": "Al-Mohy, A. H.; Higham, N. J.",
                   "title": "Improved inverse scaling and squaring algorithms for the matrix logarithm",
                   "container": "SIAM Journal on Scientific Computing", "year": "2012", "volume": "34", "note": _UNCHECKED},
    "bartels1972": {"type": "article", "authors": "Bartels, R. H.; Stewart, G. W.",
                    "title": "Algorithm 432: Solution of the matrix equation AX + XB = C",
                    "container": "Communications of the ACM", "year": "1972", "volume": "15", "note": _UNCHECKED},
    "laub1979": {"type": "article", "authors": "Laub, A. J.", "title": "A Schur method for solving algebraic Riccati equations",
                 "container": "IEEE Transactions on Automatic Control", "year": "1979", "volume": "24", "note": _UNCHECKED},
    "moler1973": {"type": "article", "authors": "Moler, C. B.; Stewart, G. W.",
                  "title": "An algorithm for generalized matrix eigenvalue problems",
                  "container": "SIAM Journal on Numerical Analysis", "year": "1973", "volume": "10", "note": _UNCHECKED},
    "bunch1971": {"type": "article", "authors": "Bunch, J. R.; Parlett, B. N.",
                  "title": "Direct methods for solving symmetric indefinite systems of linear equations",
                  "container": "SIAM Journal on Numerical Analysis", "year": "1971", "volume": "8", "note": _UNCHECKED},
    "paley1933": {"type": "article", "authors": "Paley, R. E. A. C.", "title": "On orthogonal matrices",
                  "container": "Journal of Mathematics and Physics", "year": "1933", "volume": "12", "note": _UNCHECKED},
    "mengi2005": {"type": "article", "authors": "Mengi, E.; Overton, M. L.",
                  "title": "Algorithms for the computation of the pseudospectral radius and the numerical radius of a matrix",
                  "container": "IMA Journal of Numerical Analysis", "year": "2005", "volume": "25", "note": _UNCHECKED},
    "johnson1978": {"type": "article", "authors": "Johnson, C. R.",
                    "title": "Numerical determination of the field of values of a general complex matrix",
                    "container": "SIAM Journal on Numerical Analysis", "year": "1978", "volume": "15", "note": _UNCHECKED},
}

H, G, HI, BG = "horn2013", "golub2013", "higham2008", "bengreville2003"

# Gruppe: (id, de, en, Zeilen); Zeile: (Name, Funktion, nmin, nmax, Signatur, de, en, Quellen)
_TABLE = [
    ("basic", "Grundoperationen", "Basic operations", [
        ("ctranspose", _f_ctranspose, 1, 1, "ctranspose(A)", "konjugiert Transponierte Aᴴ", "conjugate transpose Aᴴ", H),
        ("herm", _f_ctranspose, 1, 1, "herm(A)", "konjugiert Transponierte Aᴴ", "conjugate transpose Aᴴ", H),
        ("minor", _f_minor, 3, 3, "minor(A, i, j)", "Minor: Determinante ohne Zeile i und Spalte j", "minor: determinant without row i and column j", H),
        ("cofactor", _f_cofactor, 3, 3, "cofactor(A, i, j)", "Kofaktor (−1)^(i+j)·Minor", "cofactor (−1)^(i+j)·minor", H),
        ("submatrix", _f_submatrix, 2, 3, "submatrix(A, Zeilen, Spalten)", "Untermatrix aus gewählten Zeilen und Spalten (ab 1)", "submatrix of chosen rows and columns (1-based)", H),
        ("perm", _f_perm, 1, 1, "perm(A)", f"Permanente (Ryser, exakt, bis {PERM_MAX}×{PERM_MAX})", f"permanent (Ryser, exact, up to {PERM_MAX}×{PERM_MAX})", "ryser1963 " + H),
        ("nullity", _f_nullity, 1, 1, "nullity(A)", "Defekt: Dimension des Kerns", "nullity: dimension of the null space", H),
        ("mpow", _f_mpow, 2, 2, "mpow(A, k)", "ganzzahlige Matrixpotenz, auch negativ", "integer matrix power, also negative", H),
        ("commutator", _f_commutator, 2, 2, "commutator(A, B)", "Kommutator AB − BA", "commutator AB − BA", H),
        ("anticommutator", _f_anticommutator, 2, 2, "anticommutator(A, B)", "Antikommutator AB + BA", "anticommutator AB + BA", H),
        ("hadamard", _f_hadamard, 2, 2, "hadamard(A, B)", "Hadamard-Produkt (eintragsweise)", "Hadamard (entrywise) product", H),
        ("hadamard_pow", _f_hadamard_pow, 2, 2, "hadamard_pow(A, p)", "eintragsweise Potenz", "entrywise power", H),
        ("hadamard_inv", _f_hadamard_inv, 1, 1, "hadamard_inv(A)", "eintragsweise Inverse", "entrywise inverse", H),
        ("kronsum", _f_kronsum, 2, 2, "kronsum(A, B)", "Kronecker-Summe A⊗I + I⊗B", "Kronecker sum A⊗I + I⊗B", H),
        ("dsum", _f_dsum, 1, 99, "dsum(A, B, …)", "direkte Summe (Blockdiagonale)", "direct sum (block diagonal)", H),
        ("frobenius_inner", _f_frobenius_inner, 2, 2, "frobenius_inner(A, B)", "Frobenius-Skalarprodukt tr(AᴴB)", "Frobenius inner product tr(AᴴB)", H),
        ("vec", _f_vec, 1, 1, "vec(A)", "Spalten untereinander als Vektor", "stack columns into a vector", "magnus2019"),
        ("unvec", _f_unvec, 1, 3, "unvec(v, m, n)", "Vektor spaltenweise zur Matrix", "vector to matrix, column by column", "magnus2019"),
        ("vech", _f_vech, 1, 1, "vech(A)", "unteres Dreieck spaltenweise als Vektor", "lower triangle by columns as a vector", "magnus2019"),
        ("reshape", _f_reshape, 3, 3, "reshape(A, m, n)", "Grösse ändern (spaltenweise)", "reshape (column-major)", G),
        ("hstack", _f_hstack, 1, 99, "hstack(A, B, …)", "nebeneinander anfügen", "stack horizontally", G),
        ("vstack", _f_vstack, 1, 99, "vstack(A, B, …)", "untereinander anfügen", "stack vertically", G),
        ("tril", _f_tril, 1, 2, "tril(A, k)", "unteres Dreieck ab Diagonale k", "lower triangle from diagonal k", G),
        ("triu", _f_triu, 1, 2, "triu(A, k)", "oberes Dreieck ab Diagonale k", "upper triangle from diagonal k", G),
        ("diagpart", _f_diagpart, 1, 2, "diagpart(A, k)", "Diagonale k als Vektor", "diagonal k as a vector", G),
        ("flipud", _f_flipud, 1, 1, "flipud(A)", "Zeilen umkehren", "flip rows", G),
        ("fliplr", _f_fliplr, 1, 1, "fliplr(A)", "Spalten umkehren", "flip columns", G),
        ("rot90", _f_rot90, 1, 2, "rot90(A, k)", "um k·90° gegen den Uhrzeigersinn drehen", "rotate k·90° counterclockwise", G),
        ("schur_complement", _f_schur_complement, 2, 4, "schur_complement(M, k)", "Schur-Komplement des führenden k×k-Blocks, oder (A, B, C, D): D − CA⁻¹B", "Schur complement of the leading k×k block, or (A, B, C, D): D − CA⁻¹B", H),
        ("compound", _f_compound, 2, 2, "compound(A, k)", "k-te Compound-Matrix (alle k×k-Minoren)", "k-th compound matrix (all k×k minors)", H),
    ]),
    ("elementary", "Elementare Umformungen", "Elementary operations", [
        ("rowswap", _f_rowswap, 3, 3, "rowswap(A, i, j)", "Zeilen i und j tauschen", "swap rows i and j", G),
        ("rowscale", _f_rowscale, 3, 3, "rowscale(A, i, s)", "Zeile i mit s ≠ 0 multiplizieren", "scale row i by s ≠ 0", G),
        ("rowadd", _f_rowadd, 4, 4, "rowadd(A, i, j, s)", "Zeile i + s·Zeile j", "row i + s·row j", G),
        ("colswap", _f_colswap, 3, 3, "colswap(A, i, j)", "Spalten i und j tauschen", "swap columns i and j", G),
        ("colscale", _f_colscale, 3, 3, "colscale(A, i, s)", "Spalte i mit s ≠ 0 multiplizieren", "scale column i by s ≠ 0", G),
        ("coladd", _f_coladd, 4, 4, "coladd(A, i, j, s)", "Spalte i + s·Spalte j", "column i + s·column j", G),
        ("ref", _f_ref, 1, 1, "ref(A)", "Zeilenstufenform", "row echelon form", G),
        ("pivots", _f_pivots, 1, 1, "pivots(A)", "Pivotspalten (ab 1)", "pivot columns (1-based)", G),
    ]),
    ("decompositions", "Zerlegungen", "Decompositions", [
        ("lu_P", _part("lu", "P"), 1, 1, "lu_P(A)", "LU: Permutation P in A = PLU", "LU: permutation P in A = PLU", G),
        ("lu_L", _part("lu", "L"), 1, 1, "lu_L(A)", "LU: untere Dreiecksmatrix L", "LU: lower triangular L", G),
        ("lu_U", _part("lu", "U"), 1, 1, "lu_U(A)", "LU: obere Dreiecksmatrix U", "LU: upper triangular U", G),
        ("chol", _part("chol", "L"), 1, 1, "chol(A)", "Cholesky: L in A = LLᴴ", "Cholesky: L in A = LLᴴ", G),
        ("chol_L", _part("chol", "L"), 1, 1, "chol_L(A)", "Cholesky: Faktor L", "Cholesky: factor L", G),
        ("chol_LH", _part("chol", "LH"), 1, 1, "chol_LH(A)", "Cholesky: Faktor Lᴴ", "Cholesky: factor Lᴴ", G),
        ("ldl_P", _part("ldl", "P"), 1, 1, "ldl_P(A)", "LDLᴴ: Permutation P in A = PLDLᴴPᵀ", "LDLᴴ: permutation P in A = PLDLᴴPᵀ", "bunch1971 " + G),
        ("ldl_L", _part("ldl", "L"), 1, 1, "ldl_L(A)", "LDLᴴ: untere Dreiecksmatrix L", "LDLᴴ: unit lower triangular L", "bunch1971 " + G),
        ("ldl_D", _part("ldl", "D"), 1, 1, "ldl_D(A)", "LDLᴴ: Blockdiagonale D (1×1, 2×2)", "LDLᴴ: block diagonal D (1×1, 2×2)", "bunch1971 " + G),
        ("qr_Q", _part("qr", "Q"), 1, 1, "qr_Q(A)", "QR: unitäres Q", "QR: unitary Q", G),
        ("qr_R", _part("qr", "R"), 1, 1, "qr_R(A)", "QR: oberes R (Diagonale ≥ 0)", "QR: upper R (diagonal ≥ 0)", G),
        ("svd_U", _part("svd", "U"), 1, 1, "svd_U(A)", "SVD: linke Singulärvektoren", "SVD: left singular vectors", G),
        ("svd_S", _part("svd", "S"), 1, 1, "svd_S(A)", "SVD: Σ (Grösse von A)", "SVD: Σ (size of A)", G),
        ("svd_V", _part("svd", "V"), 1, 1, "svd_V(A)", "SVD: rechte Singulärvektoren V in A = UΣVᴴ", "SVD: right singular vectors V in A = UΣVᴴ", G),
        ("schur_U", _part("schur", "U"), 1, 1, "schur_U(A)", "komplexe Schur-Form: unitäres U", "complex Schur form: unitary U", G),
        ("schur_T", _part("schur", "T"), 1, 1, "schur_T(A)", "komplexe Schur-Form: oberes T", "complex Schur form: upper T", G),
        ("rschur_Q", _part("rschur", "Q"), 1, 1, "rschur_Q(A)", "reelle Schur-Form: orthogonales Q", "real Schur form: orthogonal Q", G),
        ("rschur_T", _part("rschur", "T"), 1, 1, "rschur_T(A)", "reelle Schur-Form: quasi-oberes T", "real Schur form: quasi-upper T", G),
        ("hess_Q", _part("hess", "Q"), 1, 1, "hess_Q(A)", "Hessenberg: unitäres Q", "Hessenberg: unitary Q", G),
        ("hess_H", _part("hess", "H"), 1, 1, "hess_H(A)", "Hessenberg-Form H", "Hessenberg form H", G),
        ("polar_U", _part("polar", "U"), 1, 1, "polar_U(A)", "Polarzerlegung: U in A = UP = HU", "polar decomposition: U in A = UP = HU", HI),
        ("polar_P", _part("polar", "P"), 1, 1, "polar_P(A)", "Polarzerlegung: rechter Faktor P", "polar decomposition: right factor P", HI),
        ("polar_H", _part("polar", "H"), 1, 1, "polar_H(A)", "Polarzerlegung: linker Faktor H", "polar decomposition: left factor H", HI),
        ("eig_V", _part("eig", "V"), 1, 1, "eig_V(A)", "Eigenzerlegung: Eigenvektoren V", "eigendecomposition: eigenvectors V", H),
        ("eig_D", _part("eig", "D"), 1, 1, "eig_D(A)", "Eigenzerlegung: Diagonale D", "eigendecomposition: diagonal D", H),
        ("jordan_J", _part("jordan", "J"), 1, 1, "jordan_J(A)", f"Jordan-Form J (exakt, bis {EXACT_MAX}×{EXACT_MAX})", f"Jordan form J (exact, up to {EXACT_MAX}×{EXACT_MAX})", H),
        ("jordan_P", _part("jordan", "P"), 1, 1, "jordan_P(A)", "Jordan-Basis P in A = PJP⁻¹", "Jordan basis P in A = PJP⁻¹", H),
        ("smith_S", _part("smith", "S"), 1, 1, "smith_S(A)", "Smith-Normalform S = UAV (ganzzahlig)", "Smith normal form S = UAV (integer)", "newman1972"),
        ("smith_U", _part("smith", "U"), 1, 1, "smith_U(A)", "Smith: unimodulares U", "Smith: unimodular U", "newman1972"),
        ("smith_V", _part("smith", "V"), 1, 1, "smith_V(A)", "Smith: unimodulares V", "Smith: unimodular V", "newman1972"),
        ("hermite_H", _part("hermite", "H"), 1, 1, "hermite_H(A)", "Hermite-Normalform H = UA (Zeilenform)", "Hermite normal form H = UA (row style)", "newman1972"),
        ("hermite_U", _part("hermite", "U"), 1, 1, "hermite_U(A)", "Hermite: unimodulares U", "Hermite: unimodular U", "newman1972"),
        ("frobenius_C", _part("frobenius", "C"), 1, 1, "frobenius_C(A)", "rationale Normalform (Frobenius)", "rational canonical (Frobenius) form", "dummit2004 " + H),
        ("frobenius_P", _part("frobenius", "P"), 1, 1, "frobenius_P(A)", "Frobenius: P in A = PCP⁻¹", "Frobenius: P in A = PCP⁻¹", "dummit2004 " + H),
        ("rankfact_C", _part("rankfact", "C"), 1, 1, "rankfact_C(A)", "Rangfaktorisierung: Pivotspalten C", "rank factorisation: pivot columns C", H),
        ("rankfact_F", _part("rankfact", "F"), 1, 1, "rankfact_F(A)", "Rangfaktorisierung: F in A = CF", "rank factorisation: F in A = CF", H),
        ("qz_S", _qz_part("S"), 2, 2, "qz_S(A, B)", "QZ: oberes S in A = QSZᴴ", "QZ: upper S in A = QSZᴴ", "moler1973 " + G),
        ("qz_T", _qz_part("T"), 2, 2, "qz_T(A, B)", "QZ: oberes T in B = QTZᴴ", "QZ: upper T in B = QTZᴴ", "moler1973 " + G),
        ("qz_Q", _qz_part("Q"), 2, 2, "qz_Q(A, B)", "QZ: unitäres Q", "QZ: unitary Q", "moler1973 " + G),
        ("qz_Z", _qz_part("Z"), 2, 2, "qz_Z(A, B)", "QZ: unitäres Z", "QZ: unitary Z", "moler1973 " + G),
    ]),
    ("subspaces", "Unterräume", "Subspaces", [
        ("nullspace", _f_nullspace, 1, 1, "nullspace(A)", "Basis des Kerns (Spalten)", "basis of the null space (columns)", H),
        ("colspace", _f_colspace, 1, 1, "colspace(A)", "Basis des Spaltenraums (Pivotspalten)", "basis of the column space (pivot columns)", H),
        ("rowspace", _f_rowspace, 1, 1, "rowspace(A)", "Basis des Zeilenraums (als Spalten)", "basis of the row space (as columns)", H),
        ("leftnull", _f_leftnull, 1, 1, "leftnull(A)", "Basis des linken Kerns", "basis of the left null space", H),
        ("orth", _f_orth, 1, 1, "orth(A)", "Orthonormalbasis des Spaltenraums", "orthonormal basis of the column space", G),
        ("onb_null", _f_onb_null, 1, 1, "onb_null(A)", "Orthonormalbasis des Kerns", "orthonormal basis of the null space", G),
        ("onb_row", _f_onb_row, 1, 1, "onb_row(A)", "Orthonormalbasis des Zeilenraums", "orthonormal basis of the row space", G),
        ("onb_left", _f_onb_left, 1, 1, "onb_left(A)", "Orthonormalbasis des linken Kerns", "orthonormal basis of the left null space", G),
        ("gramschmidt", _f_gramschmidt, 1, 1, "gramschmidt(A)", "Gram–Schmidt auf den Spalten", "Gram–Schmidt on the columns", G),
    ]),
    ("spectral", "Spektrum", "Spectral", [
        ("charpoly", _f_charpoly, 1, 1, "charpoly(A)", "charakteristisches Polynom det(xI − A)", "characteristic polynomial det(xI − A)", H),
        ("minpoly", _f_minpoly, 1, 1, "minpoly(A)", "Minimalpolynom (exakt)", "minimal polynomial (exact)", H),
        ("specrad", _f_specrad, 1, 1, "specrad(A)", "Spektralradius", "spectral radius", H),
        ("singvals", _f_singvals, 1, 1, "singvals(A)", "Singulärwerte, auch komplex", "singular values, also complex", H),
        ("eigmult", _f_eigmult, 1, 1, "eigmult(A)", "je Eigenwert: λ, algebraische, geometrische Vielfachheit", "per eigenvalue: λ, algebraic, geometric multiplicity", H),
        ("algmult", _f_algmult, 2, 2, "algmult(A, λ)", "algebraische Vielfachheit von λ", "algebraic multiplicity of λ", H),
        ("geomult", _f_geomult, 2, 2, "geomult(A, λ)", "geometrische Vielfachheit von λ", "geometric multiplicity of λ", H),
        ("inertia", _f_inertia, 1, 1, "inertia(A)", "Trägheit [n₊, n₋, n₀]", "inertia [n₊, n₋, n₀]", H),
        ("signature", _f_signature, 1, 1, "signature(A)", "Signatur n₊ − n₋", "signature n₊ − n₋", H),
        ("gershgorin", _f_gershgorin, 1, 1, "gershgorin(A)", "Gerschgorin-Kreise: Mittelpunkt, Radius", "Gershgorin discs: centre, radius", H),
        ("geig", _f_geig, 2, 2, "geig(A, B)", "verallgemeinerte Eigenwerte Ax = λBx, auch ∞", "generalised eigenvalues Ax = λBx, also ∞", "moler1973 " + G),
        ("numrad", _f_numrad, 1, 1, "numrad(A)", "numerischer Radius", "numerical radius", "mengi2005 " + H),
        ("fov", _f_fov, 1, 2, "fov(A, m)", "Randpunkte des Wertebereichs", "boundary points of the field of values", "johnson1978 " + H),
        ("rayleigh", _f_rayleigh, 2, 2, "rayleigh(A, x)", "Rayleigh-Quotient xᴴAx / xᴴx", "Rayleigh quotient xᴴAx / xᴴx", H),
    ]),
    ("norms", "Normen und Kondition", "Norms and conditioning", [
        ("mnorm", _f_mnorm, 1, 2, 'mnorm(A, p)', 'Matrixnorm p = 1, 2, inf, "fro", "max", "nuc"', 'matrix norm p = 1, 2, inf, "fro", "max", "nuc"', H),
        ("norm1", _norm_fn(1, "norm1"), 1, 1, "norm1(A)", "1-Norm (grösste Spaltensumme)", "1-norm (max column sum)", H),
        ("norm2", _norm_fn(2, "norm2"), 1, 1, "norm2(A)", "Spektralnorm", "spectral norm", H),
        ("norminf", _norm_fn("inf", "norminf"), 1, 1, "norminf(A)", "∞-Norm (grösste Zeilensumme)", "∞-norm (max row sum)", H),
        ("normfro", _norm_fn("fro", "normfro"), 1, 1, "normfro(A)", "Frobenius-Norm", "Frobenius norm", H),
        ("normmax", _norm_fn("max", "normmax"), 1, 1, "normmax(A)", "grösster Betrag eines Eintrags", "largest absolute entry", H),
        ("normnuc", _norm_fn("nuc", "normnuc"), 1, 1, "normnuc(A)", "Nuklearnorm", "nuclear norm", H),
        ("schatten", _f_schatten, 2, 2, "schatten(A, p)", "Schatten-p-Norm", "Schatten p-norm", H),
        ("kyfan", _f_kyfan, 2, 2, "kyfan(A, k)", "Ky-Fan-k-Norm", "Ky Fan k-norm", H),
        ("condp", _f_condp, 1, 2, 'condp(A, p)', 'Konditionszahl zur Norm p (1, 2, inf, "fro", "max", "nuc")', 'condition number in norm p (1, 2, inf, "fro", "max", "nuc")', G),
        ("lognorm", _f_lognorm, 1, 2, "lognorm(A, p)", "logarithmische Norm (p = 1, 2, inf)", "logarithmic norm (p = 1, 2, inf)", HI),
    ]),
    ("matfun", "Matrixfunktionen", "Matrix functions", [
        ("expm", _f_expm, 1, 1, "expm(A)", "Matrixexponential (Padé, Skalieren und Quadrieren)", "matrix exponential (Padé scaling and squaring)", "almohy2009 " + HI),
        ("logm", _f_logm, 1, 1, "logm(A)", "Hauptwert des Logarithmus", "principal logarithm", "almohy2012 " + HI),
        ("sqrtm", _f_sqrtm, 1, 1, "sqrtm(A)", "Hauptwert der Wurzel (Schur)", "principal square root (Schur)", "bjorck1983 " + HI),
        ("powm", _f_powm, 2, 2, "powm(A, p)", "Potenz mit reellem Exponenten (Hauptwert)", "real power (principal value)", HI),
        ("sinm", _f_sinm, 1, 1, "sinm(A)", "Matrixsinus", "matrix sine", HI),
        ("cosm", _f_cosm, 1, 1, "cosm(A)", "Matrixkosinus", "matrix cosine", HI),
        ("tanm", _f_tanm, 1, 1, "tanm(A)", "Matrixtangens", "matrix tangent", HI),
        ("sinhm", _f_sinhm, 1, 1, "sinhm(A)", "Sinus hyperbolicus", "hyperbolic sine", HI),
        ("coshm", _f_coshm, 1, 1, "coshm(A)", "Kosinus hyperbolicus", "hyperbolic cosine", HI),
        ("polyvalm", _f_polyvalm, 2, 2, "polyvalm(p, A)", "Polynom p an der Matrix A", "polynomial p evaluated at matrix A", HI),
    ]),
    ("ginverse", "Verallgemeinerte Inverse", "Generalised inverses", [
        ("drazin", _f_drazin, 1, 1, "drazin(A)", "Drazin-Inverse", "Drazin inverse", BG),
        ("group_inverse", _f_group_inverse, 1, 1, "group_inverse(A)", "Gruppeninverse (Index ≤ 1)", "group inverse (index ≤ 1)", BG),
        ("leftinv", _f_leftinv, 1, 1, "leftinv(A)", "Linksinverse (voller Spaltenrang)", "left inverse (full column rank)", BG),
        ("rightinv", _f_rightinv, 1, 1, "rightinv(A)", "Rechtsinverse (voller Zeilenrang)", "right inverse (full row rank)", BG),
    ]),
    ("equations", "Matrixgleichungen", "Matrix equations", [
        ("sylvester", _f_sylvester, 3, 3, "sylvester(A, B, C)", "löst AX + XB = C", "solves AX + XB = C", "bartels1972 " + G),
        ("lyapunov", _f_lyapunov, 2, 2, "lyapunov(A, Q)", "löst AX + XAᴴ = Q", "solves AX + XAᴴ = Q", "bartels1972 " + H),
        ("dlyapunov", _f_dlyapunov, 2, 2, "dlyapunov(A, Q)", "Stein: löst AXAᴴ − X + Q = 0", "Stein: solves AXAᴴ − X + Q = 0", H),
        ("care", _f_care, 4, 4, "care(A, B, Q, R)", "stetige algebraische Riccati-Gleichung", "continuous algebraic Riccati equation", "laub1979"),
        ("dare", _f_dare, 4, 4, "dare(A, B, Q, R)", "diskrete algebraische Riccati-Gleichung", "discrete algebraic Riccati equation", "laub1979"),
        ("lstsq", _f_lstsq, 2, 2, "lstsq(A, b)", "kleinste Quadrate (bei Rangabfall normminimal)", "least squares (minimum norm if rank deficient)", G),
        ("minnorm", _f_minnorm, 2, 2, "minnorm(A, b)", "Lösung kleinster Norm eines lösbaren Systems", "minimum-norm solution of a consistent system", BG),
    ]),
    ("constructors", "Spezielle Matrizen", "Special matrices", [
        ("hilbert", _f_hilbert, 1, 1, "hilbert(n)", "Hilbert-Matrix", "Hilbert matrix", H),
        ("invhilbert", _f_invhilbert, 1, 1, "invhilbert(n)", "exakte Inverse der Hilbert-Matrix", "exact inverse of the Hilbert matrix", H),
        ("vandermonde", _f_vandermonde, 1, 2, "vandermonde(x, n)", "Vandermonde-Matrix, Potenzen aufsteigend", "Vandermonde matrix, increasing powers", H),
        ("toeplitz", _f_toeplitz, 1, 2, "toeplitz(c, r)", "Toeplitz-Matrix aus erster Spalte und Zeile", "Toeplitz matrix from first column and row", G),
        ("hankel", _f_hankel, 1, 2, "hankel(c, r)", "Hankel-Matrix aus erster Spalte und letzter Zeile", "Hankel matrix from first column and last row", G),
        ("circulant", _f_circulant, 1, 1, "circulant(c)", "zirkulante Matrix aus erster Spalte", "circulant matrix from first column", H),
        ("companion", _f_companion, 1, 1, "companion(p)", "Begleitmatrix des Polynoms p", "companion matrix of polynomial p", H),
        ("cauchy", _f_cauchy, 2, 2, "cauchy(x, y)", "Cauchy-Matrix 1/(xᵢ − yⱼ)", "Cauchy matrix 1/(xᵢ − yⱼ)", H),
        ("pascal", _f_pascal, 1, 2, 'pascal(n, "sym")', 'Pascal-Matrix ("sym", "lower", "upper")', 'Pascal matrix ("sym", "lower", "upper")', H),
        ("rosser", _f_rosser, 0, 0, "rosser()", "Rosser-Testmatrix 8×8", "Rosser test matrix 8×8", G),
        ("magic", _f_magic, 1, 1, "magic(n)", "magisches Quadrat", "magic square", H),
        ("hadamard_matrix", _f_hadamard_matrix, 1, 1, "hadamard_matrix(n)", "Hadamard-Matrix (Sylvester, Paley)", "Hadamard matrix (Sylvester, Paley)", "paley1933 " + H),
        ("rotation2", _f_rotation2, 1, 1, "rotation2(θ)", "Drehmatrix in der Ebene", "plane rotation matrix", G),
        ("rotation3", _f_rotation3, 2, 2, "rotation3(Achse, θ)", "Drehmatrix im Raum (Rodrigues)", "3D rotation matrix (Rodrigues)", G),
        ("householder", _f_householder, 1, 1, "householder(v)", "Householder-Spiegelung an v⊥", "Householder reflection across v⊥", G),
        ("givens", _f_givens, 2, 4, "givens(n, i, j, θ)", "Givens-Drehung, oder (a, b): G·[a, b]ᵀ = [r, 0]ᵀ", "Givens rotation, or (a, b): G·[a, b]ᵀ = [r, 0]ᵀ", G),
        ("permmatrix", _f_permmatrix, 1, 1, "permmatrix(p)", "Permutationsmatrix zu p (ab 1)", "permutation matrix of p (1-based)", H),
        ("commutation", _f_commutation, 1, 2, "commutation(m, n)", "Kommutationsmatrix: K·vec(A) = vec(Aᵀ)", "commutation matrix: K·vec(A) = vec(Aᵀ)", "magnus2019"),
        ("duplication", _f_duplication, 1, 1, "duplication(n)", "Duplikationsmatrix: D·vech(A) = vec(A)", "duplication matrix: D·vech(A) = vec(A)", "magnus2019"),
        ("elimination", _f_elimination, 1, 1, "elimination(n)", "Eliminationsmatrix: L·vec(A) = vech(A)", "elimination matrix: L·vec(A) = vech(A)", "magnus2019"),
        ("jordan_block", _f_jordan_block, 2, 2, "jordan_block(λ, k)", "Jordan-Block der Grösse k", "Jordan block of size k", H),
        ("symplectic_J", _f_symplectic_J, 1, 1, "symplectic_J(n)", "symplektische Form [[0, I], [−I, 0]], 2n×2n", "symplectic form [[0, I], [−I, 0]], 2n×2n", H),
    ]),
]

_MAY_BE_INF = {"geig", "condp"}                                 # unendliche Werte sind hier ein echtes Ergebnis


def _guard(name, fn):
    """Einheitliche Fehler: numpy-Ausnahmen werden zu CalcError, ein nicht endliches Ergebnis wird nicht ausgegeben."""
    @functools.wraps(fn)
    def run(*args):
        try:
            with np.errstate(all="ignore"):
                out = fn(*args)
        except np.linalg.LinAlgError as e:
            raise E.CalcError(f"{name}: {E._linalg_msg(e)}") from e
        except (OverflowError, ZeroDivisionError, FloatingPointError) as e:
            raise E.CalcError(f"{name}: das Ergebnis ist numerisch nicht darstellbar") from e
        if isinstance(out, dict):
            vals = out.values()
        else:
            vals = (out,)
        for v in vals:
            a = np.asarray(v)
            if a.dtype.kind in "fc" and a.size:
                if np.any(np.isnan(a)) or (name not in _MAY_BE_INF and np.any(np.isinf(a))):
                    raise E.CalcError(f"{name}: das Ergebnis ist nicht endlich")
        return out
    return run


DECOMPOSITIONS = {k: _guard(k, v) for k, v in DECOMPOSITIONS.items()}
FUNCTIONS = {row[0]: (_guard(row[0], row[1]), row[2], row[3]) for _g in _TABLE for row in _g[3]}
CATALOG = [{"id": g[0], "de": g[1], "en": g[2],
            "items": [{"name": r[0], "sig": r[4], "de": r[5], "en": r[6], "refs": r[7].split()} for r in g[3]]}
           for g in _TABLE]
del H, G, HI, BG

E.MATFUNCS.update(FUNCTIONS)
