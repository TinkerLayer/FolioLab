"""Variablen einer Matrix so bestimmen, dass sie gewählte Eigenschaften hat.

Jede Eigenschaft wird in Bedingungen an die Einträge übersetzt (Polynomgleichungen, Ungleichungen, Fallunterscheidungen)
und mit SymPy gelöst. Das Ergebnis ist eine von fünf Antworten:

    always        die Eigenschaft gilt für alle Werte der Variablen
    solved        die Lösungen sind vollständig beschrieben
    example       mindestens eine geprüfte Lösung, die Lösungsmenge ist aber nicht vollständig beschrieben
    impossible    bewiesen unmöglich, mit Begründung
    undetermined  weder Lösung noch Beweis gefunden (es wird nichts geraten)

„impossible“ steht nur, wenn die Fälle erschöpfend behandelt sind: Gröbnerbasis {1}, keine reelle Nullstelle,
widersprüchliche lineare Ungleichungen (Fourier-Motzkin), eine Ungleichung ohne erfüllbaren Punkt. Jede gefundene Lösung
wird eingesetzt und mit `matprops.check` unabhängig nachgeprüft.
"""
from __future__ import annotations

import ast
import itertools
import json
import os
import random
import subprocess
import sys
import time
from fractions import Fraction

from . import expr as E

sp = None                                                # SymPy wird erst bei Bedarf geladen
MAX_N = 6
MAX_CASES = 128
MAX_COMPONENTS = 32
SEARCH_VALUES = (0, 1, -1, 2, -2, 3, 0.5, -0.5, -3, 4, 0.25, 5)
LIMIT_S = 20.0


class MatSolveError(E.CalcError):
    pass


def available() -> bool:
    try:
        import sympy  # noqa: F401
        return True
    except ImportError:
        return False


def _need():
    global sp
    if sp is None:
        try:
            import sympy
        except ImportError as e:
            raise MatSolveError("Zum Lösen nach Variablen wird SymPy gebraucht (pip install sympy).") from e
        sp = sympy
    return sp


def _msg(de, en):
    return {"de": de, "en": en}


# ----------------------------------------------------------------------------- Einträge lesen
_FUNCS = {"sqrt": lambda x: sp.sqrt(x), "sin": lambda x: sp.sin(x), "cos": lambda x: sp.cos(x),
          "tan": lambda x: sp.tan(x), "exp": lambda x: sp.exp(x), "ln": lambda x: sp.log(x),
          "abs": lambda x: sp.Abs(x)}


def _num(v):
    if isinstance(v, bool):
        raise MatSolveError("Wert nicht erlaubt")
    if isinstance(v, int):
        return sp.Integer(v)
    if isinstance(v, float):
        if v != v or v in (float("inf"), float("-inf")):
            raise MatSolveError("Matrixeintrag ist keine endliche Zahl")
        return sp.Rational(repr(v))
    if isinstance(v, complex):
        return _num(v.real) + sp.I * _num(v.imag)
    raise MatSolveError("Wert nicht erlaubt")


def _to_sym(n, syms):
    t = type(n)
    if t is ast.Constant:
        return _num(n.value)
    if t is ast.Name:
        k = n.id
        if k == "pi":
            return sp.pi
        if k in ("i", "j"):
            return sp.I
        if k not in syms:
            syms[k] = sp.Symbol(k, real=True)
        return syms[k]
    if t is ast.UnaryOp:
        v = _to_sym(n.operand, syms)
        if isinstance(n.op, ast.USub):
            return -v
        if isinstance(n.op, ast.UAdd):
            return v
    if t is ast.BinOp:
        if isinstance(n.op, ast.Pow) and isinstance(n.left, ast.Name) and n.left.id == "e":
            return sp.exp(_to_sym(n.right, syms))                # e^x: Eulersche Zahl, sonst ist e eine Variable
        a, b = _to_sym(n.left, syms), _to_sym(n.right, syms)
        if isinstance(n.op, ast.Add):
            return a + b
        if isinstance(n.op, ast.Sub):
            return a - b
        if isinstance(n.op, ast.Mult):
            return a * b
        if isinstance(n.op, ast.Div):
            if b == 0:
                raise MatSolveError("Division durch null in einem Matrixeintrag")
            return a / b
        if isinstance(n.op, ast.Pow):
            return a ** b
    if t is ast.Call and isinstance(n.func, ast.Name) and n.func.id in _FUNCS and len(n.args) == 1:
        return _FUNCS[n.func.id](_to_sym(n.args[0], syms))
    raise MatSolveError("Dieser Ausdruck ist in einem Matrixeintrag nicht möglich "
                        "(erlaubt: + − · / ^, sqrt, sin, cos, tan, exp, ln, abs)")


def parse_cells(cells, known=None):
    """Zellen (Zahl, {"re","im"} oder Text wie "2a+1") -> SymPy-Matrix, Symbole. known: Werte vom Blatt."""
    _need()
    if not isinstance(cells, (list, tuple)) or not cells or not isinstance(cells[0], (list, tuple)) or not cells[0]:
        raise MatSolveError("Die Matrix ist leer")
    if any(len(r) != len(cells[0]) for r in cells):
        raise MatSolveError("Die Zeilen der Matrix sind verschieden lang")
    syms, rows = {}, []
    for r in cells:
        row = []
        for c in r:
            if isinstance(c, dict):
                row.append(_num(float(c.get("re", 0))) + sp.I * _num(float(c.get("im", 0))))
            elif isinstance(c, (int, float)):
                row.append(_num(c))
            else:
                s = str(c).strip()
                if not s:
                    raise MatSolveError("Ein Matrixeintrag ist leer")
                row.append(_to_sym(E.parse(s, frozenset(_FUNCS)), syms))
        rows.append(row)
    M = sp.Matrix(rows)
    if known:
        sub = {syms[k]: _num(float(v)) for k, v in known.items() if k in syms and isinstance(v, (int, float))}
        if sub:
            M = M.subs(sub)
            syms = {k: s for k, s in syms.items() if s not in sub}
    return M, syms


# ----------------------------------------------------------------------------- Bedingungen
class Case:
    """Eine Konjunktion: alle Gleichungen, Ungleichungen und Ungleich-null-Bedingungen zugleich.
    exact=False: die Bedingungen sind nur notwendig, das Nachprüfen entscheidet."""
    __slots__ = ("eq", "gt", "ge", "ne", "exact")

    def __init__(self, eq=(), gt=(), ge=(), ne=(), exact=True):
        self.eq, self.gt, self.ge, self.ne = list(eq), list(gt), list(ge), list(ne)
        self.exact = exact

    def __and__(self, o):
        return Case(self.eq + o.eq, self.gt + o.gt, self.ge + o.ge, self.ne + o.ne, self.exact and o.exact)


_ZERO_WHERE = {
    "zero": lambda i, j, n: True, "identity": lambda i, j, n: i != j, "scalar": lambda i, j, n: i != j,
    "diagonal": lambda i, j, n: i != j,
    "upper_triangular": lambda i, j, n: i > j, "lower_triangular": lambda i, j, n: i < j,
    "strictly_upper": lambda i, j, n: i >= j, "strictly_lower": lambda i, j, n: i <= j,
    "unit_upper": lambda i, j, n: i > j, "unit_lower": lambda i, j, n: i < j,
    "bidiagonal_upper": lambda i, j, n: j not in (i, i + 1), "bidiagonal_lower": lambda i, j, n: j not in (i, i - 1),
    "tridiagonal": lambda i, j, n: abs(i - j) > 1, "pentadiagonal": lambda i, j, n: abs(i - j) > 2,
    "upper_hessenberg": lambda i, j, n: i > j + 1, "lower_hessenberg": lambda i, j, n: j > i + 1,
    "antidiagonal": lambda i, j, n: i + j != n - 1, "hollow": lambda i, j, n: i == j,
}
_SQUARE_ONLY = {"identity", "scalar", "unit_upper", "unit_lower", "antidiagonal", "hollow"}


def _entries(X):
    return [X[i, j] for i in range(X.rows) for j in range(X.cols)]


def _offdiag(M):
    return [M[i, j] for i in range(M.rows) for j in range(M.cols) if i != j]


def _diag(M):
    return [M[i, i] for i in range(min(M.shape))]


def _minors(M, order):
    return [M.extract(list(r), list(c)).det(method="berkowitz")
            for r in itertools.combinations(range(M.rows), order)
            for c in itertools.combinations(range(M.cols), order)]


def _principal(M):
    return [(k, M.extract(list(s), list(s)).det(method="berkowitz"))
            for k in range(1, M.rows + 1) for s in itertools.combinations(range(M.rows), k)]


def _leading(M):
    return [(k, M[:k, :k].det(method="berkowitz")) for k in range(1, M.rows + 1)]


def _charpoly(M):
    lam = sp.Dummy("lambda")                                 # charpoly liefert ein PurePoly mit eigenem Symbol
    return sp.Poly.from_list([sp.expand(c) for c in M.charpoly(lam).all_coeffs()], gens=lam), lam


def _disc(M):
    if M.rows == 1:
        return sp.Integer(1)
    return sp.expand(_charpoly(M)[0].discriminant())


def _hurwitz(cs):
    """Routh-Hurwitz: cs = [a0 … an] absteigend, a0 > 0. Hauptminoren der Hurwitz-Matrix H[i,j] = a[2j−i]."""
    n = len(cs) - 1

    def at(k):
        return cs[k] if 0 <= k <= n else sp.Integer(0)

    return [sp.Matrix(k, k, lambda r, c: at(2 * (c + 1) - (r + 1))).det(method="berkowitz") for k in range(1, n + 1)]


def _J(n):
    k = n // 2
    return sp.Matrix(n, n, lambda i, j: 1 if j == i + k and i < k else (-1 if i == j + k and j < k else 0))


def _abs_sum(M, i, by_col=False):
    k = M.rows if by_col else M.cols
    return sum(sp.Abs(M[j, i] if by_col else M[i, j]) for j in range(k) if j != i)


def _encode(M, pid):
    """Eigenschaft -> Liste von Fällen (ODER). None: keine algebraische Übersetzung, dann wird nach Beispielen gesucht."""
    m, n = M.shape
    sq = m == n
    I = sp.eye(n) if sq else None
    H, T = M.H, M.T

    if pid == "square":
        return [Case()] if sq else []
    if pid == "rectangular":
        return [Case()] if not sq else []
    if pid == "row_vector":
        return [Case()] if m == 1 else []
    if pid == "column_vector":
        return [Case()] if n == 1 else []
    if pid == "one_by_one":
        return [Case()] if m == 1 and n == 1 else []

    if pid in _ZERO_WHERE:
        if pid in _SQUARE_ONLY and not sq:
            return []
        c = Case(eq=[M[i, j] for i in range(m) for j in range(n) if _ZERO_WHERE[pid](i, j, n)])
        if pid in ("identity", "unit_upper", "unit_lower"):
            c.eq += [x - 1 for x in _diag(M)]
        if pid == "scalar":
            c.eq += [x - M[0, 0] for x in _diag(M)[1:]]
        return [c]
    if pid == "upper_trapezoidal":
        return [Case(eq=[M[i, j] for i in range(m) for j in range(n) if i > j])]
    if pid == "lower_trapezoidal":
        return [Case(eq=[M[i, j] for i in range(m) for j in range(n) if i < j])]
    if pid == "jordan_block" and sq:
        return [Case(eq=[M[i, j] - (M[0, 0] if i == j else 1 if j == i + 1 else 0) for i in range(n) for j in range(n)])]
    if pid == "skew_circulant" and sq:
        return [Case(eq=[M[i + 1, j + 1] - M[i, j] for i in range(n - 1) for j in range(n - 1)]
                     + [M[i + 1, 0] + M[i, n - 1] for i in range(n - 1)])]
    if pid == "anticirculant" and sq:
        return [Case(eq=[M[i, j] - M[0, (i + j) % n] for i in range(n) for j in range(n)])]
    if pid == "arrowhead" and sq:
        return [Case(eq=[M[i, j] for i in range(n) for j in range(n) if i != j and 0 not in (i, j)], exact=False),
                Case(eq=[M[i, j] for i in range(n) for j in range(n) if i != j and n - 1 not in (i, j)], exact=False)]

    # Symmetrie
    if pid == "symmetric":
        return [Case(eq=_entries(M - T))] if sq else []
    if pid == "skew_symmetric":
        return [Case(eq=_entries(M + T))] if sq else []
    if pid == "hermitian":
        return [Case(eq=_entries(M - H))] if sq else []
    if pid == "skew_hermitian":
        return [Case(eq=_entries(M + H))] if sq else []
    if pid in ("persymmetric", "centrosymmetric", "skew_centrosymmetric", "bisymmetric"):
        if not sq:
            return []
        per = [M[i, j] - M[n - 1 - j, n - 1 - i] for i in range(n) for j in range(n)]
        cen = [M[i, j] - M[n - 1 - i, n - 1 - j] for i in range(n) for j in range(n)]
        ske = [M[i, j] + M[n - 1 - i, n - 1 - j] for i in range(n) for j in range(n)]
        return [Case(eq={"persymmetric": per, "centrosymmetric": cen, "skew_centrosymmetric": ske,
                         "bisymmetric": per + _entries(M - T)}[pid])]

    # Strukturen
    if pid == "toeplitz":
        return [Case(eq=[M[i, j] - M[i + 1, j + 1] for i in range(m - 1) for j in range(n - 1)])]
    if pid == "hankel":
        return [Case(eq=[M[i, j] - M[i + 1, j - 1] for i in range(m - 1) for j in range(1, n)])]
    if pid == "circulant":
        return [Case(eq=[M[i, j] - M[(i + 1) % n, (j + 1) % n] for i in range(n) for j in range(n)])] if sq else []
    if pid == "hilbert":
        return [Case(eq=[M[i, j] - sp.Rational(1, i + j + 1) for i in range(m) for j in range(n)])]
    if pid == "vandermonde":
        return [Case(eq=[M[i, 0] - 1 for i in range(m)]
                     + [M[i, j] - M[i, 1] ** j for i in range(m) for j in range(2, n)], exact=False),
                Case(eq=[M[0, j] - 1 for j in range(n)]
                     + [M[i, j] - M[1, j] ** i for i in range(2, m) for j in range(n)], exact=False)] if n > 1 and m > 1 \
            else None
    if pid == "companion" and sq and n >= 2:
        last = [M[i, j] - (1 if i == j + 1 else 0) for i in range(n) for j in range(n - 1)]
        first = [M[i, j] - (1 if j == i + 1 else 0) for i in range(n - 1) for j in range(n)]
        top = [M[i, j] - (1 if i == j + 1 else 0) for i in range(1, n) for j in range(n)]
        left = [M[i, j] - (1 if j == i + 1 else 0) for i in range(n) for j in range(1, n)]
        return [Case(eq=x, exact=False) for x in (last, first, top, left)]
    if pid == "householder":
        return [Case(eq=_entries(M - T) + _entries(T * M - I) + [M.trace() - (n - 2)])] if sq else []
    if pid == "permutation":
        if not sq:
            return []
        return [Case(eq=[x ** 2 - x for x in _entries(M)] + [sum(M[i, :]) - 1 for i in range(n)]
                     + [sum(M[:, j]) - 1 for j in range(n)])]
    if pid == "signature":
        if not sq:
            return []
        return [Case(eq=_offdiag(M) + [x ** 2 - 1 for x in _diag(M)])]
    if pid == "hadamard":
        return [Case(eq=[x ** 2 - 1 for x in _entries(M)] + _entries(M * T - n * I))] if sq else []
    if pid == "conference":
        if not sq:
            return []
        return [Case(eq=_diag(M) + [x ** 2 - 1 for x in _offdiag(M)] + _entries(M * T - (n - 1) * I))]
    if pid == "monge":
        return [Case(ge=[M[i, j + 1] + M[i + 1, j] - M[i, j] - M[i + 1, j + 1]
                         for i in range(m - 1) for j in range(n - 1)])]

    # Einträge
    if pid == "real":
        return [Case(eq=[sp.im(x) for x in _entries(M)])]
    if pid == "binary":
        return [Case(eq=[x ** 2 - x for x in _entries(M)])]
    if pid == "nonnegative":
        return [Case(ge=_entries(M))]
    if pid == "positive":
        return [Case(gt=_entries(M))]
    if pid == "row_stochastic":
        return [Case(ge=_entries(M), eq=[sum(M[i, :]) - 1 for i in range(m)])]
    if pid == "col_stochastic":
        return [Case(ge=_entries(M), eq=[sum(M[:, j]) - 1 for j in range(n)])]
    if pid == "doubly_stochastic":
        return [Case(ge=_entries(M), eq=[sum(M[i, :]) - 1 for i in range(m)]
                     + [sum(M[:, j]) - 1 for j in range(n)])] if sq else []
    if pid == "substochastic":
        return [Case(ge=_entries(M) + [1 - sum(M[i, :]) for i in range(m)])] if sq else []
    if pid == "z_matrix":
        return [Case(ge=[-x for x in _offdiag(M)])] if sq else []
    if pid == "metzler":
        return [Case(ge=_offdiag(M))] if sq else []
    if pid == "adjacency":
        return [Case(eq=_entries(M - T) + _diag(M) + [x ** 2 - x for x in _entries(M)])] if sq else []
    if pid == "graph_laplacian":
        return [Case(eq=_entries(M - T) + [sum(M[i, :]) for i in range(n)],
                     ge=[-x for x in _offdiag(M)])] if sq else []
    if pid == "distance_matrix":
        if not sq:
            return []
        tri = [M[i, k] + M[k, j] - M[i, j] for i in range(n) for j in range(n) for k in range(n)
               if len({i, j, k}) == 3]
        return [Case(eq=_entries(M - T) + _diag(M), gt=_offdiag(M), ge=tri)]

    # Rang
    if pid == "regular":
        return [Case(ne=[M.det(method="berkowitz")])] if sq else []
    if pid == "singular":
        return [Case(eq=[M.det(method="berkowitz")])] if sq else []
    if pid in ("full_rank", "full_row_rank", "full_col_rank", "rank_deficient"):
        k = min(m, n)
        if (pid == "full_row_rank" and m > n) or (pid == "full_col_rank" and n > m):
            return []
        mins = [x for x in _minors(M, k)] if sp.binomial(m, k) * sp.binomial(n, k) <= 70 else None
        if mins is None:
            return None
        if pid == "rank_deficient":
            return [Case(eq=mins)]
        return [Case(ne=[x]) for x in mins]
    if pid == "rank_one":
        if sp.binomial(m, 2) * sp.binomial(n, 2) > 70:
            return None
        two = _minors(M, 2) if min(m, n) >= 2 else []
        return [Case(eq=two, ne=[x]) for x in _entries(M)]
    if pid == "unimodular":
        if not sq:
            return []
        d = M.det(method="berkowitz")
        return [Case(eq=[d - 1], exact=False), Case(eq=[d + 1], exact=False)]

    # Algebra
    if not sq and pid in ("idempotent", "involutory", "tripotent", "nilpotent", "unipotent", "orthogonal_projector",
                          "oblique_projector", "normal", "orthogonal", "unitary", "rotation", "reflection",
                          "symplectic", "hamiltonian", "skew_hamiltonian", "coninvolutory", "positive_definite",
                          "positive_semidefinite", "negative_definite", "negative_semidefinite", "indefinite",
                          "p_matrix", "p0_matrix", "diagonalizable", "unitarily_diagonalizable", "defective",
                          "derogatory", "nonderogatory", "simple_spectrum", "real_spectrum", "hurwitz_stable",
                          "schur_stable", "m_matrix", "singular_m_matrix", "stieltjes", "inverse_positive",
                          "sdd_row", "sdd_col", "wdd_row", "wdd_col", "skew_involutory", "real_diagonalizable",
                          "positive_stable"):
        return []
    if pid == "idempotent":
        return [Case(eq=_entries(M * M - M))]
    if pid == "involutory":
        return [Case(eq=_entries(M * M - I))]
    if pid == "skew_involutory":
        return [Case(eq=_entries(M * M + I))] if sq else []
    if pid == "tripotent":
        return [Case(eq=_entries(M * M * M - M))]
    if pid == "nilpotent":
        return [Case(eq=list(_charpoly(M)[0].all_coeffs()[1:]))]
    if pid == "unipotent":
        p, lam = _charpoly(M)
        q = sp.Poly((lam - 1) ** n, lam)
        return [Case(eq=[a - b for a, b in zip(p.all_coeffs(), q.all_coeffs())])]
    if pid == "orthogonal_projector":
        return [Case(eq=_entries(M * M - M) + _entries(M - H))]
    if pid == "oblique_projector":
        return [Case(eq=_entries(M * M - M), ne=[x]) for x in dict.fromkeys(_entries(M - H)) if x != 0]
    if pid == "normal":
        return [Case(eq=_entries(M * H - H * M))]
    if pid == "unitarily_diagonalizable":
        return [Case(eq=_entries(M * H - H * M))]
    if pid == "partial_isometry":
        return [Case(eq=_entries(M * H * M - M))]
    if pid == "orthogonal":
        return [Case(eq=[sp.im(x) for x in _entries(M)] + _entries(T * M - I))]
    if pid == "unitary":
        return [Case(eq=_entries(H * M - I))]
    if pid == "semi_orthogonal":
        out = []
        if m >= n:
            out.append(Case(eq=_entries(T * M - sp.eye(n))))
        if n >= m:
            out.append(Case(eq=_entries(M * T - sp.eye(m))))
        return out
    if pid == "semi_unitary":
        out = []
        if m >= n:
            out.append(Case(eq=_entries(H * M - sp.eye(n))))
        if n >= m:
            out.append(Case(eq=_entries(M * H - sp.eye(m))))
        return out
    if pid == "rotation":
        return [Case(eq=_entries(T * M - I) + [M.det(method="berkowitz") - 1])]
    if pid == "reflection":
        return [Case(eq=_entries(T * M - I) + [M.det(method="berkowitz") + 1])]
    if pid in ("symplectic", "hamiltonian", "skew_hamiltonian"):
        if n % 2:
            return []
        J = _J(n)
        if pid == "symplectic":
            return [Case(eq=_entries(T * J * M - J))]
        return [Case(eq=_entries(J * M - (J * M).T if pid == "hamiltonian" else J * M + (J * M).T))]
    if pid == "coninvolutory":
        return [Case(eq=_entries(M * M.conjugate() - I))]

    # Definitheit
    herm = _entries(M - H) if sq else []
    if pid == "positive_definite":
        return [Case(eq=herm, gt=[d for _, d in _leading(M)])] if n <= MAX_N else None
    if pid == "negative_definite":
        return [Case(eq=herm, gt=[(-1) ** k * d for k, d in _leading(M)])] if n <= MAX_N else None
    if pid == "positive_semidefinite":
        return [Case(eq=herm, ge=[d for _, d in _principal(M)])] if n <= 5 else None
    if pid == "negative_semidefinite":
        return [Case(eq=herm, ge=[(-1) ** k * d for k, d in _principal(M)])] if n <= 5 else None
    if pid == "indefinite":
        if n == 2:
            return [Case(eq=herm, gt=[-M.det(method="berkowitz")])]
        return None
    if pid == "p_matrix":
        return [Case(gt=[d for _, d in _principal(M)])] if n <= 5 else None
    if pid == "p0_matrix":
        return [Case(ge=[d for _, d in _principal(M)])] if n <= 5 else None
    if pid in ("copositive", "strictly_copositive") and sq and n == 2:
        a, b, c = M[0, 0], (M[0, 1] + M[1, 0]) / 2, M[1, 1]          # entschieden am symmetrischen Teil
        if pid == "copositive":
            return [Case(ge=[a, c, b]), Case(ge=[a, c, a * c - b ** 2])]
        return [Case(gt=[a, c], ge=[b]), Case(gt=[a, c, a * c - b ** 2])]

    # Spektrum
    if pid == "simple_spectrum":
        return [Case(ne=[_disc(M)])]
    if n == 2 and pid == "real_diagonalizable":
        return [Case(gt=[_disc(M)]), Case(eq=[M[0, 1], M[1, 0], M[0, 0] - M[1, 1]])]
    if pid == "positive_stable":
        return [Case(gt=_hurwitz(_charpoly(-M)[0].all_coeffs()))] if n <= 4 else None
    if n == 2 and pid in ("diagonalizable", "nonderogatory", "defective", "derogatory"):
        d, sc = _disc(M), [M[0, 1], M[1, 0], M[0, 0] - M[1, 1]]        # 2×2: ein Doppel-Eigenwert ist skalar oder defekt
        not_scalar = [Case(ne=[x]) for x in sc]
        if pid == "diagonalizable":
            return [Case(ne=[d]), Case(eq=sc)]
        if pid == "nonderogatory":
            return not_scalar
        if pid == "derogatory":
            return [Case(eq=sc)]
        return [Case(eq=[d], ne=[x]) for x in sc]
    if pid in ("diagonalizable", "nonderogatory"):
        d = _disc(M)
        return [Case(ne=[d]), Case(eq=[d], exact=False)]
    if pid in ("defective", "derogatory"):
        return [Case(eq=[_disc(M)], exact=False)]
    if pid == "real_spectrum":
        if n > 3:
            return None
        pw = [(M ** k).trace() if k else sp.Integer(n) for k in range(2 * n - 1)]
        Hm = sp.Matrix(n, n, lambda i, j: pw[i + j])                     # Hermite: alle Eigenwerte reell ⇔ H ⪰ 0
        return [Case(ge=[d for _, d in _principal(Hm)])]
    if pid == "hurwitz_stable":
        return [Case(gt=_hurwitz(_charpoly(M)[0].all_coeffs()))] if n <= 4 else None
    if pid == "schur_stable":
        if n > 3:
            return None
        p, lam = _charpoly(M)
        z = sp.Dummy("z")
        q = sp.Poly(sp.expand(sp.cancel((1 - z) ** n * p.as_expr().subs(lam, (1 + z) / (1 - z)))), z)
        cs = [q.coeff_monomial(z ** k) for k in range(n, -1, -1)]        # Möbius: Einheitskreis -> linke Halbebene
        return [Case(gt=[cs[0]] + _hurwitz(cs))]

    # Dominanz
    if pid in ("sdd_row", "wdd_row", "sdd_col", "wdd_col"):
        by_col = pid.endswith("col")
        terms = [sp.Abs(M[i, i]) - _abs_sum(M, i, by_col) for i in range(n)]
        return [Case(gt=terms)] if pid.startswith("sdd") else [Case(ge=terms, exact=False)]

    # Nichtnegative Matrizen
    if pid == "m_matrix":
        return [Case(ge=[-x for x in _offdiag(M)], gt=[d for _, d in _principal(M)])] if n <= 5 else None
    if pid == "singular_m_matrix":
        if n > 5:
            return None
        return [Case(ge=[-x for x in _offdiag(M)] + [d for _, d in _principal(M)],
                     eq=[M.det(method="berkowitz")], exact=False)]
    if pid == "stieltjes":
        return [Case(eq=herm, ge=[-x for x in _offdiag(M)], gt=[d for _, d in _leading(M)])] if n <= MAX_N else None
    if pid == "inverse_positive":
        if n > 4:
            return None
        d, adj = M.det(method="berkowitz"), M.adjugate()
        return [Case(gt=[d], ge=_entries(adj)), Case(gt=[-d], ge=[-x for x in _entries(adj)])]
    if pid in ("totally_positive", "totally_nonnegative"):
        if max(m, n) > 4:
            return None
        mins = [x for k in range(1, min(m, n) + 1) for x in _minors(M, k)]
        return [Case(gt=mins)] if pid == "totally_positive" else [Case(ge=mins)]
    return None


# ----------------------------------------------------------------------------- Normieren
def _expand_abs(case):
    """|p| in den Ungleichungen: je Betrag zwei Vorzeichenfälle (höchstens acht Beträge)."""
    atoms = sorted({a for x in case.gt + case.ge for a in x.atoms(sp.Abs)}, key=str)
    if not atoms:
        return [case], True
    if len(atoms) > 8:
        return [case], False
    out = []
    for signs in itertools.product((1, -1), repeat=len(atoms)):
        sub = {a: s * a.args[0] for a, s in zip(atoms, signs)}
        out.append(Case(case.eq, [x.xreplace(sub) for x in case.gt],
                        [x.xreplace(sub) for x in case.ge] + [s * a.args[0] for a, s in zip(atoms, signs)],
                        case.ne, case.exact))
    return out, True


def _circle_reduce(p, trig):
    for c, s in trig.values():
        if p.has(c):
            p = sp.rem(sp.Poly(p, c), sp.Poly(c ** 2 + s ** 2 - 1, c)).as_expr()
    return sp.expand(p)


def _clean(case, trig):
    """Real- und Imaginärteil trennen, Nenner entfernen. Rückgabe None: ein Widerspruch steht schon da."""
    eq, gt, ge, ne = [], [], [], []

    def split(x):
        x = sp.together(sp.expand(x))
        n, d = sp.fraction(x)
        if d.free_symbols:
            ne.append(d)
        return n, d

    for x in case.eq:
        n, _ = split(x)
        re, im = sp.expand(n).as_real_imag()
        eq += [_circle_reduce(re, trig), _circle_reduce(im, trig)]
    for src, dst in ((case.gt, gt), (case.ge, ge)):
        for x in src:
            n, d = split(x)
            re, im = sp.expand(n * d).as_real_imag()
            dst.append(_circle_reduce(re, trig))
            eq.append(_circle_reduce(im, trig))
    for x in case.ne:
        n, _ = split(x)
        re, im = sp.expand(n).as_real_imag()
        ne.append(_circle_reduce(sp.expand(re ** 2 + im ** 2), trig))
    eq = [x for x in dict.fromkeys(eq) if x != 0]
    if any(x.is_number and x != 0 for x in eq):
        return None
    if any(x.is_number and x <= 0 for x in gt) or any(x.is_number and x < 0 for x in ge) \
            or any(x.is_number and x == 0 for x in ne):
        return None
    return (eq, list(dict.fromkeys(x for x in gt if not x.is_number)),
            list(dict.fromkeys(x for x in ge if not x.is_number)),
            list(dict.fromkeys(x for x in ne if not x.is_number)))


# ----------------------------------------------------------------------------- Gleichungen
def _rational(P):
    return P.domain.is_ZZ or P.domain.is_QQ


def _real_reduce(polys, gens):
    """Summen von Quadraten: a² + b² + 1 = 0 hat keine reelle Lösung, a² + b² = 0 heisst a = b = 0."""
    out = []
    for p in polys:
        try:
            P = sp.Poly(p, *gens)
        except sp.PolynomialError:
            out.append(p)
            continue
        ms = P.terms()
        if not _rational(P) or not ms or any(any(e % 2 for e in m) for m, _ in ms) \
                or not (all(c > 0 for _, c in ms) or all(c < 0 for _, c in ms)):
            out.append(p)
            continue
        if any(all(e == 0 for e in m) for m, _ in ms):
            return None, p
        for m, _ in ms:
            out.append(sp.prod(g ** (e // 2) for g, e in zip(gens, m)))
    return out, None


def _no_real_root(g, gens):
    fs = sorted(g.free_symbols, key=str)
    if len(fs) != 1:
        return False
    P = sp.Poly(g, fs[0])
    return _rational(P) and P.degree() > 0 and P.count_roots() == 0


def _components(eqs, gens, depth=0, seen=None):
    """Zerlegt das Gleichungssystem über Faktoren in Komponenten. Rückgabe: (Liste von Basen, Begründung falls leer)."""
    seen = seen if seen is not None else set()
    if not eqs:
        return [[]], None
    while True:
        red, bad = _real_reduce(eqs, gens)
        if red is None:
            return [], ("sos", bad)
        if set(red) == set(eqs):
            break
        eqs = red
    G = list(sp.groebner(eqs, *gens, order="grevlex"))
    if G == [1]:
        return [], ("groebner", None)
    key = tuple(sorted(map(str, G)))
    if key in seen:
        return [], ("dup", None)
    seen.add(key)
    for g in G:
        if _no_real_root(g, gens):
            return [], ("noroot", g)
    if depth < 6:
        for g in G:
            fac = [f for f, _ in sp.factor_list(g)[1]]
            if len(fac) > 1:
                out, why = [], None
                for f in fac:
                    sub, w = _components([x for x in G if x != g] + [f], gens, depth + 1, seen)
                    out += sub
                    why = why or w
                    if len(out) > MAX_COMPONENTS:
                        raise MatSolveError("Zu viele Lösungszweige")
                return out, (None if out else why)
    return [G], None


# ----------------------------------------------------------------------------- Ungleichungen
def _fm_infeasible(gt, ge, gens):
    """Fourier-Motzkin für lineare Ungleichungen. True: bewiesen widersprüchlich, None: nicht linear."""
    rows = []
    for src, strict in ((gt, True), (ge, False)):
        for p in src:
            try:
                P = sp.Poly(p, *gens)
            except sp.PolynomialError:
                return None
            if P.total_degree() > 1 or not _rational(P):
                return None
            a = [Fraction(0)] * len(gens)
            b = Fraction(0)
            for m, c in P.terms():
                c = Fraction(int(sp.Rational(c).p), int(sp.Rational(c).q))
                if sum(m) == 0:
                    b = c
                else:
                    a[m.index(1)] = c
            rows.append((a, b, strict))
    for v in range(len(gens)):
        pos = [r for r in rows if r[0][v] > 0]
        neg = [r for r in rows if r[0][v] < 0]
        out = [r for r in rows if r[0][v] == 0]
        if len(pos) * len(neg) + len(out) > 3000:
            return None
        for p in pos:
            for q in neg:
                f, g = -q[0][v], p[0][v]
                out.append(([f * x + g * y for x, y in zip(p[0], q[0])], f * p[1] + g * q[1], p[2] or q[2]))
        rows = out
    return any((b <= 0 if strict else b < 0) for _, b, strict in rows)


def _sup_nonpositive(p, gens, strict):
    """Quadratisches p: True, wenn p > 0 (strict) bzw. p ≥ 0 nirgends erfüllbar ist."""
    try:
        P = sp.Poly(p, *gens)
    except sp.PolynomialError:
        return False
    if P.total_degree() != 2 or not _rational(P):
        return False
    hs = sp.hessian(p, list(gens))
    if not all((-1) ** k * hs[:k, :k].det() >= 0 for k in range(1, len(gens) + 1)) \
            or any(hs[i, i] > 0 for i in range(len(gens))):
        return False
    grad = [sp.diff(p, g) for g in gens]
    sol = sp.solve(grad, list(gens), dict=True)
    if not sol:
        return False
    val = sp.simplify(p.subs(sol[0]))
    return bool(val.is_number and (val <= 0 if strict else val < 0))


def _region(gt, ge, x):
    """Zulässige Menge einer Variablen aus allen Ungleichungen."""
    S = sp.S.Reals
    for src, rel in ((gt, sp.Gt), (ge, sp.Ge)):
        for p in src:
            S = S.intersect(sp.solveset(rel(p, 0), x, domain=sp.S.Reals))
    return S


def _pick(S):
    if isinstance(S, sp.FiniteSet):
        return list(S)[0]
    if isinstance(S, sp.Union):
        return _pick(S.args[0])
    if isinstance(S, sp.Interval):
        a, b = S.start, S.end
        if a == -sp.oo and b == sp.oo:
            return sp.Integer(1)
        if a == -sp.oo:
            return b - 1
        if b == sp.oo:
            return a + 1
        return (a + b) / 2
    if S == sp.S.Reals:
        return sp.Integer(1)
    return None


# ----------------------------------------------------------------------------- Ein Fall
class Piece:
    __slots__ = ("values", "free", "gt", "ge", "ne", "region", "exact")

    def __init__(self, values, free, gt, ge, ne, region, exact):
        self.values, self.free, self.gt, self.ge, self.ne, self.region = values, free, gt, ge, ne, region
        self.exact = exact


def _status(x, strict):
    x = sp.simplify(x) if x.free_symbols == set() else x
    if x.is_number:
        v = sp.N(x)
        if v.is_real is False:
            return False
        return bool(v > 0) if strict else bool(v >= -1e-12)
    return None


def _solve_case(case, gens, trig):
    """Liefert (Stücke, vollständig erledigt?, Begründung für leer)."""
    cl = _clean(case, trig)
    if cl is None:
        return [], True, ("contradiction", None)
    eq, gt, ge, ne = cl
    rel = [c ** 2 + s ** 2 - 1 for c, s in trig.values() if any(x.has(c) or x.has(s) for x in eq + gt + ge + ne)]
    comps, why = _components(eq + rel, gens)
    if not comps:
        return [], True, why
    pieces, done, last = [], True, None
    queue, added = list(comps), 0
    while queue:
        G = queue.pop(0)
        G = [g for g in G if g not in rel] if not eq else G
        if G:
            used = [g for g in gens if any(p.has(g) for p in G)]
            try:
                sols = sp.solve(G, used, dict=True)
            except (NotImplementedError, sp.PolynomialError, ValueError):
                sols = None
            if sols is None or (sols == [] and len(used) > 0):
                done = False
                continue
        else:
            sols = [{}]
        for sol in sols:
            if any(v.is_real is False for v in sol.values()):
                continue
            if ne and any(sp.simplify(x.subs(sol)) == 0 for x in ne):
                continue
            g2, e2, n2, bad = [], [], [], False
            for src, dst, strict in ((gt, g2, True), (ge, e2, False)):
                for x in src:
                    y = sp.expand(x.subs(sol))
                    st = _status(y, strict)
                    if st is False:
                        bad = True
                    elif st is None:
                        dst.append(y)
            if bad:
                last = ("sign", None)
                continue
            n2 = [sp.expand(x.subs(sol)) for x in ne]
            n2 = [x for x in n2 if x.free_symbols]
            for v in sol.values():                            # Nenner ≠ 0, Wurzeln nur aus nichtnegativen Werten
                den = sp.fraction(sp.together(v))[1]
                if den.free_symbols:
                    n2.append(sp.expand(den))
                    added += 1                                # solve teilt durch den Nenner: den Fall Nenner = 0 eigens
                    if added > MAX_COMPONENTS:
                        done = False
                    else:
                        queue += _components(list(G) + [sp.expand(den)], gens)[0]
                for pw in v.atoms(sp.Pow):
                    if pw.exp.is_Rational and pw.exp.q == 2 and pw.base.free_symbols:
                        e2.append(sp.expand(pw.base))
            n2, e2 = list(dict.fromkeys(n2)), list(dict.fromkeys(e2))
            free = sorted({g for g in gens if g not in sol}
                          | {s for v in sol.values() for s in v.free_symbols}
                          | {s for x in g2 + e2 + n2 for s in x.free_symbols}, key=str)
            region = None
            if len(free) == 1 and (g2 or e2):
                try:
                    region = _region(g2, e2, free[0])
                except (NotImplementedError, ValueError, TypeError):
                    region = None
                if region is not None and region == sp.S.EmptySet:
                    last = ("sign", None)
                    continue
            if g2 or e2:
                if _fm_infeasible(g2, e2, free or gens) is True:
                    last = ("linear", None)
                    continue
                if any(_sup_nonpositive(x, free, True) for x in g2) or any(_sup_nonpositive(x, free, False) for x in e2):
                    last = ("sup", None)
                    continue
            pieces.append(Piece(sol, free, g2, e2, n2, region, case.exact))
    return pieces, done, (None if pieces else (why or last or ("empty", None)))


# ----------------------------------------------------------------------------- Prüfen
def _jsonnum(z):
    z = complex(z)
    re = int(round(z.real)) if abs(z.real - round(z.real)) < 1e-12 else z.real
    if abs(z.imag) < 1e-12:
        return re
    return {"re": z.real, "im": z.imag}


def _subst_matrix(M, sub):
    A = M.subs(sub)
    out = []
    for i in range(A.rows):
        row = []
        for j in range(A.cols):
            v = sp.N(A[i, j], 30)
            if v.free_symbols or not v.is_number:
                return None
            c = complex(v)
            if c != c or abs(c) == float("inf"):
                return None
            row.append(_jsonnum(c))
        out.append(row)
    return out


def _check_goals(A, goals):
    from . import matprops as P
    states = {g: P.check(A, g).get("state") for g in goals}
    return all(s == "yes" for s in states.values()), states


def _samples(p, want=3):
    """Werte für die freien Variablen, die alle Bedingungen des Stücks erfüllen."""
    if not p.free:
        return [{}]
    base = [sp.Integer(v) if float(v).is_integer() else sp.Rational(repr(float(v))) for v in SEARCH_VALUES]
    out, tries, rng = [], 0, random.Random(7)

    def ok(s):
        for x in p.gt:
            if sp.N(x.subs(s)) <= 0:
                return False
        for x in p.ge:
            if sp.N(x.subs(s)) < -1e-12:
                return False
        return not any(abs(sp.N(x.subs(s))) < 1e-12 for x in p.ne)

    def tried():
        if p.region is not None and len(p.free) == 1:
            first = _pick(p.region)
            if first is not None:
                yield {p.free[0]: first}
        if len(base) ** len(p.free) <= 600:
            for vs in itertools.product(base, repeat=len(p.free)):
                yield dict(zip(p.free, vs))
        while True:
            yield {x: sp.Rational(rng.randint(-40, 40), rng.choice((1, 2, 4, 5))) for x in p.free}

    for s in tried():
        tries += 1
        if tries > 500:
            break
        try:
            if ok(s):
                out.append(s)
        except (TypeError, ValueError):
            continue
        if len(out) >= want:
            break
    return out


def _text(v):
    if isinstance(v, sp.Set):
        return _set_text(v)
    return str(v).replace("**", "^").replace("sqrt", "√").replace("oo", "∞")


def _set_text(S):
    if isinstance(S, sp.Union):
        return " ∪ ".join(_set_text(a) for a in S.args)
    if isinstance(S, sp.FiniteSet):
        return "{" + ", ".join(_text(x) for x in S) + "}"
    if isinstance(S, sp.Interval):
        return ("(" if S.left_open else "[") + f"{_text(S.start)}, {_text(S.end)}" + (")" if S.right_open else "]")
    return "ℝ" if S == sp.S.Reals else str(S)


def _describe(p, syms_rev, trig, cx=None, angle="rad"):
    values = {}
    trig_syms = {c: (k, "cos") for k, (c, s) in trig.items()}
    trig_syms.update({s: (k, "sin") for k, (c, s) in trig.items()})
    parts = {}
    for k, (a, b) in (cx or {}).items():
        parts[a] = parts[b] = k
        if a in p.values or b in p.values:
            v = sp.simplify(p.values.get(a, a) + sp.I * p.values.get(b, b))
            values[k] = {"text": _text(v).replace("I", "i"), "tex": sp.latex(v), "num": _numval(v)}
    for k, v in p.values.items():
        if k in trig_syms or k in parts:
            continue
        values[syms_rev.get(k, str(k))] = {"text": _text(v), "tex": sp.latex(v), "num": _numval(v)}
    for name, (c, s) in trig.items():
        if c in p.values and s in p.values and not p.values[c].free_symbols and not p.values[s].free_symbols:
            t = sp.atan2(p.values[s], p.values[c])
            if angle == "deg":
                t = sp.nsimplify(t * 180 / sp.pi)
                values[name] = {"text": f"{_text(t)}° + 360°·k", "tex": sp.latex(t) + r"^\circ + 360^\circ k", "num": _numval(t)}
            else:
                values[name] = {"text": f"{_text(t)} + 2πk", "tex": sp.latex(t) + r" + 2\pi k", "num": _numval(t)}
    conds = []
    if p.region is not None and p.free:
        x = syms_rev.get(p.free[0], str(p.free[0]))
        conds.append({"text": f"{x} ∈ {_text(p.region)}", "tex": f"{x} \\in {sp.latex(p.region)}"})
    else:
        for src, rel, tex in ((p.gt, ">", ">"), (p.ge, "≥", r"\ge")):
            for x in src:
                conds.append({"text": f"{_text(x)} {rel} 0", "tex": f"{sp.latex(x)} {tex} 0"})
    bases = []
    for x in p.ne:                                        # a²·b ≠ 0 heisst a ≠ 0 und b ≠ 0
        bases += [f for f, _ in sp.factor_list(sp.fraction(sp.together(x))[0])[1]]
    for x in dict.fromkeys(bases):
        conds.append({"text": f"{_text(x)} ≠ 0", "tex": f"{sp.latex(x)} \\ne 0"})
    free =[syms_rev.get(x, str(x)) for x in p.free if x not in trig_syms]
    free += [k for k, (c, s) in trig.items() if (c in p.free or s in p.free) and k not in values]
    return values, free, conds


def _numval(v):
    if v.free_symbols:
        return None
    try:
        z = complex(sp.N(v))
    except (TypeError, ValueError):
        return None
    return z.real if abs(z.imag) < 1e-12 else {"re": z.real, "im": z.imag}


# ----------------------------------------------------------------------------- Beispiele suchen
def _search(M, syms, goals, deadline, ints=False):
    """Probiert kleine Werte durch und prüft jede Matrix. Findet Beispiele, beweist aber nie Unmöglichkeit."""
    names = list(syms.values())
    if not names:
        return None
    rng = random.Random(11)
    base = [v for v in SEARCH_VALUES if not ints or float(v).is_integer()]

    def gen():
        if len(base) ** len(names) <= 3000:
            yield from itertools.product(base, repeat=len(names))
        while True:
            yield tuple(rng.choice(base) for _ in names)

    n = 0
    fast = sp.lambdify(names, M.tolist(), "math") if not M.has(sp.I) else None
    for vs in gen():
        n += 1
        if n > 4000 or time.time() > deadline:
            return None
        try:
            if fast:
                A = [[_jsonnum(x) for x in r] for r in fast(*vs)]
            else:
                A = _subst_matrix(M, dict(zip(names, map(sp.nsimplify, vs))))
        except (ZeroDivisionError, ValueError, OverflowError, TypeError):
            continue
        if A is None:
            continue
        ok, _ = _check_goals(A, goals)
        if ok:
            return dict(zip(names, vs)), A
    return None


# ----------------------------------------------------------------------------- Lösen
def _labels(goals):
    from . import matprops as P
    tab = {p["id"]: p for g in P.CATALOG for p in g["props"]}
    return {g: {"de": tab[g]["de"], "en": tab[g]["en"]} if g in tab else {"de": g, "en": g} for g in goals}


def _reason(why, goals):
    lab = _labels(goals)
    de, en = " und ".join(lab[g]["de"] for g in goals), " and ".join(lab[g]["en"] for g in goals)
    kind, arg = why if isinstance(why, tuple) else (why, None)
    txt = _text(arg) if arg is not None else ""
    tail = {
        "shape": ("Die Grösse der Matrix lässt das nicht zu.", "The size of the matrix does not allow it."),
        "contradiction": ("Die Bedingungen widersprechen sich schon in den festen Einträgen.",
                          "The conditions already contradict each other in the fixed entries."),
        "groebner": ("Die Gleichungen haben keine gemeinsame Lösung, auch nicht komplex (Gröbnerbasis {1}).",
                     "The equations have no common solution, not even a complex one (Gröbner basis {1})."),
        "sos": (f"Die Bedingung {txt} = 0 ist eine Summe von Quadraten plus Konstante und hat keine reelle Lösung.",
                f"The condition {txt} = 0 is a sum of squares plus a constant and has no real solution."),
        "noroot": (f"Das Polynom {txt} hat keine reelle Nullstelle.", f"The polynomial {txt} has no real root."),
        "sign": ("Die Vorzeichenbedingungen lassen sich mit den übrigen Gleichungen nicht erfüllen.",
                 "The sign conditions cannot be met together with the other equations."),
        "linear": ("Die linearen Ungleichungen widersprechen sich (Fourier-Motzkin).",
                   "The linear inequalities contradict each other (Fourier-Motzkin)."),
        "sup": ("Eine der Ungleichungen ist nirgends erfüllbar (ihr Maximum liegt nicht über null).",
                "One of the inequalities can never be met (its maximum is not above zero)."),
    }.get(kind, ("Keine der möglichen Lösungen hat die Eigenschaft.", "None of the candidate solutions has the property."))
    return _msg(f"{de}: {tail[0]}", f"{en}: {tail[1]}")


def _trig_vars(M, syms):
    """sin(t), cos(t) einer einzelnen Variable werden zu neuen Unbekannten mit c² + s² = 1."""
    trig = {}
    sub = {}
    for f in sorted(M.atoms(sp.sin, sp.cos), key=str):
        x = f.args[0]
        if not x.is_Symbol:
            return M, {}, False
        name = str(x)
        if name not in trig:
            trig[name] = (sp.Symbol(f"cos_{name}", real=True), sp.Symbol(f"sin_{name}", real=True))
        sub[f] = trig[name][0] if isinstance(f, sp.cos) else trig[name][1]
    return (M.xreplace(sub), trig, True) if trig else (M, {}, True)


def _is_polynomial(M, gens):
    return all(sp.together(x).as_numer_denom()[0].is_polynomial(*gens)
               and sp.together(x).as_numer_denom()[1].is_polynomial(*gens) for x in M)


def _complexify(M, syms):
    sub, names = {}, {}
    for k, s in syms.items():
        a, b = sp.Symbol(f"{k}_re", real=True), sp.Symbol(f"{k}_im", real=True)
        sub[s] = a + sp.I * b
        names[k] = (a, b)
    return M.xreplace(sub), names


def _finish(status, goals, syms, **kw):
    return {"status": status, "goals": goals, "vars": list(syms), "solutions": [], "reason": None, "notes": [],
            "complete": status in ("always", "solved", "impossible"), **kw}


def _goal_ids(goals):
    from . import matprops as P
    known = {p["id"] for g in P.CATALOG for p in g["props"]}
    if isinstance(goals, str):
        goals = [goals]
    goals = list(dict.fromkeys(goals or []))
    if not goals:
        raise MatSolveError("Keine Eigenschaft gewählt")
    bad = [g for g in goals if g not in known]
    if bad:
        raise MatSolveError("Unbekannte Eigenschaft: " + ", ".join(bad))
    return goals


def solve(cells, goals, domain="real", known=None, limit_s=LIMIT_S, search_only=False, keep=None, angle="rad") -> dict:
    """Bestimmt die Variablen der Matrix so, dass sie alle gewählten Eigenschaften hat.
    keep: Liste, die die geprüften Lösungsstücke aufnimmt (für die Gegenprobe in den Tests).
    angle: Winkelmass, in dem Lösungen für t in sin(t), cos(t) angegeben werden."""
    _need()
    goals = _goal_ids(goals)
    t0 = time.time()
    deadline = t0 + limit_s
    M0, syms0 = parse_cells(cells, known)
    if M0.rows != M0.cols:
        from . import matprops as P
        needs = {p["id"]: p.get("needs") for g in P.CATALOG for p in g["props"]}
        bad = [g for g in goals if needs.get(g) == "square"]
        if bad:
            return _finish("impossible", goals, syms0, reason=_reason(("shape", None), bad))
    if not syms0:
        A = _subst_matrix(M0, {})
        ok, states = _check_goals(A, goals)
        if ok:
            return _finish("always", goals, syms0,
                           reason=_msg("Die Matrix hat keine Variablen und besitzt die Eigenschaft bereits.",
                                       "The matrix has no variables and already has the property."),
                           matrix=A)
        unknown = [g for g, s in states.items() if s not in ("yes", "no", "na")]
        if unknown:
            return _finish("undetermined", goals, syms0,
                           reason=_msg("Die Prüfung konnte das bei dieser Grösse nicht entscheiden.",
                                       "The check could not decide this at this size."))
        return _finish("impossible", goals, syms0, matrix=A,
                       reason=_reason(("none", None), [g for g, s in states.items() if s != "yes"]))
    if max(M0.shape) > 8:
        raise MatSolveError("Nach Variablen wird bis zur Grösse 8×8 gelöst")
    M, syms, names_cx = M0, dict(syms0), None
    M, trig, trig_ok = _trig_vars(M, syms)
    if domain == "complex":
        M, names_cx = _complexify(M, syms)
    gens = []
    if names_cx:
        gens = [x for pair in names_cx.values() for x in pair]
    else:
        gens = [s for k, s in syms.items() if k not in trig]
    gens += [x for pair in trig.values() for x in pair]
    rev = {s: k for k, s in syms.items()}
    polynomial = trig_ok and _is_polynomial(M, gens)

    def fallback(reason_de, reason_en):
        hit = _search(M0, syms0, goals, min(deadline, time.time() + 8))
        if hit:
            vals, A = hit
            if angle == "deg":                               # gesucht wird im Bogenmass
                vals = {k: (float(v) * 180 / 3.141592653589793 if str(k) in trig else v) for k, v in vals.items()}
            return _finish("example", goals, syms0,
                           solutions=[{"values": {str(k): {"text": _text(v), "tex": sp.latex(sp.nsimplify(v)),
                                                           "num": float(v)} for k, v in vals.items()},
                                       "free": [], "conditions": [], "matrix": A, "verified": True}],
                           reason=_msg("Ein geprüftes Beispiel. " + reason_de, "A verified example. " + reason_en))
        return _finish("undetermined", goals, syms0,
                       reason=_msg("Weder Lösung noch Beweis gefunden. " + reason_de,
                                   "Found neither a solution nor a proof. " + reason_en))

    if search_only:
        return fallback("Die exakte Rechnung hat das Zeitlimit überschritten.", "The exact calculation hit the time limit.")
    if not polynomial:
        return fallback("Die Einträge sind nicht polynomial, deshalb gibt es hier keine vollständige Lösung.",
                        "The entries are not polynomial, so no complete solution is available here.")

    enc, missing = [], []
    for g in goals:
        c = _encode(M, g)
        if c is None:
            missing.append(g)
        elif not c:
            return _finish("impossible", goals, syms0,
                           reason=_reason(("shape", None), [g]))
        else:
            enc.append(c)
    if missing:
        lab = _labels(missing)
        return fallback(f"Für {', '.join(v['de'] for v in lab.values())} gibt es keine algebraische Übersetzung.",
                        f"There is no algebraic translation for {', '.join(v['en'] for v in lab.values())}.")

    cases = []
    for combo in itertools.product(*enc):
        c = Case()
        for x in combo:
            c = c & x
        cases += _expand_abs(c)[0]
        if len(cases) > MAX_CASES:
            return fallback("Zu viele Fallunterscheidungen.", "Too many case distinctions.")

    solutions, seen, all_done, rejected, last = [], set(), True, False, None
    for case in cases:
        try:
            pieces, done, why = _solve_case(case, gens, trig)
        except MatSolveError:
            pieces, done, why = [], False, None
        all_done = all_done and done
        last = last or why
        for p in pieces:
            full = {}
            for s in _samples(p):
                full = {**s, **{k: v.subs(s) for k, v in p.values.items()}}
                rest = [x for x in gens if x not in full]
                full.update({x: sp.Integer(1) for x in rest if not any(x in pair for pair in trig.values())})
                for c_, s_ in trig.values():
                    if c_ not in full and s_ not in full:
                        full[c_], full[s_] = sp.Rational(3, 5), sp.Rational(4, 5)
                    elif c_ not in full:
                        full[c_] = sp.sqrt(1 - full[s_] ** 2)
                    elif s_ not in full:
                        full[s_] = sp.sqrt(1 - full[c_] ** 2)
                A = _subst_matrix(M, full)
                if A is None:
                    full = {}
                    continue
                ok, _ = _check_goals(A, goals)
                if ok:
                    break
                full = {}
            if not full and p.free == [] and not p.values:
                full = {x: sp.Integer(1) for x in gens}
            if not full:
                rejected = rejected or bool(p.free)
                if case.exact and p.free:
                    all_done = False
                continue
            A = _subst_matrix(M, full)
            if A is None:
                continue
            ok, _ = _check_goals(A, goals)
            if not ok:
                if p.free:
                    rejected = True
                continue
            values, free, conds = _describe(p, rev, trig, names_cx, angle)
            key = json.dumps([values, free, conds], sort_keys=True, default=str)
            if key in seen:
                continue
            seen.add(key)
            if keep is not None:
                keep.append(p)
            example ={rev.get(k, str(k)): _numval(v) for k, v in full.items() if k in rev}
            solutions.append({"values": values, "free": free, "conditions": conds, "example": example,
                              "matrix": A, "verified": True, "exact_case": p.exact})
        if time.time() > deadline:
            all_done = False
            break

    if solutions:
        if len(solutions) == 1 and not solutions[0]["values"] and not solutions[0]["conditions"] \
                and all(c.exact for c in cases):
            r = _finish("always", goals, syms0, solutions=solutions,
                        reason=_msg("Die Eigenschaft gilt für alle Werte der Variablen.",
                                    "The property holds for all values of the variables."))
            return r
        complete = all_done and not rejected and all(s.get("exact_case") for s in solutions)
        r = _finish("solved" if complete else "example", goals, syms0, solutions=solutions[:24])
        r["complete"] = complete
        if len(solutions) > 24:
            r["notes"].append(_msg(f"{len(solutions)} Lösungen, die ersten 24 sind gezeigt.",
                                   f"{len(solutions)} solutions, showing the first 24."))
        if not complete:
            r["notes"].append(_msg("Die gezeigten Lösungen sind geprüft, es kann weitere geben.",
                                   "The solutions shown are verified, there may be others."))
        return r

    if all_done and not rejected and all(c.exact for c in cases):
        r = _finish("impossible", goals, syms0, reason=_reason(last or ("none", None), goals))
        if len(goals) > 1:
            r["alone"] = _alone(cells, goals, domain, known, deadline)
            if all(v in ("always", "solved", "example") for v in r["alone"].values()):
                r["reason"] = _msg("Jede Eigenschaft ist einzeln erreichbar, aber nicht alle zugleich.",
                                   "Each property can be reached alone, but not all at once.")
        return r
    if all_done and not rejected:                               # Notwendige Bedingungen, alle Kandidaten geprüft
        r = _finish("impossible", goals, syms0, reason=_reason(last or ("none", None), goals))
        return r
    return fallback("Die Rechnung konnte die Frage nicht vollständig entscheiden.",
                    "The calculation could not fully decide the question.")


def _alone(cells, goals, domain, known, deadline):
    out = {}
    for g in goals:
        left = deadline - time.time()
        if left <= 1:
            out[g] = "undetermined"
            continue
        out[g] = solve(cells, [g], domain, known, limit_s=left)["status"]
    return out


def solve_guarded(payload: dict, timeout: float = LIMIT_S + 6) -> dict:
    """Rechnet in einem eigenen Prozess, damit eine festgefahrene Gröbnerbasis den Server nicht blockiert."""
    sdk = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = dict(os.environ)
    env["PYTHONPATH"] = sdk + os.pathsep + env.get("PYTHONPATH", "")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0

    def run(data, wait):
        p = subprocess.run([sys.executable, "-m", "labcalc.matsolve"], input=json.dumps(data), capture_output=True,
                           text=True, encoding="utf-8", timeout=wait, env=env, cwd=sdk, creationflags=flags)
        if p.returncode:
            raise MatSolveError((p.stderr or "Rechnung abgebrochen").strip().splitlines()[-1][:300])
        return json.loads(p.stdout)

    try:
        out = run(payload, timeout)
    except subprocess.TimeoutExpired:
        try:
            out = run({**payload, "search_only": True}, 14)
        except subprocess.TimeoutExpired:
            out = {"status": "undetermined", "goals": payload.get("goals"), "vars": [], "solutions": [],
                   "complete": False, "notes": [],
                   "reason": _msg("Die Rechnung hat das Zeitlimit überschritten, nichts wurde entschieden.",
                                  "The calculation hit the time limit, nothing was decided.")}
    if "error" in out:
        raise MatSolveError(out["error"])
    return out


def _main():
    data = json.loads(sys.stdin.read())
    try:
        out = solve(data["cells"], data["goals"], data.get("domain", "real"), data.get("known"),
                    float(data.get("limit_s", LIMIT_S)), bool(data.get("search_only")),
                    angle="deg" if data.get("angle") == "deg" else "rad")
    except E.CalcError as e:
        out = {"error": str(e)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    _main()
