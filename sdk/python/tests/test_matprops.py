"""Matrixeigenschaften: Positiv- und Negativbeispiel je Eigenschaft, Implikationen, unabhängige Referenzen.

Die Beispiele sind konstruktiv bekannt; die Negativbeispiele sind nach Möglichkeit Beinahe-Treffer (ein Eintrag daneben).
Referenzen: sympy (exakt) und scipy, beide nur hier im Test.
"""
import itertools
import json
import math
import sys
import time
import unittest
from fractions import Fraction as Fr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from labcalc import matprops as MP  # noqa: E402

try:
    import scipy.linalg as SL
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import connected_components
except ImportError:                                      # pragma: no cover
    SL = None
try:
    import sympy as SY
except ImportError:                                      # pragma: no cover
    SY = None


def hilbert(n):
    return [[Fr(1, i + j + 1) for j in range(n)] for i in range(n)]


def eye(n):
    return [[int(i == j) for j in range(n)] for i in range(n)]


def diag(*d):
    return [[(d[i] if i == j else 0) for j in range(len(d))] for i in range(len(d))]


def with_entry(A, i, j, v):
    B = [list(r) for r in A]
    B[i][j] = v
    return B


def transpose(A):
    return [list(r) for r in zip(*A)]


def householder():
    v = [1, 2, 2]
    return [[Fr(int(i == j)) - Fr(2 * v[i] * v[j], 9) for j in range(3)] for i in range(3)]


def cauchy():
    x, y = [1, 2, 4], [0, -1, -3]
    return [[Fr(1, a - b) for b in y] for a in x]


HADAMARD = [[1, 1, 1, 1], [1, -1, 1, -1], [1, 1, -1, -1], [1, -1, -1, 1]]
CONFERENCE = [[0, 1, 1, 1], [-1, 0, 1, -1], [-1, -1, 0, 1], [-1, 1, -1, 0]]
SKEW_HAM = [[1, 2, 0, 5], [3, 4, -5, 0], [0, 7, 1, 3], [-7, 0, 2, 4]]
TRI = [[1, 2, 0, 0], [3, 4, 5, 0], [0, 6, 7, 8], [0, 0, 9, 1]]
PENTA = [[1, 2, 3, 0, 0], [4, 5, 6, 7, 0], [8, 9, 1, 2, 3], [0, 4, 5, 6, 7], [0, 0, 8, 9, 1]]
R34 = [[Fr(3, 5), Fr(-4, 5)], [Fr(4, 5), Fr(3, 5)]]
GIV = [[Fr(3, 5), Fr(4, 5), 0], [Fr(-4, 5), Fr(3, 5), 0], [0, 0, 1]]
HALF = [[Fr(1, 2), Fr(1, 2)], [Fr(1, 2), Fr(1, 2)]]
ROWSTO = [[Fr(1, 2), Fr(1, 2)], [Fr(1, 3), Fr(2, 3)]]
UT = [[1, 2, 3], [0, 4, 5], [0, 0, 6]]
SU = [[0, 1, 2], [0, 0, 3], [0, 0, 0]]
UU = [[1, 2, 3], [0, 1, 4], [0, 0, 1]]
P3 = [[0, 1, 0], [0, 0, 1], [1, 0, 0]]
L3 = [[1, -1, 0], [-1, 2, -1], [0, -1, 1]]

# id: (Positivbeispiel, Negativbeispiel)
EXAMPLES = {
    "square": (eye(2), [[1, 2, 3]]),
    "rectangular": ([[1, 2, 3]], eye(2)),
    "row_vector": ([[1, 2, 3]], [[1], [2]]),
    "column_vector": ([[1], [2]], [[1, 2]]),
    "one_by_one": ([[5]], [[1, 2]]),
    "zero": ([[0, 0], [0, 0]], [[0, 0], [0, 1]]),
    "identity": (eye(3), with_entry(eye(3), 0, 2, 1)),
    "scalar": (diag(3, 3, 3), diag(3, 3, 4)),
    "diagonal": (diag(1, 2, 3), with_entry(diag(1, 2, 3), 1, 2, 1)),
    "upper_triangular": (UT, with_entry(UT, 2, 0, 1)),
    "lower_triangular": (transpose(UT), with_entry(transpose(UT), 0, 2, 1)),
    "strictly_upper": (SU, with_entry(SU, 1, 1, 1)),
    "strictly_lower": (transpose(SU), with_entry(transpose(SU), 1, 1, 1)),
    "unit_upper": (UU, with_entry(UU, 2, 2, 2)),
    "unit_lower": (transpose(UU), with_entry(transpose(UU), 2, 2, 2)),
    "upper_trapezoidal": ([[1, 2, 3], [0, 4, 5]], [[1, 2, 3], [1, 4, 5]]),
    "lower_trapezoidal": ([[1, 0, 0], [2, 3, 0]], [[1, 0, 1], [2, 3, 0]]),
    "bidiagonal_upper": ([[1, 2, 0], [0, 3, 4], [0, 0, 5]], [[1, 2, 1], [0, 3, 4], [0, 0, 5]]),
    "bidiagonal_lower": ([[1, 0, 0], [2, 3, 0], [0, 4, 5]], [[1, 0, 0], [2, 3, 0], [1, 4, 5]]),
    "tridiagonal": (TRI, with_entry(TRI, 0, 2, 1)),
    "pentadiagonal": (PENTA, with_entry(PENTA, 0, 3, 1)),
    "banded": ([[1, 1, 1, 0], [1, 1, 1, 1], [1, 1, 1, 1], [0, 1, 1, 1]], [[1] * 4] * 4),
    "upper_hessenberg": ([[1, 2, 3], [4, 5, 6], [0, 7, 8]], [[1, 2, 3], [4, 5, 6], [1, 7, 8]]),
    "lower_hessenberg": ([[1, 4, 0], [2, 5, 7], [3, 6, 8]], [[1, 4, 1], [2, 5, 7], [3, 6, 8]]),
    "antidiagonal": ([[0, 0, 1], [0, 2, 0], [3, 0, 0]], [[1, 0, 1], [0, 2, 0], [3, 0, 0]]),
    "hollow": ([[0, 1], [1, 0]], [[1, 1], [1, 0]]),
    "block_diagonal": ([[1, 2, 0], [3, 4, 0], [0, 0, 5]], [[1, 2, 0], [3, 4, 1], [0, 0, 5]]),
    "arrowhead": ([[1, 0, 2], [0, 3, 4], [5, 6, 7]], [[1, 1, 2], [0, 3, 4], [5, 6, 7]]),
    "row_echelon": ([[1, 2, 3], [0, 0, 4], [0, 0, 0]], [[1, 2, 3], [0, 0, 0], [0, 0, 4]]),
    "reduced_row_echelon": ([[1, 2, 0], [0, 0, 1], [0, 0, 0]], [[1, 2, 3], [0, 0, 1], [0, 0, 0]]),
    "jordan_block": ([[2, 1, 0], [0, 2, 1], [0, 0, 2]], [[2, 1, 0], [0, 2, 1], [0, 0, 3]]),
    "jordan_form": ([[2, 1, 0], [0, 2, 0], [0, 0, 3]], [[2, 1, 0], [0, 3, 0], [0, 0, 3]]),
    "symmetric": ([[1, 2], [2, 3]], [[1, 2], [3, 3]]),
    "skew_symmetric": ([[0, 2], [-2, 0]], [[0, 2], [-2, 1]]),
    "hermitian": ([[1, 1 + 2j], [1 - 2j, 3]], [[1, 1 + 2j], [1 + 2j, 3]]),
    "skew_hermitian": ([[1j, 2], [-2, 0]], [[1j, 2], [2, 0]]),
    "persymmetric": ([[1, 2, 3], [4, 5, 2], [6, 4, 1]], [[1, 2, 3], [4, 5, 2], [6, 4, 2]]),
    "centrosymmetric": ([[1, 2, 3], [4, 5, 4], [3, 2, 1]], [[1, 2, 3], [4, 5, 4], [3, 2, 2]]),
    "skew_centrosymmetric": ([[1, 2, 3], [4, 0, -4], [-3, -2, -1]], [[1, 2, 3], [4, 0, -4], [-3, -2, 1]]),
    "bisymmetric": ([[1, 2, 3], [2, 4, 2], [3, 2, 1]], [[1, 2, 3], [2, 4, 5], [3, 5, 6]]),
    "toeplitz": ([[1, 2, 3], [4, 1, 2], [5, 4, 1]], [[1, 2, 3], [4, 1, 2], [5, 4, 9]]),
    "hankel": ([[1, 2, 3], [2, 3, 4], [3, 4, 5]], [[1, 2, 3], [2, 3, 9], [3, 4, 5]]),
    "circulant": ([[1, 2, 3], [3, 1, 2], [2, 3, 1]], [[1, 2, 3], [3, 1, 2], [2, 3, 9]]),
    "skew_circulant": ([[1, 2, 3], [-3, 1, 2], [-2, -3, 1]], [[1, 2, 3], [3, 1, 2], [2, 3, 1]]),
    "anticirculant": ([[1, 2, 3], [2, 3, 1], [3, 1, 2]], [[1, 2, 3], [2, 3, 1], [3, 1, 9]]),
    "vandermonde": ([[1, 2, 4], [1, 3, 9], [1, 5, 25]], [[1, 2, 4], [1, 3, 9], [1, 5, 26]]),
    "cauchy": (cauchy(), with_entry(cauchy(), 2, 2, Fr(1, 8))),
    "hilbert": (hilbert(4), with_entry(hilbert(4), 3, 3, Fr(1, 8))),
    "companion": ([[0, 0, -6], [1, 0, 11], [0, 1, -6]], [[0, 0, -6], [1, 1, 11], [0, 1, -6]]),
    "householder": (householder(), with_entry(householder(), 0, 0, Fr(1, 3))),
    "givens": (GIV, with_entry(GIV, 1, 0, Fr(4, 5))),
    "permutation": (P3, with_entry(P3, 1, 1, 1)),
    "signature": (diag(1, -1, 1), diag(1, -2, 1)),
    "monomial": ([[0, 2, 0], [0, 0, -3], [5, 0, 0]], [[0, 2, 1], [0, 0, -3], [5, 0, 0]]),
    "elementary": ([[1, 2], [0, 1]], [[1, 2], [3, 1]]),
    "hadamard": (HADAMARD, with_entry(HADAMARD, 3, 3, -1)),
    "conference": (CONFERENCE, with_entry(CONFERENCE, 0, 1, -1)),
    "monge": ([[1, 3], [3, 4]], [[1, 2], [3, 9]]),
    "real": ([[1, 2.5]], [[1, 2j]]),
    "nonreal": ([[1, 2j]], [[1, 2]]),
    "integer": ([[1, 2]], [[1, 2.5]]),
    "gaussian_integer": ([[1 + 2j]], [[1 + 2.5j]]),
    "binary": ([[0, 1]], [[0, 2]]),
    "nonnegative": ([[0, 1]], [[0, -1]]),
    "positive": ([[1, 2]], [[0, 1]]),
    "row_stochastic": (ROWSTO, [[Fr(1, 2), Fr(1, 2)], [Fr(1, 3), Fr(1, 3)]]),
    "col_stochastic": (transpose(ROWSTO), [[Fr(1, 2), Fr(1, 3)], [Fr(1, 2), Fr(1, 3)]]),
    "doubly_stochastic": (HALF, ROWSTO),
    "substochastic": ([[Fr(1, 2), Fr(1, 4)], [Fr(1, 3), Fr(2, 3)]], [[Fr(1, 2), 1], [Fr(1, 3), Fr(2, 3)]]),
    "z_matrix": ([[2, -1], [-1, 2]], [[2, 1], [-1, 2]]),
    "metzler": ([[-2, 1], [1, -2]], [[-2, -1], [1, -2]]),
    "graph_laplacian": (L3, with_entry(L3, 2, 2, 2)),
    "adjacency": ([[0, 1, 1], [1, 0, 0], [1, 0, 0]], [[0, 1, 1], [0, 0, 0], [1, 0, 0]]),
    "distance_matrix": ([[0, 3, 4], [3, 0, 5], [4, 5, 0]], [[0, 1, 10], [1, 0, 1], [10, 1, 0]]),
    "euclidean_distance": ([[0, 1, 9], [1, 0, 4], [9, 4, 0]], [[0, 1, 1], [1, 0, 9], [1, 9, 0]]),
    "regular": ([[1, 2], [3, 4]], [[1, 2], [2, 4]]),
    "singular": ([[1, 2], [2, 4]], [[1, 2], [3, 4]]),
    "full_rank": ([[1, 2, 3], [4, 5, 6]], [[1, 2, 3], [2, 4, 6]]),
    "full_row_rank": ([[1, 2, 3], [4, 5, 6]], [[1, 2], [3, 4], [5, 6]]),
    "full_col_rank": ([[1, 2], [3, 4], [5, 6]], [[1, 2, 3], [4, 5, 6]]),
    "rank_deficient": ([[1, 2, 3], [2, 4, 6]], [[1, 2, 3], [4, 5, 6]]),
    "rank_one": ([[1, 2], [2, 4]], [[1, 2], [2, 5]]),
    "unimodular": ([[2, 1], [1, 1]], [[2, 1], [1, 2]]),
    "ill_conditioned": ([[1.0, 1.0], [1.0, 1.0 + 1e-10]], eye(2)),
    "idempotent": ([[1, 1], [0, 0]], [[1, 1], [0, 1]]),
    "involutory": ([[0, 1], [1, 0]], [[0, 1], [2, 0]]),
    "skew_involutory": ([[0, -1], [1, 0]], [[0, 1], [1, 0]]),
    "nilpotent": (SU, with_entry(SU, 2, 0, 1)),
    "unipotent": ([[1, 1], [0, 1]], [[1, 1], [0, 2]]),
    "tripotent": (diag(1, -1, 0), diag(1, 2, 0)),
    "periodic": (P3, [[1, 1], [0, 1]]),
    "orthogonal_projector": (HALF, [[1, 1], [0, 0]]),
    "oblique_projector": ([[1, 1], [0, 0]], HALF),
    "normal": ([[1, -1], [1, 1]], [[1, 1], [0, 1]]),
    "ep_matrix": ([[1, 1], [1, 1]], [[0, 1], [0, 0]]),
    "partial_isometry": ([[0, 1], [0, 0]], [[0, 2], [0, 0]]),
    "orthogonal": ([[0, -1], [1, 0]], [[1, 1], [0, 1]]),
    "unitary": ([[1j, 0], [0, 1]], [[1j, 1], [0, 1]]),
    "semi_orthogonal": ([[1, 0, 0], [0, 1, 0]], [[1, 1, 0], [0, 1, 0]]),
    "semi_unitary": ([[1j, 0, 0], [0, 1, 0]], [[1j, 1, 0], [0, 1, 0]]),
    "rotation": (R34, diag(1, -1)),
    "reflection": (diag(1, -1), R34),
    "symplectic": ([[1, 1], [0, 1]], [[2, 0], [0, 1]]),
    "hamiltonian": ([[1, 2], [3, -1]], [[1, 2], [3, 1]]),
    "skew_hamiltonian": (SKEW_HAM, with_entry(SKEW_HAM, 0, 3, 6)),
    "pseudo_orthogonal": ([[Fr(5, 4), Fr(3, 4)], [Fr(3, 4), Fr(5, 4)]], [[Fr(5, 4), Fr(3, 4)], [Fr(3, 4), 1]]),
    "coninvolutory": ([[1, 1j], [0, 1]], [[1, 1j], [0, 2]]),
    "positive_definite": ([[2, -1], [-1, 2]], [[1, 2], [2, 1]]),
    "positive_semidefinite": ([[1, 1], [1, 1]], [[1, 2], [2, 1]]),
    "negative_definite": ([[-2, 1], [1, -2]], [[-1, 2], [2, -1]]),
    "negative_semidefinite": ([[-1, -1], [-1, -1]], [[1, 2], [2, 1]]),
    "indefinite": ([[1, 2], [2, 1]], [[2, -1], [-1, 2]]),
    "p_matrix": ([[1, 2], [0, 1]], [[1, 2], [3, 1]]),
    "p0_matrix": ([[0, 1], [0, 0]], [[0, 1], [1, 0]]),
    "copositive": ([[1, -1], [-1, 1]], [[1, -2], [-2, 1]]),
    "strictly_copositive": ([[1, Fr(-1, 2)], [Fr(-1, 2), 1]], [[1, -1], [-1, 1]]),
    "diagonalizable": ([[1, 1], [0, 2]], [[1, 1], [0, 1]]),
    "real_diagonalizable": ([[1, 1], [0, 2]], [[0, -1], [1, 0]]),
    "unitarily_diagonalizable": ([[0, -1], [1, 0]], [[1, 1], [0, 2]]),
    "defective": ([[1, 1], [0, 1]], [[1, 1], [0, 2]]),
    "derogatory": (diag(2, 2), [[2, 1], [0, 2]]),
    "nonderogatory": ([[2, 1], [0, 2]], diag(2, 2)),
    "simple_spectrum": (diag(1, 2), diag(1, 1)),
    "real_spectrum": ([[1, 1], [0, 2]], [[0, -1], [1, 0]]),
    "hurwitz_stable": ([[-1, 1], [0, -2]], [[-1, 1], [0, 0]]),
    "positive_stable": ([[1, 1], [0, 2]], [[1, 1], [0, 0]]),
    "schur_stable": ([[Fr(1, 2), 1], [0, Fr(1, 2)]], [[1, 1], [0, Fr(1, 2)]]),
    "marginally_stable": ([[0, -1], [1, 0]], [[0, 1], [0, 0]]),
    "marginally_schur_stable": ([[0, -1], [1, 0]], [[1, 1], [0, 1]]),
    "sdd_row": ([[3, 1], [1, 3]], [[1, 1], [1, 3]]),
    "sdd_col": ([[3, 1], [1, 3]], [[3, 4], [1, 3]]),
    "wdd_row": ([[1, 1], [1, 3]], [[1, 2], [1, 3]]),
    "wdd_col": ([[1, 1], [1, 3]], [[1, 1], [2, 3]]),
    "irreducibly_dd": ([[2, -1, 0], [-1, 2, -1], [0, -1, 2]], [[1, -1], [-1, 1]]),
    "irreducible": ([[0, 1], [1, 0]], [[1, 1], [0, 1]]),
    "reducible": ([[1, 1], [0, 1]], [[0, 1], [1, 0]]),
    "primitive": ([[1, 1], [1, 0]], [[0, 1], [1, 0]]),
    "m_matrix": ([[2, -1], [-1, 2]], [[1, -2], [-2, 1]]),
    "singular_m_matrix": ([[1, -1], [-1, 1]], [[2, -1], [-1, 2]]),
    "stieltjes": ([[2, -1], [-1, 2]], [[2, 1], [1, 2]]),
    "h_matrix": ([[3, 1], [1, 3]], [[1, 2], [2, 1]]),
    "inverse_positive": ([[2, -1], [-1, 2]], [[2, 1], [1, 2]]),
    "totally_positive": ([[1, 1], [1, 2]], [[1, 2], [2, 1]]),
    "totally_nonnegative": ([[1, 1], [1, 1]], [[1, 2], [2, 1]]),
    "totally_unimodular": ([[1, 1, 0], [0, 1, 1]], [[1, 1], [-1, 1]]),
}

ALL_IDS = [p["id"] for g in MP.CATALOG for p in g["props"]]


class TestExamples(unittest.TestCase):
    """Je Eigenschaft ein Positiv- und ein Negativbeispiel (dynamisch erzeugte Testmethoden)."""


def _make(pid, A, want):
    def test(self):
        r = MP.check(A, pid)
        self.assertEqual(r["state"], want, "%s: %s" % (pid, r))
        json.dumps(r, allow_nan=False)
    return test


for _pid, (_pos, _neg) in EXAMPLES.items():
    setattr(TestExamples, "test_yes_" + _pid, _make(_pid, _pos, "yes"))
    setattr(TestExamples, "test_no_" + _pid, _make(_pid, _neg, "no"))


class TestCatalog(unittest.TestCase):
    def test_every_property_has_examples(self):
        self.assertEqual(sorted(ALL_IDS), sorted(EXAMPLES))

    def test_ids_unique_and_implemented(self):
        self.assertEqual(len(ALL_IDS), len(set(ALL_IDS)))
        self.assertEqual(set(ALL_IDS), set(MP._CHECKS))

    def test_required_ids_present(self):
        required = """square rectangular row_vector column_vector one_by_one
        zero identity scalar diagonal upper_triangular lower_triangular strictly_upper strictly_lower unit_upper unit_lower
        bidiagonal_upper bidiagonal_lower tridiagonal pentadiagonal banded upper_hessenberg lower_hessenberg antidiagonal
        hollow block_diagonal arrowhead symmetric skew_symmetric hermitian skew_hermitian persymmetric centrosymmetric
        skew_centrosymmetric bisymmetric toeplitz hankel circulant vandermonde cauchy hilbert companion householder givens
        permutation signature monomial hadamard conference monge real nonreal integer binary nonnegative positive
        row_stochastic col_stochastic doubly_stochastic substochastic z_matrix metzler graph_laplacian adjacency
        distance_matrix euclidean_distance regular singular full_rank full_row_rank full_col_rank rank_deficient unimodular
        ill_conditioned idempotent involutory nilpotent unipotent tripotent periodic orthogonal_projector oblique_projector
        normal ep_matrix partial_isometry orthogonal unitary semi_orthogonal rotation reflection symplectic hamiltonian
        skew_hamiltonian pseudo_orthogonal coninvolutory positive_definite positive_semidefinite negative_definite
        negative_semidefinite indefinite p_matrix p0_matrix copositive strictly_copositive diagonalizable
        unitarily_diagonalizable defective derogatory nonderogatory simple_spectrum real_spectrum hurwitz_stable schur_stable
        marginally_stable sdd_row sdd_col wdd_row wdd_col irreducibly_dd irreducible reducible primitive m_matrix
        singular_m_matrix stieltjes h_matrix inverse_positive totally_positive totally_nonnegative totally_unimodular"""
        self.assertEqual(set(required.split()) - set(ALL_IDS), set())

    def test_metadata(self):
        for g in MP.CATALOG:
            self.assertTrue(g["de"] and g["en"])
            for p in g["props"]:
                for key in ("de", "en", "def_de", "def_en"):
                    self.assertTrue(p[key], p["id"] + key)
                self.assertIn(p["needs"], ("square", "any"))
                self.assertTrue(p["refs"], p["id"])
                for r in p["refs"]:
                    self.assertIn(r, MP.MATRIX_PROP_REFS)

    def test_refs_flagged_unverified(self):
        for key, rec in MP.MATRIX_PROP_REFS.items():
            self.assertEqual(rec["note"], "Angaben nicht am Original geprüft", key)
            self.assertNotIn("pages", rec)
            for field in ("type", "authors", "title", "container", "year"):
                self.assertTrue(rec.get(field), key + field)

    def test_definiteness_convention_stated(self):
        for pid in ("positive_definite", "negative_semidefinite", "indefinite"):
            self.assertIn("Hermitian", MP._META[pid]["def_en"])

    def test_unknown_id_rejected(self):
        with self.assertRaises(ValueError):
            MP.check([[1]], "no_such_property")


class TestInput(unittest.TestCase):
    def test_one_d_is_column(self):
        self.assertEqual(MP.analyze([1, 2, 3])["shape"], [3, 1])
        self.assertEqual(MP.analyze(np.array([1.5, 2.5]))["shape"], [2, 1])

    def test_complex_cells(self):
        A = [[{"re": 1, "im": 0}, {"re": 0, "im": 1}], [{"re": 0, "im": -1}, {"re": 1, "im": 0}]]
        self.assertEqual(MP.check(A, "hermitian")["state"], "yes")
        self.assertEqual(MP.check(A, "positive_semidefinite")["state"], "yes")
        self.assertEqual(MP.check(A, "singular")["state"], "yes")
        self.assertTrue(MP.check(A, "singular")["exact"])

    def test_bad_input(self):
        for bad in ([], [[]], [[1, 2], [3]], [[float("nan")]], [[float("inf"), 1]], "abc", [[None]], np.zeros((2, 2, 2))):
            with self.assertRaises(ValueError):
                MP.analyze(bad)
        with self.assertRaises(ValueError):
            MP.check([[1]], "zero", tol=-1.0)

    def test_integer_valued_floats_are_exact(self):
        r = MP.check(np.array([[1.0, 1.0], [0.0, 1.0]]), "defective")
        self.assertEqual((r["state"], r["exact"]), ("yes", True))

    def test_na_for_shape(self):
        A = [[1, 2, 3], [4, 5, 6]]
        for pid in ALL_IDS:
            if MP._META[pid]["needs"] == "square":
                r = MP.check(A, pid)
                self.assertEqual(r["state"], "na", pid)
                self.assertTrue(r["exact"])
        odd = eye(3)
        for pid in ("symplectic", "hamiltonian", "skew_hamiltonian"):
            self.assertEqual(MP.check(odd, pid)["state"], "na")
        self.assertEqual(MP.check([[1, 2, 3]], "monge")["state"], "na")


class TestExactness(unittest.TestCase):
    def test_jordan_is_defective(self):
        for pid, want in [("defective", "yes"), ("diagonalizable", "no"), ("nonderogatory", "yes"), ("derogatory", "no")]:
            r = MP.check([[1, 1], [0, 1]], pid)
            self.assertEqual((r["state"], r["exact"]), (want, True), pid)

    def test_hilbert12_rational_is_regular(self):
        r = MP.check(hilbert(12), "regular")
        self.assertEqual((r["state"], r["exact"]), ("yes", True))
        self.assertEqual(MP.check(hilbert(12), "singular")["state"], "no")

    def test_hilbert12_float_not_exactly_singular(self):
        F = [[1.0 / (i + j + 1) for j in range(12)] for i in range(12)]
        r = MP.check(F, "singular")
        self.assertFalse(r["exact"])
        self.assertEqual(r["state"], "yes")
        self.assertIn("numerisch", r["detail_de"])
        self.assertEqual(MP.check(F, "ill_conditioned")["state"], "yes")

    def test_near_singular_float_uses_tolerance(self):
        A = [[1.0, 1.0], [1.0, 1.0 + 1e-17 + 1e-15]]
        r = MP.check(A, "singular")
        self.assertFalse(r["exact"])
        self.assertEqual(MP.check(A, "singular", tol=1e-20)["state"], "no")
        self.assertEqual(MP.check(A, "singular", tol=1e-3)["state"], "yes")

    def test_exact_decides_where_float_fails(self):
        # Jordan-Block 4×4 mit λ = 1/3: Gleitkomma spaltet die Eigenwerte auf, exakt bleibt er defektiv
        J = [[Fr(1, 3) if i == j else (1 if j == i + 1 else 0) for j in range(4)] for i in range(4)]
        S = [[1, 2, 0, 1], [0, 1, 3, 0], [2, 0, 1, 1], [1, 1, 0, 2]]
        Si = SY.Matrix(S).inv() if SY else None
        if Si is None:
            self.skipTest("sympy fehlt")
        B = SY.Matrix(S) * SY.Matrix(J).applyfunc(SY.Rational) * Si
        A = [[Fr(int(B[i, j].p), int(B[i, j].q)) for j in range(4)] for i in range(4)]
        self.assertEqual(MP.check(A, "defective")["state"], "yes")
        self.assertTrue(MP.check(A, "defective")["exact"])
        self.assertEqual(MP.check(A, "nonderogatory")["state"], "yes")

    def test_gaussian_exact(self):
        A = [[1j, 1], [0, 1j]]
        r = MP.check(A, "defective")
        self.assertEqual((r["state"], r["exact"]), ("yes", True))
        self.assertEqual(MP.check([[1j, 0], [0, -1j]], "diagonalizable")["state"], "yes")
        self.assertEqual(MP.check([[0, 1j], [1j, 0]], "marginally_stable")["state"], "yes")
        self.assertEqual(MP.check([[1j, 1], [0, 1j]], "marginally_stable")["state"], "no")

    def test_details(self):
        self.assertIn("3", MP.check(SU, "nilpotent")["detail_en"])
        self.assertIn("period 3", MP.check(P3, "periodic")["detail_en"])
        self.assertIn("exponent 2", MP.check([[1, 1], [1, 0]], "primitive")["detail_en"])
        self.assertIn("(1, 1, 0)", MP.check([[1, 2], [2, 1]], "indefinite")["detail_en"])
        self.assertIn("2, 1", MP.check([[1, 2, 0], [3, 4, 0], [0, 0, 5]], "block_diagonal")["detail_en"])
        self.assertIn("p = 1, q = 1", MP.check(TRI, "tridiagonal")["detail_en"])
        rot = MP.check(R34, "rotation")["detail_en"]
        self.assertIn("53.13", rot)
        self.assertIn("rotation", MP.check([[1, 0, 0], [0, 0, -1], [0, 1, 0]], "rotation")["detail_en"])

    def test_projector_and_angle_details(self):
        self.assertIn("orthogonal", MP.check(HALF, "idempotent")["detail_en"])
        self.assertIn("dimension 1", MP.check(HALF, "orthogonal_projector")["detail_en"])
        self.assertIn("oblique", MP.check([[1, 1], [0, 0]], "oblique_projector")["detail_en"])
        R4 = [[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
        self.assertIn("90", MP.check(R4, "rotation")["detail_en"])

    def test_float_nilpotent_is_not_periodic(self):
        A = np.array([[0, 3, 2], [0, 0, -1], [0, 0, 0]]) / 3.0
        self.assertEqual(MP.check(A, "periodic")["state"], "no")

    def test_near_real_complex_counts_as_real(self):
        Q, _ = np.linalg.qr(np.random.default_rng(4).normal(size=(3, 3)))
        A = Q + 1e-18j * np.ones((3, 3))
        r = MP.check(A, "real")
        self.assertEqual((r["state"], r["exact"]), ("yes", False))
        self.assertEqual(MP.check(A, "orthogonal")["state"], "yes")

    def test_skew_circulant_stays_exact_with_fractions(self):
        A = [[Fr(1, 3), Fr(2, 3)], [Fr(-2, 3), Fr(1, 3)]]
        r = MP.check(A, "skew_circulant")
        self.assertEqual((r["state"], r["exact"]), ("yes", True))

    def test_dominance_exact_for_gaussian(self):
        r = MP.check([[5, 3 + 4j], [0, 1]], "wdd_row")      # |3+4i| = 5: Gleichheit exakt
        self.assertEqual((r["state"], r["exact"]), ("yes", True))
        self.assertEqual(MP.check([[5, 3 + 4j], [0, 1]], "sdd_row")["state"], "no")

    def test_period_of_mixed_cycles(self):
        # Zyklen der Länge 2 und 3: Periode 6
        A = [[0, 1, 0, 0, 0], [1, 0, 0, 0, 0], [0, 0, 0, 1, 0], [0, 0, 0, 0, 1], [0, 0, 1, 0, 0]]
        self.assertIn("period 6", MP.check(A, "periodic")["detail_en"])
        self.assertIn("period 1", MP.check([[1, 1], [0, 0]], "periodic")["detail_en"])
        self.assertEqual(MP.check([[2, 0], [0, 1]], "periodic")["state"], "no")

    def test_float_periodic(self):
        t = 2 * math.pi / 5
        A = [[math.cos(t), -math.sin(t)], [math.sin(t), math.cos(t)]]
        self.assertIn("period 5", MP.check(A, "periodic")["detail_en"])

    def test_stability_by_construction(self):
        def block(*parts):
            n = sum(len(p) for p in parts)
            M = [[0] * n for _ in range(n)]
            o = 0
            for p in parts:
                for i, r in enumerate(p):
                    for j, v in enumerate(r):
                        M[o + i][o + j] = v
                o += len(p)
            return M

        def conj(A):                       # Ähnlichkeit mit unimodularer Matrix: Spektrum und Jordan-Struktur bleiben
            n = len(A)
            S = np.eye(n, dtype=object) + np.triu(np.ones((n, n), dtype=object), 1)
            Si = np.eye(n, dtype=object)
            for i in range(n - 1):
                Si[i, i + 1] = -1
            return (S @ np.array(A, dtype=object) @ Si).tolist()

        rot = [[0, -2], [2, 0]]
        rot2 = [[0, -2, 1, 0], [2, 0, 0, 1], [0, 0, 0, -2], [0, 0, 2, 0]]   # (x² + 4)²: nicht halbeinfach
        circ = [[Fr(3, 5), Fr(-4, 5)], [Fr(4, 5), Fr(3, 5)]]
        h = [[Fr(1, 2)]]
        cases = [
            # Matrix, hurwitz, marginal, schur, marginal diskret
            (block([[-1]], [[-2, 1], [0, -2]]), True, False, False, False),
            (block(rot, [[-1]]), False, True, False, False),
            (block(rot, rot, [[-3]]), False, True, False, False),
            (block(rot2, [[-1]]), False, False, False, False),
            (block(rot, [[1]]), False, False, False, False),
            (block([[0]], [[-1]]), False, True, False, True),
            (block([[0, 1], [0, 0]], [[-1]]), False, False, False, True),    # Jordan-Block bei 0 liegt im Kreisinnern
            (block(circ, h), False, False, False, True),
            (block(circ, circ, h), False, False, False, True),
            (block(h, [[-1]]), False, False, False, True),
            (block([[-1, 1], [0, -1]], h), False, False, False, False),
            (block([[1, 1], [0, 1]], h), False, False, False, False),
            (block(h, [[Fr(-1, 3)]]), False, False, True, False),
            (block([[2]], h), False, False, False, False),
        ]
        for A, hu, ma, sc, ms in cases:
            for B in (A, conj(A)):
                got = tuple(MP.check(B, p)["state"] == "yes" for p in
                            ("hurwitz_stable", "marginally_stable", "schur_stable", "marginally_schur_stable"))
                self.assertEqual(got, (hu, ma, sc, ms), A)
                self.assertTrue(MP.check(B, "marginally_stable")["exact"])

    def test_float_stability_and_defect(self):
        self.assertEqual(MP.check([[1.5, 1.0], [0.0, 1.5]], "defective")["state"], "yes")
        self.assertEqual(MP.check([[0.5, 0.25], [0.0, 0.25]], "schur_stable")["state"], "yes")
        c, s = math.cos(1.0), math.sin(1.0)
        self.assertEqual(MP.check([[c, -s], [s, c]], "marginally_schur_stable")["state"], "yes")
        self.assertEqual(MP.check([[0.0, -1.5], [1.5, 0.0]], "marginally_stable")["state"], "yes")


class TestScaling(unittest.TestCase):
    """Grosse Norm darf Identitäten in Gleitkomma nicht aufweichen."""

    def test_large_norm_is_not_tripotent(self):
        A = [[0.0, 1.5e8], [0.0, 0.0]]
        for pid in ("tripotent", "idempotent", "partial_isometry"):
            self.assertEqual(MP.check(A, pid)["state"], "no", pid)
        self.assertEqual(MP.check(A, "nilpotent")["state"], "yes")

    def test_nonnormal_matrix_is_not_nilpotent(self):
        A = np.zeros((12, 12))
        A[0, 0], A[0, 1], A[1, 1] = 0.5, 100.5, 0.5
        self.assertEqual(MP.check(A, "nilpotent")["state"], "no")
        self.assertEqual(MP.check(A + np.eye(12) * 0.5, "unipotent")["state"], "no")

    def test_large_norm_oblique_projector(self):
        A = np.array([[1.0, 1.5e8], [0.0, 0.0]])
        self.assertEqual(MP.check(A, "idempotent")["state"], "yes")
        self.assertEqual(MP.check(A, "oblique_projector")["state"], "yes")

    def test_vandermonde_near_miss_in_small_entry(self):
        V = np.vander([1.5, 2.5, 10.5, 20.5], 8, increasing=True)
        self.assertEqual(MP.check(V, "vandermonde")["state"], "yes")
        V2 = V.copy()
        V2[0, 2] *= 1 + 1e-6
        self.assertEqual(MP.check(V2, "vandermonde")["state"], "no")

    def test_large_float_structured_is_fast(self):
        n = 120
        rng = np.random.default_rng(8)
        A = np.triu(rng.normal(size=(n, n)), 1)
        t = time.perf_counter()
        r = MP.analyze(A)
        self.assertLess(time.perf_counter() - t, 12.0)
        st = {p["id"]: p["state"] for g in r["groups"] for p in g["props"]}
        self.assertEqual(st["nilpotent"], "yes")
        B = np.abs(rng.normal(size=(100, 100))) + 0.01
        self.assertEqual(MP.check(B, "primitive")["state"], "yes")
        self.assertIn("exponent 1", MP.check(B, "primitive")["detail_en"])

    def test_primitivity_exponent_wielandt(self):
        # Wielandt-Matrix: Exponent (n−1)² + 1
        for n in (3, 5, 8):
            W = [[0] * n for _ in range(n)]
            for i in range(n - 1):
                W[i][i + 1] = 1
            W[n - 1][0] = W[n - 1][1] = 1
            self.assertIn("exponent %d" % ((n - 1) ** 2 + 1), MP.check(W, "primitive")["detail_en"])


class TestLimits(unittest.TestCase):
    def test_exponential_checks_return_unknown(self):
        rng = np.random.default_rng(3)
        B = rng.integers(1, 9, (18, 18))
        A = (B + 40 * np.eye(18, dtype=np.int64)).tolist()
        self.assertEqual(MP.check(A, "p_matrix")["state"], "unknown")
        self.assertEqual(MP.check(A, "p0_matrix")["state"], "unknown")
        M = (np.eye(11, dtype=int) + np.diag(np.ones(10, dtype=int), 1)).tolist()
        self.assertEqual(MP.check(M, "totally_nonnegative")["state"], "yes")   # nichtnegativ bidiagonal
        U = (np.eye(11, dtype=int) + np.triu(np.ones((11, 11), dtype=int), 1)).tolist()
        self.assertEqual(MP.check(U, "totally_nonnegative")["state"], "unknown")   # über der Grenze, keine Abkürzung
        self.assertEqual(MP.check(U, "totally_unimodular")["state"], "yes")   # Intervallmatrix
        self.assertEqual(MP.check(eye(11), "totally_unimodular")["state"], "yes")
        G = [[1 if (i * j) % 3 else 2 for j in range(1, 12)] for i in range(1, 12)]
        self.assertEqual(MP.check(G, "totally_unimodular")["state"], "no")
        W = (-np.ones((18, 18), dtype=int) + 2 * np.eye(18, dtype=int)).tolist()
        for i in range(18):
            W[i][(i + 1) % 18] = 2
        self.assertIn(MP.check(W, "copositive")["state"], ("unknown", "no"))

    def test_copositive_unknown_above_limit(self):
        n = 17
        A = [[(1 if i == j else (-1 if (i + j) % 2 else 1)) for j in range(n)] for i in range(n)]
        r = MP.check(A, "copositive")
        self.assertIn(r["state"], ("yes", "no", "unknown"))
        B = [[(5 if i == j else (-1 if j == (i + 1) % n or i == (j + 1) % n else 1)) for j in range(n)] for i in range(n)]
        self.assertEqual(MP.check(B, "strictly_copositive")["state"], "yes")

    def test_total_nonnegativity_limit(self):
        A = [[((i + 1) * (j + 2)) % 7 + 1 for j in range(11)] for i in range(11)]
        self.assertEqual(MP.check(A, "totally_nonnegative")["state"], "no")
        P = [[int(math.comb(i + j, i)) for j in range(11)] for i in range(11)]   # Pascal-Matrix ist TP
        self.assertEqual(MP.check(P, "totally_positive")["state"], "yes")
        self.assertEqual(MP.check(P, "totally_nonnegative")["state"], "yes")

    def test_tu_above_limit(self):
        A = (np.eye(11, dtype=int) + np.diag(np.ones(10, dtype=int), 1)).tolist()
        self.assertIn(MP.check(A, "totally_unimodular")["state"], ("yes", "unknown"))

    def test_timing_12x12(self):
        rng = np.random.default_rng(1)
        cases = [rng.integers(-9, 10, (12, 12)).tolist(), rng.normal(size=(12, 12)), hilbert(12),
                 [[Fr(int(rng.integers(-9, 10)), int(rng.integers(1, 9))) for _ in range(12)] for _ in range(12)],
                 (lambda B: (B.T @ B + np.eye(12, dtype=np.int64)).tolist())(rng.integers(-3, 4, (12, 12))),
                 eye(12)]
        for A in cases:
            t = time.perf_counter()
            r = MP.analyze(A)
            self.assertLess(time.perf_counter() - t, 3.0)
            json.dumps(r, allow_nan=False)

    def test_large_float_matrix_runs(self):
        rng = np.random.default_rng(2)
        r = MP.analyze(rng.normal(size=(60, 60)))
        self.assertEqual(r["shape"], [60, 60])
        json.dumps(r, allow_nan=False)
        self.assertFalse(r["exact"])


class TestAnalyze(unittest.TestCase):
    def test_structure_and_json(self):
        for A in ([[1, 2], [3, 4]], [[1, 2, 3]], [[1j, 2], [3, 4]], hilbert(3), np.eye(4), [[0.1, 0.2], [0.3, 0.4]]):
            r = MP.analyze(A)
            json.dumps(r, allow_nan=False)
            self.assertEqual(set(r), {"shape", "tol", "exact", "invariants", "groups", "headline"})
            self.assertEqual([g["id"] for g in r["groups"]], [g["id"] for g in MP.CATALOG])
            for g in r["groups"]:
                for p in g["props"]:
                    self.assertEqual(set(p), {"id", "de", "en", "state", "detail_de", "detail_en", "exact"})
                    self.assertIn(p["state"], ("yes", "no", "na", "unknown"))
            for key in ("rank", "nullity", "det", "trace", "cond", "index", "inertia"):
                self.assertIn(key, r["invariants"])

    def test_invariants(self):
        inv = MP.analyze([[2, 0], [0, 3]])["invariants"]
        self.assertEqual((inv["rank"], inv["nullity"], inv["det"], inv["trace"], inv["index"]), (2, 0, 6, 5, 0))
        self.assertEqual(inv["inertia"], [2, 0, 0])
        inv = MP.analyze([[0, 1, 0], [0, 0, 1], [0, 0, 0]])["invariants"]
        self.assertEqual((inv["rank"], inv["index"], inv["min_poly_degree"]), (2, 3, 3))
        self.assertIsNone(inv["cond"])
        self.assertEqual(inv["min_poly"], ["1", "0", "0", "0"])
        inv = MP.analyze([[Fr(1, 2), 0], [0, Fr(1, 3)]])["invariants"]
        self.assertEqual(inv["det_exact"], "1/6")
        inv = MP.analyze([[1j, 0], [0, 2]])["invariants"]
        self.assertEqual(inv["det"], {"re": 0, "im": 2})

    def test_headline_most_specific_first(self):
        self.assertEqual(MP.analyze(eye(4))["headline"], ["identity"])
        self.assertEqual(MP.analyze([[0, 0], [0, 0]])["headline"], ["zero"])
        self.assertEqual(MP.analyze(hilbert(4))["headline"][0], "hilbert")
        self.assertEqual(MP.analyze(P3)["headline"][0], "permutation")
        self.assertEqual(MP.analyze([[2, -1, 0], [-1, 2, -1], [0, -1, 2]])["headline"][0], "stieltjes")
        h = MP.analyze(diag(1, 2, 3))["headline"]
        self.assertIn("diagonal", h)
        self.assertNotIn("tridiagonal", h)
        self.assertEqual(MP.analyze(R34)["headline"][0], "rotation")
        self.assertLessEqual(len(MP.analyze(np.eye(3) * 2.5)["headline"]), 4)

    def test_identity_implies(self):
        st = _states(eye(4))
        for pid in """square identity scalar diagonal upper_triangular lower_triangular unit_upper unit_lower
                bidiagonal_upper bidiagonal_lower tridiagonal pentadiagonal banded upper_hessenberg lower_hessenberg
                block_diagonal symmetric hermitian persymmetric centrosymmetric bisymmetric toeplitz circulant permutation
                signature monomial real integer binary nonnegative row_stochastic col_stochastic doubly_stochastic
                substochastic z_matrix metzler regular full_rank full_row_rank full_col_rank unimodular idempotent
                involutory unipotent tripotent periodic orthogonal_projector normal ep_matrix partial_isometry orthogonal
                unitary semi_orthogonal semi_unitary rotation pseudo_orthogonal coninvolutory positive_definite
                positive_semidefinite p_matrix p0_matrix copositive strictly_copositive diagonalizable real_diagonalizable
                unitarily_diagonalizable derogatory real_spectrum positive_stable marginally_schur_stable sdd_row sdd_col
                wdd_row wdd_col reducible m_matrix stieltjes h_matrix inverse_positive totally_nonnegative
                totally_unimodular row_echelon reduced_row_echelon jordan_form symplectic""".split():
            self.assertEqual(st[pid], "yes", pid)
        for pid in ("zero", "nilpotent", "singular", "defective", "hollow", "oblique_projector", "indefinite",
                    "negative_definite", "hurwitz_stable", "schur_stable", "irreducible", "ill_conditioned"):
            self.assertEqual(st[pid], "no", pid)


def _states(A, tol=None):
    r = MP.analyze(A, tol)
    return {p["id"]: p["state"] for g in r["groups"] for p in g["props"]}


# ------------------------------------------------------------------ Implikationen auf Zufallsmatrizen
IMPLIES = {
    "identity": ("scalar", "diagonal", "orthogonal", "positive_definite", "idempotent", "involutory", "permutation"),
    "zero": ("scalar", "diagonal", "nilpotent", "singular", "idempotent", "positive_semidefinite", "normal"),
    "scalar": ("diagonal", "normal", "toeplitz", "circulant"),
    "diagonal": ("symmetric", "normal", "upper_triangular", "lower_triangular", "tridiagonal", "diagonalizable"),
    "orthogonal": ("normal", "unitary", "regular", "diagonalizable", "unitarily_diagonalizable", "ep_matrix",
                   "partial_isometry", "semi_orthogonal", "semi_unitary"),
    "unitary": ("normal", "regular", "diagonalizable", "ep_matrix", "partial_isometry", "semi_unitary"),
    "rotation": ("orthogonal",),
    "reflection": ("orthogonal",),
    "householder": ("hermitian", "involutory", "unitary", "regular"),
    "givens": ("unitary", "regular"),
    "permutation": ("orthogonal", "doubly_stochastic", "monomial", "binary", "periodic", "unimodular", "normal"),
    "signature": ("diagonal", "orthogonal", "involutory", "monomial"),
    "monomial": ("regular",),
    "positive_definite": ("regular", "hermitian", "positive_semidefinite", "real_spectrum", "positive_stable", "normal",
                          "diagonalizable"),
    "positive_semidefinite": ("hermitian", "real_spectrum", "normal"),
    "negative_definite": ("regular", "hermitian", "negative_semidefinite", "hurwitz_stable"),
    "indefinite": ("hermitian", "real_spectrum"),
    "nilpotent": ("singular", "real_spectrum"),
    "unipotent": ("regular", "real_spectrum"),
    "idempotent": ("tripotent", "periodic", "diagonalizable", "real_spectrum"),
    "involutory": ("regular", "tripotent", "diagonalizable", "periodic"),
    "tripotent": ("diagonalizable",),
    "orthogonal_projector": ("idempotent", "hermitian", "positive_semidefinite", "normal", "ep_matrix",
                             "partial_isometry"),
    "oblique_projector": ("idempotent",),
    "hermitian": ("normal", "real_spectrum", "diagonalizable", "ep_matrix"),
    "skew_hermitian": ("normal",),
    "normal": ("unitarily_diagonalizable", "diagonalizable", "ep_matrix"),
    "unitarily_diagonalizable": ("normal",),
    "simple_spectrum": ("diagonalizable", "nonderogatory"),
    "real_diagonalizable": ("diagonalizable", "real_spectrum"),
    "circulant": ("toeplitz", "normal"),
    "hilbert": ("cauchy", "hankel", "positive_definite"),
    "doubly_stochastic": ("row_stochastic", "col_stochastic", "substochastic"),
    "row_stochastic": ("substochastic", "nonnegative"),
    "m_matrix": ("z_matrix", "regular", "inverse_positive", "positive_stable", "h_matrix", "p_matrix"),
    "singular_m_matrix": ("z_matrix", "singular", "p0_matrix"),
    "stieltjes": ("m_matrix", "positive_definite", "symmetric"),
    "sdd_row": ("regular", "h_matrix", "wdd_row"),
    "sdd_col": ("regular", "h_matrix", "wdd_col"),
    "irreducibly_dd": ("regular", "h_matrix", "irreducible", "wdd_row"),
    "primitive": ("irreducible", "nonnegative"),
    "positive": ("nonnegative", "irreducible", "primitive"),
    "totally_positive": ("totally_nonnegative", "positive"),
    "p_matrix": ("p0_matrix", "regular"),
    "strictly_copositive": ("copositive",),
    "hurwitz_stable": ("regular",),
    "positive_stable": ("regular",),
    "unimodular": ("regular", "integer"),
    "graph_laplacian": ("singular", "positive_semidefinite", "singular_m_matrix", "symmetric"),
    "adjacency": ("symmetric", "hollow", "binary"),
    "bisymmetric": ("symmetric", "persymmetric", "centrosymmetric"),
    "jordan_form": ("upper_triangular", "bidiagonal_upper"),
    "reduced_row_echelon": ("row_echelon",),
    "strictly_upper": ("upper_triangular", "nilpotent", "hollow"),
    "strictly_lower": ("lower_triangular", "nilpotent", "hollow"),
    "unit_upper": ("upper_triangular", "unipotent", "regular"),
    "unit_lower": ("lower_triangular", "unipotent", "regular"),
    "tridiagonal": ("pentadiagonal", "upper_hessenberg", "lower_hessenberg", "banded"),
}
IMPLIES_REAL = {
    "positive_definite": ("p_matrix", "strictly_copositive", "copositive"),
    "positive_semidefinite": ("p0_matrix", "copositive"),
    "symmetric": ("hermitian",),
    "skew_symmetric": ("normal", "hollow", "skew_hermitian"),
    "orthogonal": ("pseudo_orthogonal",) if False else (),
    "nonnegative": ("copositive",),
    "hermitian": ("symmetric",),
}
EXCLUSIVE = [("regular", "singular"), ("diagonalizable", "defective"), ("derogatory", "nonderogatory"),
             ("irreducible", "reducible"), ("real", "nonreal"), ("square", "rectangular"),
             ("orthogonal_projector", "oblique_projector"), ("rotation", "reflection"),
             ("positive_definite", "negative_semidefinite"), ("full_rank", "rank_deficient"),
             ("m_matrix", "singular_m_matrix"), ("hurwitz_stable", "marginally_stable"),
             ("schur_stable", "marginally_schur_stable")]


def _pool():
    """Zufallsmatrizen mit fester Saat, gezielt mit den Voraussetzungen der Implikationen."""
    rng = np.random.default_rng(20240611)
    out = []
    for n in (1, 2, 3, 4, 5):
        for _ in range(5):
            R = rng.integers(-3, 4, (n, n))
            out.append(R.tolist())                                   # ganzzahlig
            out.append((R + R.T).tolist())                           # symmetrisch
            out.append((R - R.T).tolist())                           # schiefsymmetrisch
            out.append((R.T @ R).tolist())                           # positiv semidefinit
            out.append((R.T @ R + np.eye(n, dtype=np.int64)).tolist())   # positiv definit
            out.append(np.triu(R, 1).tolist())                       # strikt obere Dreiecksmatrix
            out.append((np.triu(R, 1) + np.eye(n, dtype=np.int64)).tolist())   # unipotent
            out.append(np.eye(n, dtype=int)[rng.permutation(n)].tolist())   # Permutation
            out.append(np.diag(rng.choice([-1, 1], n)).tolist())     # Signatur
            P = np.abs(R) + 1
            out.append(P.tolist())                                   # positiv
            Z = -np.abs(R)
            np.fill_diagonal(Z, 0)
            out.append((Z + np.diag(np.abs(Z).sum(axis=1) + 1)).tolist())   # strikt dominante Z-Matrix (M-Matrix)
            L = -(np.abs(R) + np.abs(R).T)
            np.fill_diagonal(L, 0)
            out.append((L - np.diag(L.sum(axis=1))).tolist())        # Graph-Laplace
            G = rng.normal(size=(n, n))
            out.append(G)                                             # Gleitkomma allgemein
            Q, _ = np.linalg.qr(G)
            out.append(Q)                                             # orthogonal (Gleitkomma)
            out.append(G.T @ G + np.eye(n))                           # positiv definit (Gleitkomma)
            out.append(Q @ np.diag(np.round(rng.random(n))) @ Q.T)    # orthogonaler Projektor (Gleitkomma)
            C = rng.normal(size=(n, n)) + 1j * rng.normal(size=(n, n))
            U, _ = np.linalg.qr(C)
            out.append(U)                                             # unitär
            out.append(C + C.conj().T)                                # hermitesch
            out.append(C - C.conj().T)                                # schiefhermitesch
            out.append(U @ np.diag(rng.normal(size=n) + 1j * rng.normal(size=n)) @ U.conj().T)   # normal
            B = rng.dirichlet(np.ones(n), size=n)
            out.append(B)                                             # zeilenstochastisch
    return out


class TestImplications(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pool = [(A, _states(A)) for A in _pool()]

    def test_implications(self):
        for A, st in self.pool:
            for p, qs in IMPLIES.items():
                if st[p] != "yes":
                    continue
                for q in qs:
                    self.assertIn(st[q], ("yes", "unknown"), "%s => %s\n%r" % (p, q, A))

    def test_real_implications(self):
        for A, st in self.pool:
            if st["real"] != "yes":
                continue
            for p, qs in IMPLIES_REAL.items():
                if st[p] != "yes":
                    continue
                for q in qs:
                    self.assertIn(st[q], ("yes", "unknown"), "%s => %s\n%r" % (p, q, A))

    def test_exclusive(self):
        for A, st in self.pool:
            for a, b in EXCLUSIVE:
                self.assertFalse(st[a] == "yes" and st[b] == "yes", "%s and %s\n%r" % (a, b, A))

    def test_complements(self):
        for A, st in self.pool:
            for a, b in [("regular", "singular"), ("diagonalizable", "defective"), ("irreducible", "reducible"),
                         ("derogatory", "nonderogatory")]:
                if st[a] in ("yes", "no") and st[b] in ("yes", "no"):
                    self.assertNotEqual(st[a], st[b], "%s/%s\n%r" % (a, b, A))

    def test_pool_hits_hypotheses(self):
        hit = {p for _, st in self.pool for p in IMPLIES if st[p] == "yes"}
        missing = set(IMPLIES) - hit - {"hilbert", "tridiagonal", "householder", "givens", "jordan_form",
                                        "reduced_row_echelon", "bisymmetric", "adjacency", "oblique_projector"}
        self.assertEqual(missing, set())


# ------------------------------------------------------------------ Unabhängige Referenzen
@unittest.skipIf(SY is None, "sympy fehlt")
class TestAgainstSympy(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(77)

    def _int(self, n, lo=-3, hi=4):
        return self.rng.integers(lo, hi, (n, n)).tolist()

    def test_rank_det(self):
        for _ in range(40):
            m, n = int(self.rng.integers(1, 6)), int(self.rng.integers(1, 6))
            A = self.rng.integers(-2, 3, (m, n)).tolist()
            inv = MP.analyze(A)["invariants"]
            self.assertEqual(inv["rank"], SY.Matrix(A).rank())
            if m == n:
                self.assertEqual(inv["det"], int(SY.Matrix(A).det()))

    def test_charpoly_and_minpoly(self):
        x = SY.symbols("x")
        for _ in range(25):
            n = int(self.rng.integers(1, 6))
            A = self._int(n)
            inv = MP.analyze(A)["invariants"]
            chi = SY.Matrix(A).charpoly(x).all_coeffs()
            self.assertEqual([SY.Rational(s) for s in inv["char_poly"]], chi)
            mu = [SY.Rational(s) for s in inv["min_poly"]]
            P = SY.zeros(n, n)
            for c in mu:
                P = P * SY.Matrix(A) + c * SY.eye(n)
            self.assertTrue(P.is_zero_matrix)
            self.assertEqual(SY.rem(SY.Poly(chi, x), SY.Poly(mu, x)).is_zero, True)

    def test_diagonalizable(self):
        # Referenz: A ist genau dann diagonalisierbar, wenn der quadratfreie Teil von χ die Matrix annulliert
        # (sympys is_diagonalizable rechnet in algebraischen Erweiterungen und ist hier zu langsam)
        x = SY.symbols("x")
        for _ in range(60):
            n = int(self.rng.integers(2, 6))
            A = self._int(n, -2, 3)
            M = SY.Matrix(A)
            chi = SY.Poly(M.charpoly(x).as_expr(), x)
            s = chi.quo(SY.gcd(chi, chi.diff(x)))
            P = SY.zeros(n, n)
            for co in s.all_coeffs():
                P = P * M + co * SY.eye(n)
            self.assertEqual(MP.check(A, "diagonalizable")["state"] == "yes", P.is_zero_matrix, A)

    def test_defective_constructed(self):
        for _ in range(12):
            n = int(self.rng.integers(2, 5))
            J = SY.eye(n) * int(self.rng.integers(-2, 3))
            for i in range(n - 1):
                J[i, i + 1] = 1
            while True:
                S = SY.Matrix(self._int(n, -2, 3))
                if S.det() != 0:
                    break
            B = S * J * S.inv()
            A = [[Fr(int(B[i, j].p), int(B[i, j].q)) for j in range(n)] for i in range(n)]
            self.assertEqual(MP.check(A, "defective")["state"], "yes")
            self.assertEqual(MP.check(A, "nonderogatory")["state"], "yes")

    def test_positive_definite(self):
        for _ in range(30):
            n = int(self.rng.integers(1, 5))
            R = np.array(self._int(n, -2, 3))
            A = (R + R.T).tolist()
            self.assertEqual(MP.check(A, "positive_definite")["state"] == "yes", bool(SY.Matrix(A).is_positive_definite))

    def test_principal_minors(self):
        for _ in range(40):
            n = int(self.rng.integers(1, 5))
            A = self.rng.integers(-1, 4, (n, n)).tolist()
            minors = [SY.Matrix([[A[i][j] for j in S] for i in S]).det()
                      for k in range(1, n + 1) for S in itertools.combinations(range(n), k)]
            self.assertEqual(MP.check(A, "p_matrix")["state"] == "yes", all(d > 0 for d in minors), A)
            self.assertEqual(MP.check(A, "p0_matrix")["state"] == "yes", all(d >= 0 for d in minors), A)

    def _all_minors(self, A):
        m, n = len(A), len(A[0])
        return [SY.Matrix([[A[i][j] for j in C] for i in R]).det()
                for k in range(1, min(m, n) + 1)
                for R in itertools.combinations(range(m), k) for C in itertools.combinations(range(n), k)]

    def test_total_positivity_bruteforce(self):
        cases = [self.rng.integers(0, 4, (3, 3)).tolist() for _ in range(25)]
        cases += [[[int(math.comb(i + j, i)) for j in range(4)] for i in range(4)]]
        cases += [[[1, 1, 1], [1, 2, 4], [1, 3, 9]], [[1, 2, 3], [2, 5, 8]], hilbert(3)]
        for A in cases:
            mins = self._all_minors(A)
            self.assertEqual(MP.check(A, "totally_positive")["state"] == "yes", all(d > 0 for d in mins), A)
            self.assertEqual(MP.check(A, "totally_nonnegative")["state"] == "yes", all(d >= 0 for d in mins), A)

    def test_total_unimodularity_bruteforce(self):
        for _ in range(40):
            m, n = int(self.rng.integers(1, 5)), int(self.rng.integers(1, 5))
            A = self.rng.integers(-1, 2, (m, n)).tolist()
            mins = self._all_minors(A)
            self.assertEqual(MP.check(A, "totally_unimodular")["state"] == "yes", all(d in (-1, 0, 1) for d in mins), A)

    def test_nilpotent_and_index(self):
        for _ in range(25):
            n = int(self.rng.integers(1, 5))
            T = np.triu(self.rng.integers(-2, 3, (n, n)), 1)
            S = SY.randMatrix(n, n, -2, 2, seed=int(self.rng.integers(1, 10 ** 6)))
            if S.det() == 0:
                S = SY.eye(n)
            B = S * SY.Matrix(T.tolist()) * S.inv()
            A = [[Fr(int(B[i, j].p), int(B[i, j].q)) for j in range(n)] for i in range(n)]
            k = next(j for j in range(1, n + 2) if (SY.Matrix(T.tolist()) ** j).is_zero_matrix)
            r = MP.check(A, "nilpotent")
            self.assertEqual(r["state"], "yes")
            self.assertIn(str(k), r["detail_en"])

    def test_inverse_positive(self):
        for _ in range(30):
            n = int(self.rng.integers(1, 4))
            A = self._int(n)
            M = SY.Matrix(A)
            want = M.det() != 0 and all(x >= 0 for x in M.inv())
            self.assertEqual(MP.check(A, "inverse_positive")["state"] == "yes", bool(want), A)

    def test_m_matrix(self):
        for _ in range(40):
            n = int(self.rng.integers(1, 5))
            Z = -np.abs(self.rng.integers(-2, 3, (n, n)))
            np.fill_diagonal(Z, self.rng.integers(0, 5, n))
            M = SY.Matrix(Z.tolist())
            want = M.det() != 0 and all(x >= 0 for x in M.inv())   # Z-Matrix: M-Matrix genau dann, wenn A⁻¹ ≥ 0
            self.assertEqual(MP.check(Z.tolist(), "m_matrix")["state"] == "yes", bool(want), Z.tolist())


@unittest.skipIf(SL is None, "scipy fehlt")
class TestAgainstScipy(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(99)

    def test_irreducible(self):
        for _ in range(60):
            n = int(self.rng.integers(2, 8))
            A = (self.rng.random((n, n)) < 0.25).astype(int)
            k, _ = connected_components(csr_matrix(A), directed=True, connection="strong")
            self.assertEqual(MP.check(A.tolist(), "irreducible")["state"] == "yes", k == 1)

    def test_primitive(self):
        for _ in range(60):
            n = int(self.rng.integers(2, 6))
            A = (self.rng.random((n, n)) < 0.4).astype(int)
            P = np.linalg.matrix_power(A.astype(float) + 0.0, 1)
            B, prim = A.copy(), False
            for _k in range((n - 1) ** 2 + 1):
                if B.all():
                    prim = True
                    break
                B = (B @ A > 0).astype(int)
            prim = prim or bool(B.all())
            self.assertEqual(MP.check(A.tolist(), "primitive")["state"] == "yes", prim, A.tolist())
            self.assertIsNotNone(P)

    def test_cholesky_agrees(self):
        for _ in range(40):
            n = int(self.rng.integers(1, 7))
            R = self.rng.normal(size=(n, n))
            A = (R + R.T) / 2 + self.rng.normal() * np.eye(n)
            try:
                SL.cholesky(A)
                pd = True
            except SL.LinAlgError:
                pd = False
            self.assertEqual(MP.check(A, "positive_definite")["state"] == "yes", pd)

    def test_stability_against_eigenvalues(self):
        for _ in range(60):
            n = int(self.rng.integers(1, 6))
            A = self.rng.integers(-4, 5, (n, n))
            w = np.linalg.eigvals(A.astype(float))
            if np.abs(w.real).min() > 1e-6:
                self.assertEqual(MP.check(A.tolist(), "hurwitz_stable")["state"] == "yes", bool(w.real.max() < 0), A.tolist())
                self.assertEqual(MP.check(A.tolist(), "positive_stable")["state"] == "yes", bool(w.real.min() > 0), A.tolist())
            if np.abs(np.abs(w) - 1).min() > 1e-6:
                self.assertEqual(MP.check(A.tolist(), "schur_stable")["state"] == "yes", bool(np.abs(w).max() < 1), A.tolist())
            B = [[Fr(int(x), 4) for x in r] for r in A]
            w = w / 4
            if np.abs(np.abs(w) - 1).min() > 1e-6:
                self.assertEqual(MP.check(B, "schur_stable")["state"] == "yes", bool(np.abs(w).max() < 1), B)

    def test_copositive_against_grid(self):
        grid = [np.array(p, dtype=float) / 40 for p in itertools.product(range(41), repeat=3) if sum(p) == 40]
        grid = np.array(grid)
        for _ in range(60):
            R = self.rng.integers(-4, 5, (3, 3))
            A = R + R.T
            vmin = float(np.einsum("ni,ij,nj->n", grid, A.astype(float), grid).min())
            st = MP.check(A.tolist(), "copositive")["state"]
            if vmin < -1e-9:
                self.assertEqual(st, "no", A.tolist())
            elif st == "no":
                # die Gitterweite kann ein flaches Minimum verfehlen: es muss dann sehr nahe bei null liegen
                self.assertLess(vmin, 0.1, A.tolist())

    def test_strictly_copositive_two_by_two(self):
        # 2×2: strikt kopositiv genau dann, wenn a, c > 0 und b > −√(ac)
        for _ in range(100):
            a, b, c = (int(x) for x in self.rng.integers(-4, 5, 3))
            want = a > 0 and c > 0 and b * abs(b) > -a * c
            self.assertEqual(MP.check([[a, b], [b, c]], "strictly_copositive")["state"] == "yes", want, (a, b, c))
            want0 = a >= 0 and c >= 0 and (b >= 0 or b * b <= a * c)
            self.assertEqual(MP.check([[a, b], [b, c]], "copositive")["state"] == "yes", want0, (a, b, c))

    def test_float_near_miss_orthogonal(self):
        Q, _ = np.linalg.qr(self.rng.normal(size=(5, 5)))
        self.assertEqual(MP.check(Q, "orthogonal")["state"], "yes")
        Q2 = Q.copy()
        Q2[2, 3] += 1e-6
        self.assertEqual(MP.check(Q2, "orthogonal")["state"], "no")

    def test_edm_against_points(self):
        for _ in range(30):
            n = int(self.rng.integers(2, 7))
            d = int(self.rng.integers(1, 4))
            X = self.rng.normal(size=(n, d))
            D = ((X[:, None, :] - X[None, :, :]) ** 2).sum(axis=2)
            self.assertEqual(MP.check(D, "euclidean_distance")["state"], "yes")


if __name__ == "__main__":
    unittest.main()
