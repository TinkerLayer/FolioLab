"""Tests für labcalc.matops: jede Funktion gegen eine unabhängige Referenz (scipy, sympy) oder eine definierende Identität."""
import ast
import itertools
import math
import os
import subprocess
import sys
import tokenize
import unittest

import numpy as np

from labcalc import expr as E
from labcalc import matops as M

try:
    import scipy.linalg as sl
except ImportError:
    sl = None
try:
    import sympy as sp
except ImportError:
    sp = None

CTX = E.Ctx()
USED = set()

EXISTING = """det inv adj adjugate cof transpose trace rank eig eigvec svd norm dot cross eye identity zeros ones diag rref
linsolve pinv cond size row col kron""".split()


def F(name, *args, ctx=None):
    """Aufruf wie im Rechner: fn(ctx, *args); merkt sich, welche Funktion getestet wurde."""
    USED.add(name)
    fn, nmin, nmax = M.FUNCTIONS[name]
    assert nmin <= len(args) <= nmax, name
    return fn(ctx or CTX, *args)


def calc(src, **names):
    ctx = E.Ctx(names=names)
    return E.evaluate(E.parse(src, ctx.callables()), ctx)


def rnd(m, n=None, seed=0, cplx=False):
    r = np.random.default_rng(seed)
    n = m if n is None else n
    a = r.normal(size=(m, n))
    return a + 1j * r.normal(size=(m, n)) if cplx else a


def H(A):
    return np.asarray(A).conj().T


DEFECTIVE = np.array([[2., 1, 0], [0, 2, 1], [0, 0, 2]])
SIMILAR_DEF = np.array([[3., 1, -1], [-1, 1, 1], [0, 0, 2]])            # Jordan-Block zu 2, nicht dreieckig
SINGULAR = np.array([[1., 2, 3], [4, 5, 6], [7, 8, 9]])
TALL = np.array([[1., 2], [3, 4], [5, 6], [7, 9]])
WIDE = TALL.T
CPLX = np.array([[1 + 2j, 2 - 1j, 0], [3j, 1, 4], [2, 1 - 1j, 5j]])
ONE = np.array([[3.]])
HILB = 1.0 / (np.arange(8)[:, None] + np.arange(8)[None, :] + 1)


class Base(unittest.TestCase):
    def close(self, a, b, tol=1e-9, msg=None):
        a, b = np.asarray(a), np.asarray(b)
        self.assertEqual(a.shape, b.shape, msg)
        scale = max(float(np.max(np.abs(b))) if b.size else 0.0, 1.0)
        err = float(np.max(np.abs(a - b))) if a.size else 0.0
        self.assertLessEqual(err, tol * scale, msg or f"Abweichung {err:.3e}")

    def unitary(self, Q, tol=1e-10):
        self.close(H(Q) @ Q, np.eye(Q.shape[1]), tol)

    def same_set(self, a, b, tol=1e-7):
        a, b = list(np.ravel(a)), list(np.ravel(b))
        self.assertEqual(len(a), len(b))
        for z in a:
            k = int(np.argmin([abs(z - w) for w in b]))
            self.assertLessEqual(abs(z - b[k]), tol * max(1.0, abs(z)), f"{z} nicht in {b}")
            b.pop(k)

    def refuses(self, name, *args, needle=None):
        with self.assertRaises(E.CalcError) as cm:
            F(name, *args)
        if needle:
            self.assertIn(needle, str(cm.exception))


class TestContract(Base):
    def test_shape_of_tables(self):
        for name, row in M.FUNCTIONS.items():
            self.assertTrue(callable(row[0]), name)
            self.assertLessEqual(row[1], row[2], name)
            self.assertIs(E.MATFUNCS[name], row)
            self.assertNotIn(name, E.BUILTINS)                  # kein reservierter Name: Variablen dürfen so heissen
            self.assertNotIn(name, E.SPECIAL)
        listed = [it["name"] for g in M.CATALOG for it in g["items"]]
        self.assertEqual(sorted(listed), sorted(M.FUNCTIONS))
        self.assertEqual(len(listed), len(set(listed)))
        for g in M.CATALOG:
            self.assertTrue(g["id"] and g["de"] and g["en"])
            for it in g["items"]:
                self.assertTrue(it["sig"].startswith(it["name"] + "("), it["name"])
                self.assertTrue(it["de"] and it["en"] and it["refs"], it["name"])
                for r in it["refs"]:
                    self.assertIn(r, M.MATRIX_REFS)

    def test_refs_are_marked(self):
        cited = {r for g in M.CATALOG for it in g["items"] for r in it["refs"]}
        self.assertEqual(cited, set(M.MATRIX_REFS))
        for key, rec in M.MATRIX_REFS.items():
            self.assertEqual(rec["note"], "Angaben nicht am Original geprüft", key)
            for field in ("type", "authors", "title", "container", "year"):
                self.assertTrue(rec.get(field), key)
            self.assertNotIn("pages", rec, key)

    def test_no_name_taken(self):
        for n in EXISTING:
            self.assertNotIn(n, M.FUNCTIONS)
        for n in M.FUNCTIONS:
            self.assertNotIn(n, E.SPECIAL)
            self.assertNotIn(n, E.STRFUNCS)
            self.assertFalse(keyword_like(n), n)

    def test_import_order(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(E.__file__)))
        env = dict(os.environ, PYTHONPATH=root, PYTHONDONTWRITEBYTECODE="1")
        for first, second in (("labcalc.expr", "labcalc.matops"), ("labcalc.matops", "labcalc.expr")):
            code = (f"import {first}, {second}, labcalc.expr as E, labcalc.matops as M; "
                    "assert all(n in E.MATFUNCS for n in M.FUNCTIONS)")
            subprocess.run([sys.executable, "-c", code], check=True, env=env, timeout=120)

    def test_source_rules(self):
        path = M.__file__
        src = open(path, encoding="utf-8").read()
        tree = ast.parse(src, feature_version=(3, 10))
        top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
        mods = {getattr(n, "module", None) or a.name for n in top for a in n.names}
        self.assertNotIn("sympy", mods)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.assertFalse(any(a.name.startswith("scipy") for a in node.names))
            if isinstance(node, ast.ImportFrom):
                self.assertFalse((node.module or "").startswith("scipy"))
        self.assertTrue(src.rstrip().endswith("E.MATFUNCS.update(FUNCTIONS)"))
        if hasattr(tokenize, "FSTRING_START"):                  # keine 3.12-f-Strings
            stack = []
            with open(path, "rb") as fh:
                for t in tokenize.tokenize(fh.readline):
                    if t.type == tokenize.FSTRING_START:
                        q = t.string.lstrip("rRfFbB")
                        self.assertNotIn(q, [s for s in stack], f"Zeile {t.start[0]}")
                        stack.append(q)
                    elif t.type == tokenize.FSTRING_END:
                        stack.pop()
                    elif stack and t.type == tokenize.STRING:
                        self.assertNotIn(stack[-1][0], t.string, f"Zeile {t.start[0]}")
                        self.assertNotIn("\\", t.string, f"Zeile {t.start[0]}")

    def test_through_the_calculator(self):
        self.close(calc("lu_L([[1, 2], [3, 4]])"), [[1, 0], [1 / 3, 1]])
        self.close(calc("expm(zeros(2))"), np.eye(2))
        self.close(calc("charpoly(A)", A=np.array([[1., 2], [3, 4]])), [1, -5, -2])
        self.assertAlmostEqual(float(calc("perm([[1, 2], [3, 4]])")), 10)
        self.close(calc("rotation2(0)"), np.eye(2))
        self.close(calc('rotation3("z", 0)'), np.eye(3))
        self.assertAlmostEqual(float(calc('mnorm([[3, 4]], "fro")')), 5)
        self.assertAlmostEqual(float(calc("mnorm([[3, 4]], inf)")), 7)
        with self.assertRaises(E.CalcError):
            calc("chol([[1, 2], [2, 1]])")
        with self.assertRaises(E.CalcError):
            calc("minor([[1, 2], [3, 4]])")                     # falsche Argumentzahl

    def test_bad_input(self):
        for name in ("expm", "lu_L", "sqrtm", "nullspace", "perm"):
            self.refuses(name, np.array([[1., math.nan], [0, 1]]))
            self.refuses(name, "Text")
        self.refuses("expm", TALL)
        self.refuses("sqrtm", TALL)
        self.refuses("perm", np.eye(17))
        self.refuses("jordan_J", np.eye(13))
        self.refuses("smith_S", np.eye(31))
        self.refuses("smith_S", np.array([[1.5]]))
        self.refuses("hermite_H", np.array([[1j]]))
        self.refuses("minpoly", np.array([[math.pi, 1], [0, math.e]]))
        self.refuses("jordan_J", np.array([[math.pi, 1], [0, math.e]]))
        self.refuses("frobenius_C", np.array([[math.pi, 1], [0, math.e]]))
        self.refuses("compound", np.ones((40, 40)), 20)
        self.refuses("numrad", np.eye(65))
        self.refuses("mpow", np.array([[1e200]]), 9)             # Überlauf statt inf

    def test_guard_exact_limits(self):
        A = np.array([[2 ** 40, 1.], [1, 2 ** 40 + 1]])
        d = M.DECOMPOSITIONS["smith"](np.eye(2))
        self.close(d["S"], np.eye(2))
        with self.assertRaises(E.CalcError):
            M._iarr([[2 ** 60]], 1, 1, "smith")
        self.assertEqual(M._iarr([[2 ** 53]], 1, 1, "smith")[0, 0], 2.0 ** 53)
        self.refuses("smith_S", A, needle="2^53")               # d₂ = det ≈ 2^80 ist nicht exakt darstellbar
        self.close(F("smith_S", np.array([[2., 0], [0, 3]])), np.diag([1., 6]))
        self.refuses("minpoly", 1.0 / (np.arange(17)[:, None] + np.arange(17)[None, :] + 1), needle="Brüchen")
        self.refuses("qz_S", np.eye(121), np.eye(121))
        self.refuses("schur_T", np.eye(201))
        self.close(F("mpow", np.array([[0.5]]), 40), [[0.5 ** 40]])     # Brüche, hohe Potenz: numerisch


def keyword_like(n):
    import keyword
    return keyword.iskeyword(n)


class TestBasic(Base):
    def test_ctranspose(self):
        self.close(F("ctranspose", CPLX), CPLX.conj().T)
        self.close(F("herm", TALL), TALL.T)

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_minor_cofactor(self):
        A = np.array([[2., -1, 3, 5], [0, 4, 1, -2], [7, 2, 2, 1], [1, 1, 0, 3]])
        S = sp.Matrix(A.astype(int).tolist())
        C = S.cofactor_matrix()
        for i, j in itertools.product(range(4), repeat=2):
            self.assertEqual(F("minor", A, i + 1, j + 1), float(S.minor(i, j)))
            self.assertEqual(F("cofactor", A, i + 1, j + 1), float(C[i, j]))
        self.assertEqual(F("cofactor", ONE, 1, 1), 1.0)
        self.refuses("minor", ONE, 1, 1)
        self.refuses("minor", A, 5, 1)

    def test_submatrix(self):
        self.close(F("submatrix", SINGULAR, np.array([1., 3]), np.array([2., 3])), [[2, 3], [8, 9]])
        self.close(F("submatrix", SINGULAR, np.array([1., 3])), [[1, 3], [7, 9]])
        self.refuses("submatrix", SINGULAR, 4.0)
        self.refuses("submatrix", TALL, 1.0)

    def test_perm(self):
        def brute(A):
            n = A.shape[0]
            return sum(np.prod([A[i, p[i]] for i in range(n)]) for p in itertools.permutations(range(n)))
        for A in (SINGULAR, rnd(6, seed=3), rnd(5, seed=4, cplx=True), ONE, CPLX):
            self.assertAlmostEqual(abs(complex(F("perm", A)) - complex(brute(A))), 0, places=7)
        self.assertEqual(F("perm", np.ones((10, 10))), float(math.factorial(10)))
        self.assertEqual(F("perm", np.eye(16)), 1.0)

    def test_nullity_mpow(self):
        self.assertEqual(F("nullity", SINGULAR), 1.0)
        self.assertEqual(F("nullity", WIDE), 2.0)
        self.close(F("mpow", DEFECTIVE, 5), np.linalg.matrix_power(DEFECTIVE, 5))
        self.close(F("mpow", DEFECTIVE, -3), np.linalg.matrix_power(np.linalg.inv(DEFECTIVE), 3))
        self.close(F("mpow", SINGULAR, 0), np.eye(3))
        self.close(F("mpow", CPLX, 3), CPLX @ CPLX @ CPLX)
        A = np.array([[1., 1], [1, 0]])
        self.assertEqual(F("mpow", A, 70)[0, 1], 190392490709135.0)     # Fibonacci, exakt
        self.refuses("mpow", SINGULAR, -1)
        self.refuses("mpow", A, 0.5)

    def test_commutators(self):
        A, B = rnd(4, seed=1), rnd(4, seed=2)
        self.close(F("commutator", A, B), A @ B - B @ A)
        self.close(F("anticommutator", A, B), A @ B + B @ A)
        self.refuses("commutator", A, np.eye(3))
        self.refuses("anticommutator", A, np.eye(3))

    def test_hadamard_family(self):
        A = np.array([[1., 2], [3, 4]])
        self.close(F("hadamard", A, A), A * A)
        self.close(F("hadamard_pow", A, 0.5), np.sqrt(A))
        self.close(F("hadamard_pow", np.array([[-4.]]), 0.5), [[2j]])
        self.close(F("hadamard_inv", A), 1 / A)
        self.refuses("hadamard", A, TALL)
        self.refuses("hadamard_inv", np.eye(2))
        self.refuses("hadamard_pow", np.eye(2), -1)

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_kronsum(self):
        A, B = rnd(2, seed=1), rnd(3, seed=2)
        self.close(sl.expm(F("kronsum", A, B)), np.kron(sl.expm(A), sl.expm(B)), 1e-9)

    def test_dsum_inner(self):
        self.close(F("dsum", np.eye(2), 3.0, TALL)[2:3, 2:3], [[3.]])
        self.assertEqual(F("dsum", np.eye(2), TALL).shape, (6, 4))
        self.assertAlmostEqual(abs(F("frobenius_inner", CPLX, CPLX) - np.linalg.norm(CPLX) ** 2), 0)
        self.assertAlmostEqual(abs(F("frobenius_inner", CPLX, 1j * np.eye(3)) - np.trace(H(CPLX) @ (1j * np.eye(3)))), 0)

    def test_vec_family(self):
        A = np.array([[1., 2, 3], [4, 5, 6]])
        self.close(F("vec", A), [1, 4, 2, 5, 3, 6])
        self.close(F("unvec", F("vec", A), 2, 3), A)
        self.close(F("unvec", np.arange(4.)), [[0, 2], [1, 3]])
        self.close(F("vech", SINGULAR), [1, 4, 7, 5, 8, 9])
        self.close(F("reshape", A, 3, 2), [[1, 5], [4, 3], [2, 6]])
        self.refuses("unvec", np.arange(5.))
        self.refuses("reshape", A, 4, 2)

    def test_stacks_triangles(self):
        self.close(F("hstack", np.eye(2), np.ones((2, 1))), [[1, 0, 1], [0, 1, 1]])
        self.close(F("vstack", np.array([1., 2]), np.array([3., 4])), [[1, 2], [3, 4]])
        self.refuses("hstack", np.eye(2), np.eye(3))
        self.refuses("vstack", np.eye(2), np.eye(3))
        self.close(F("tril", SINGULAR), np.tril(SINGULAR))
        self.close(F("triu", SINGULAR, 1), np.triu(SINGULAR, 1))
        self.close(F("diagpart", SINGULAR), [1, 5, 9])
        self.close(F("diagpart", SINGULAR, -1), [4, 8])
        self.refuses("diagpart", SINGULAR, 3)
        self.close(F("flipud", TALL), TALL[::-1])
        self.close(F("fliplr", TALL), TALL[:, ::-1])
        self.close(F("rot90", np.array([[1., 2], [3, 4]])), [[2, 4], [1, 3]])
        self.close(F("rot90", TALL, 4), TALL)

    def test_schur_complement(self):
        A = rnd(5, seed=5)
        S = F("schur_complement", A, 2)
        self.assertAlmostEqual(np.linalg.det(A), np.linalg.det(A[:2, :2]) * np.linalg.det(S))
        self.close(F("schur_complement", A[:2, :2], A[:2, 2:], A[2:, :2], A[2:, 2:]), S)
        self.refuses("schur_complement", np.array([[0., 1], [1, 1]]), 1)
        self.refuses("schur_complement", A, A, A)

    def test_compound(self):
        A, B = rnd(4, seed=1), rnd(4, seed=2)
        self.close(F("compound", A @ B, 2), F("compound", A, 2) @ F("compound", B, 2), 1e-9)     # Cauchy–Binet
        self.assertAlmostEqual(float(F("compound", A, 4)[0, 0]), np.linalg.det(A))
        self.close(F("compound", A, 1), A)
        self.assertEqual(F("compound", TALL, 2).shape, (6, 1))


class TestElementary(Base):
    def test_rows(self):
        A = rnd(3, 4, seed=1)
        E1 = np.eye(3)[[1, 0, 2]]
        self.close(F("rowswap", A, 1, 2), E1 @ A)
        E2 = np.diag([1., 5, 1])
        self.close(F("rowscale", A, 2, 5), E2 @ A)
        E3 = np.eye(3)
        E3[2, 0] = -2
        self.close(F("rowadd", A, 3, 1, -2), E3 @ A)
        self.close(F("rowscale", A, 1, 1j)[0], 1j * A[0])
        self.close(F("rowadd", A, 1, 2, 1j)[0], A[0] + 1j * A[1])
        self.refuses("rowscale", A, 1, 0)
        self.refuses("rowadd", A, 1, 1, 2)
        self.refuses("rowswap", A, 1, 4)

    def test_cols(self):
        A = rnd(3, 4, seed=2)
        E1 = np.eye(4)[:, [0, 3, 2, 1]]
        self.close(F("colswap", A, 2, 4), A @ E1)
        self.close(F("colscale", A, 3, 2), A @ np.diag([1., 1, 2, 1]))
        E3 = np.eye(4)
        E3[0, 1] = 3
        self.close(F("coladd", A, 2, 1, 3), A @ E3)
        self.close(F("colscale", A, 1, 1j)[:, 0], 1j * A[:, 0])
        self.close(F("coladd", A, 1, 2, 1j)[:, 0], A[:, 0] + 1j * A[:, 1])
        self.refuses("colscale", A, 1, 0)
        self.refuses("coladd", A, 2, 2, 1)
        self.refuses("colswap", A, 1, 5)

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_ref_pivots(self):
        for A in (SINGULAR, TALL, WIDE, np.array([[0., 0, 2], [0, 0, 4], [1, 0, 1]]), ONE):
            piv = sp.Matrix(A.astype(int).tolist()).rref()[1]
            self.close(F("pivots", A), np.array(piv, float) + 1)
            R = F("ref", A)
            self.assertEqual(np.linalg.matrix_rank(R), len(piv))
            leads = [next((j for j, v in enumerate(r) if abs(v) > 1e-12), None) for r in R]
            leads = [v for v in leads if v is not None]
            self.assertEqual(leads, sorted(set(leads)))
            self.assertEqual(leads, list(piv))

    def test_ref_numeric_and_complex(self):
        A = np.array([[math.pi, 2 * math.pi], [math.e, 2 * math.e]])
        self.close(F("pivots", A), [1])
        self.close(F("ref", A)[1], [0, 0], 1e-12)
        self.close(F("pivots", CPLX), [1, 2, 3])
        self.close(F("pivots", np.array([[1e-13, 0], [0, 1.]])), [1, 2])       # kein absoluter Schwellwert


class TestDecompositions(Base):
    @unittest.skipUnless(sl, "scipy fehlt")
    def test_lu(self):
        for A in (rnd(5, seed=1), rnd(6, 3, seed=2), rnd(3, 6, seed=3), rnd(4, seed=4, cplx=True), HILB):
            d = M.DECOMPOSITIONS["lu"](A)
            self.assertEqual(list(d), ["P", "L", "U"])
            self.close(d["P"] @ d["L"] @ d["U"], A, 1e-12)
            P, L, U = sl.lu(A)
            self.close(d["P"], P)
            self.close(d["L"], L, 1e-9)
            self.close(d["U"], U, 1e-9)
            self.close(F("lu_P", A), d["P"])
            self.close(F("lu_L", A), d["L"])
            self.close(F("lu_U", A), d["U"])
        for A in (SINGULAR, np.zeros((3, 3)), TALL, WIDE, ONE):
            d = M.DECOMPOSITIONS["lu"](A)
            self.close(d["P"] @ d["L"] @ d["U"], A, 1e-12)
            self.close(d["L"], np.tril(d["L"]))
            self.close(d["U"], np.triu(d["U"]))

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_chol(self):
        for A in (rnd(5, seed=1), rnd(4, seed=2, cplx=True)):
            B = A @ H(A) + np.eye(A.shape[0])
            self.close(F("chol", B), sl.cholesky(B, lower=True), 1e-10)
            self.close(F("chol_L", B), sl.cholesky(B, lower=True), 1e-10)
            self.close(F("chol_LH", B), sl.cholesky(B, lower=False), 1e-10)
        self.close(F("chol", np.array([[4.]])), [[2.]])
        self.close(F("chol", HILB) @ H(F("chol", HILB)), HILB, 1e-12)
        self.refuses("chol", np.array([[1., 2], [2, 1]]), needle="positiv")
        self.refuses("chol", np.array([[1., 2], [0, 5]]), needle="symmetrisch")
        self.refuses("chol", np.zeros((2, 2)))

    def test_ldl(self):
        cases = [np.array([[0., 1], [1, 0]]), np.array([[2., 1, 0], [1, 0, 3], [0, 3, -1]]), np.zeros((3, 3)),
                 np.array([[1., 1], [1, 1]]), ONE, np.array([[0., 2, 1], [2, 0, 1], [1, 1, 0]])]
        cases.append(rnd(6, seed=1) + rnd(6, seed=1).T)
        C = rnd(5, seed=2, cplx=True)
        cases.append(C + H(C))
        C2 = rnd(5, 2, seed=3, cplx=True)
        cases.append(C2 @ H(C2))                                 # singulär, komplex
        for A in cases:
            d = M.DECOMPOSITIONS["ldl"](A)
            self.assertEqual(list(d), ["P", "L", "D"])
            self.close(d["P"] @ d["L"] @ d["D"] @ H(d["L"]) @ d["P"].T, A, 1e-10)
            self.close(np.diag(d["L"]), np.ones(A.shape[0]))
            self.close(d["L"], np.tril(d["L"]))
            self.close(d["D"], H(d["D"]), 1e-12)
            self.close(np.triu(d["D"], 2), np.zeros_like(d["D"]))
            self.close(F("ldl_P", A), d["P"])
            self.close(F("ldl_L", A), d["L"])
            self.close(F("ldl_D", A), d["D"])
            w, wd = np.linalg.eigvalsh(A), np.linalg.eigvalsh(d["D"])
            tol = 1e-9 * max(1.0, float(np.max(np.abs(w))))
            self.assertEqual(int(np.sum(w > tol)), int(np.sum(wd > tol)))
            self.assertEqual(int(np.sum(w < -tol)), int(np.sum(wd < -tol)))
        self.refuses("ldl_L", np.array([[1., 2], [3, 4]]))

    def test_qr(self):
        for A in (rnd(5, seed=1), TALL, WIDE, CPLX, ONE, SINGULAR, HILB):
            d = M.DECOMPOSITIONS["qr"](A)
            self.close(d["Q"] @ d["R"], A, 1e-12)
            self.unitary(d["Q"])
            self.assertEqual(d["Q"].shape, (A.shape[0], A.shape[0]))
            self.close(d["R"], np.triu(d["R"]))
            dg = np.diag(d["R"])
            self.assertTrue(np.all(np.abs(np.imag(dg)) < 1e-12) and np.all(np.real(dg) >= -1e-12))
            self.close(F("qr_Q", A), d["Q"])
            self.close(F("qr_R", A), d["R"])

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_svd(self):
        for A in (rnd(5, seed=1), TALL, WIDE, CPLX, ONE, SINGULAR):
            d = M.DECOMPOSITIONS["svd"](A)
            self.close(d["U"] @ d["S"] @ H(d["V"]), A, 1e-12)
            self.unitary(d["U"])
            self.unitary(d["V"])
            self.assertEqual(d["S"].shape, A.shape)
            self.close(np.diag(d["S"]), sl.svdvals(A), 1e-11)
            self.close(F("svd_U", A), d["U"])
            self.close(F("svd_S", A), d["S"])
            self.close(F("svd_V", A), d["V"])

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_schur_complex(self):
        for A in (rnd(8, seed=1), rnd(6, seed=2, cplx=True), DEFECTIVE, SIMILAR_DEF, SINGULAR, ONE, HILB, np.eye(3),
                  np.array([[0., 1], [-1, 0]]), np.diag(np.ones(5), 1), np.roll(np.eye(5), 1, axis=0)):
            d = M.DECOMPOSITIONS["schur"](A)
            self.close(d["U"] @ d["T"] @ H(d["U"]), A, 1e-11)
            self.unitary(d["U"])
            self.assertEqual(np.count_nonzero(np.tril(d["T"], -1)), 0)
            self.same_set(np.diag(d["T"]), np.diag(sl.schur(A.astype(complex), output="complex")[0]), 1e-4)
            self.close(F("schur_U", A), d["U"])
            self.close(F("schur_T", A), d["T"])

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_schur_real(self):
        for A in (rnd(9, seed=1), rnd(12, seed=9), DEFECTIVE, SIMILAR_DEF, SINGULAR, ONE, HILB,
                  np.array([[0., 1], [-1, 0]]), np.roll(np.eye(6), 1, axis=0), np.array([[1., 2], [3, 4]])):
            d = M.DECOMPOSITIONS["rschur"](A)
            T = d["T"]
            self.close(d["Q"] @ T @ d["Q"].T, A, 1e-11)
            self.unitary(d["Q"])
            self.assertEqual(np.count_nonzero(np.tril(T, -2)), 0)
            for k in range(A.shape[0] - 1):
                if T[k + 1, k] != 0:
                    if k + 2 < A.shape[0]:
                        self.assertEqual(T[k + 2, k + 1], 0)
                    a, b, c, e = T[k, k], T[k, k + 1], T[k + 1, k], T[k + 1, k + 1]
                    self.assertLess((a - e) ** 2 / 4 + b * c, 0)     # 2×2-Block nur für komplexe Paare
            self.same_set(np.linalg.eigvals(T), sl.eigvals(A), 1e-4)
            self.close(F("rschur_Q", A), d["Q"])
            self.close(F("rschur_T", A), T)
        self.refuses("rschur_T", CPLX)

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_hessenberg(self):
        for A in (rnd(7, seed=1), rnd(5, seed=2, cplx=True), DEFECTIVE, ONE, np.eye(4)):
            d = M.DECOMPOSITIONS["hess"](A)
            self.close(d["Q"] @ d["H"] @ H(d["Q"]), A, 1e-12)
            self.unitary(d["Q"])
            self.assertEqual(np.count_nonzero(np.tril(d["H"], -2)), 0)
            self.close(np.abs(np.diag(d["H"], -1)), np.abs(np.diag(sl.hessenberg(A), -1)), 1e-9)
            self.close(F("hess_Q", A), d["Q"])
            self.close(F("hess_H", A), d["H"])

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_polar(self):
        for A in (rnd(5, seed=1), TALL, WIDE, CPLX, ONE):
            d = M.DECOMPOSITIONS["polar"](A)
            Ur, Pr = sl.polar(A, side="right")
            Ul, Hl = sl.polar(A, side="left")
            self.close(d["U"], Ur, 1e-10)
            self.close(d["P"], Pr, 1e-10)
            self.close(d["H"], Hl, 1e-10)
            self.close(d["U"] @ d["P"], A, 1e-12)
            self.close(d["H"] @ d["U"], A, 1e-12)
            self.close(F("polar_U", A), d["U"])
            self.close(F("polar_P", A), d["P"])
            self.close(F("polar_H", A), d["H"])

    def test_eig(self):
        for A in (rnd(5, seed=1), rnd(4, seed=2, cplx=True), np.array([[0., 1], [-1, 0]]), ONE, SINGULAR,
                  np.eye(3), np.array([[2., 0], [1, 3]])):
            d = M.DECOMPOSITIONS["eig"](A)
            self.close(A @ d["V"], d["V"] @ d["D"], 1e-9)
            self.close(d["V"] @ d["D"] @ np.linalg.inv(d["V"]), A, 1e-8)
            self.close(F("eig_V", A), d["V"])
            self.close(F("eig_D", A), d["D"])
        S = HILB
        V = F("eig_V", S)
        self.unitary(V)
        self.refuses("eig_V", DEFECTIVE, needle="Jordan")
        self.refuses("eig_D", SIMILAR_DEF, needle="Jordan")
        self.refuses("eig_V", np.array([[0., 1], [0, 0]]))

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_jordan(self):
        cases = [DEFECTIVE, SIMILAR_DEF, ONE, np.zeros((3, 3)), np.eye(3), np.array([[0., 1], [0, 0]]),
                 np.array([[0., 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 1], [0, 0, 0, 0]]),
                 np.array([[5., 4, 2, 1], [0, 1, -1, -1], [-1, -1, 3, 0], [1, 1, -1, 2]]),
                 np.array([[2., 1, 0, 0], [0, 2, 0, 0], [0, 0, 2, 0], [1, 0, 0, 3]]),
                 np.array([[0.5, 1], [0, 0.5]]), np.array([[1 / 3, 1], [0, 1 / 3]])]
        for A in cases:
            d = M.DECOMPOSITIONS["jordan"](A)
            self.assertEqual(list(d), ["P", "J"])
            self.close(A @ d["P"], d["P"] @ d["J"], 1e-10)
            self.assertLess(np.linalg.cond(d["P"]), 1e8)
            self.close(F("jordan_J", A), d["J"])
            self.close(F("jordan_P", A), d["P"])
            exact = sp.Matrix([[sp.nsimplify(v, rational=True) for v in r] for r in A.tolist()])
            _P, Js = exact.jordan_form()
            self.assertEqual(blocks(np.asarray(Js.evalf(), dtype=complex)), blocks(d["J"]))

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_jordan_irrational_and_complex(self):
        for A in (np.array([[0., 2], [1, 0]]),                  # ±√2
                  np.array([[0., -1], [1, 0]]),                 # ±i
                  np.array([[1., 2, 0], [3, 4, 0], [0, 0, 7]]),
                  np.array([[0., -1, 1, 0], [1, 0, 0, 1], [0, 0, 0, -1], [0, 0, 1, 0]]),       # ±i, je ein 2er-Block
                  np.array([[1j, 1], [0, 1j]]),
                  np.array([[1 + 1j, 2], [0, 1 - 1j]])):
            d = M.DECOMPOSITIONS["jordan"](A)
            self.close(A @ d["P"], d["P"] @ d["J"], 1e-11)
            self.assertLess(np.linalg.cond(d["P"]), 1e8)
        J = M.DECOMPOSITIONS["jordan"](np.array([[0., -1, 1, 0], [1, 0, 0, 1], [0, 0, 0, -1], [0, 0, 1, 0]]))["J"]
        self.assertEqual(blocks(J), [(complex(0, -1), 2), (complex(0, 1), 2)])
        # gaußsche Einträge: i und −i dürfen verschiedene Blöcke haben
        B = np.array([[1j, 1, 0], [0, 1j, 0], [0, 0, -1j]])
        self.assertEqual(blocks(M.DECOMPOSITIONS["jordan"](B)["J"]), [(complex(0, -1), 1), (complex(0, 1), 2)])

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_smith(self):
        from sympy.matrices.normalforms import smith_normal_form
        cases = [[[2, 4, 4], [-6, 6, 12], [10, 4, 16]], [[1, 2], [3, 4], [5, 6]], [[0, 0], [0, 0]], [[6]],
                 [[2, 0], [0, 3]], [[4, 6, 8, 10], [2, 2, 2, 2]], [[-3]], [[12, 18], [30, 42]]]
        r = np.random.default_rng(1)
        cases += [r.integers(-9, 10, size=(4, 5)).tolist(), r.integers(-20, 20, size=(5, 5)).tolist()]
        for c in cases:
            A = np.array(c, dtype=float)
            Si, Ui, Vi = M._smith(c)                            # Identität exakt in ganzen Zahlen
            self.assertEqual((sp.Matrix(Ui) * sp.Matrix(c) * sp.Matrix(Vi)).tolist(), Si)
            self.assertIn(sp.Matrix(Ui).det(), (1, -1))
            self.assertIn(sp.Matrix(Vi).det(), (1, -1))
            d = M.DECOMPOSITIONS["smith"](A)
            self.assertEqual(list(d), ["U", "S", "V"])
            self.close(d["U"], np.array(Ui, float))
            self.close(d["V"], np.array(Vi, float))
            s = [int(v) for v in np.diag(d["S"])]
            off = d["S"].copy()
            off[np.arange(min(A.shape)), np.arange(min(A.shape))] = 0
            self.assertFalse(np.any(off))
            for a, b in zip(s, s[1:]):
                self.assertTrue((a == 0 and b == 0) or (a != 0 and b % a == 0), s)
            self.assertTrue(all(v >= 0 for v in s))
            ref = smith_normal_form(sp.Matrix(c), domain=sp.ZZ)
            self.assertEqual([abs(int(ref[i, i])) for i in range(min(A.shape))], s)
            self.close(F("smith_S", A), d["S"])
            self.close(F("smith_U", A), d["U"])
            self.close(F("smith_V", A), d["V"])

    def test_hermite(self):
        r = np.random.default_rng(2)
        cases = [np.array(c, float) for c in ([[2, 4], [3, 5]], [[0, 0], [0, 0]], [[6]], [[-4, 2, 7], [6, 3, 1]],
                                              [[1, 2], [3, 4], [5, 6]], [[0, 3], [0, 5]])]
        cases += [r.integers(-9, 10, size=(4, 4)).astype(float), r.integers(-9, 10, size=(3, 5)).astype(float)]
        for A in cases:
            d = M.DECOMPOSITIONS["hermite"](A)
            self.assertEqual(list(d), ["U", "H"])
            Hm = d["H"]
            self.close(d["U"] @ A, Hm, 1e-9)
            self.assertAlmostEqual(abs(np.linalg.det(d["U"])), 1, places=6)
            last = -1
            for row in Hm:
                nz = np.nonzero(row)[0]
                if nz.size == 0:
                    last = 10 ** 6
                    continue
                self.assertGreater(nz[0], last)
                last = nz[0]
                p = row[nz[0]]
                self.assertGreater(p, 0)
                above = Hm[:np.where((Hm == row).all(axis=1))[0][0], nz[0]]
                self.assertTrue(np.all((above >= 0) & (above < p)))
            T = np.eye(A.shape[0])                            # Eindeutigkeit: unimodulare Vorschaltung ändert H nicht
            if A.shape[0] > 1:
                T[0, 1] = 3
                T[1, 0] = 2
                T[1, 1] = 7
            self.close(M.DECOMPOSITIONS["hermite"](T @ A)["H"], Hm, 1e-9)
            self.close(F("hermite_H", A), Hm)
            self.close(F("hermite_U", A), d["U"])

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_frobenius(self):
        d = M.DECOMPOSITIONS["frobenius"](np.diag([2., 2, 3]))
        self.close(d["C"], [[2, 0, 0], [0, 0, -6], [0, 1, 5]])
        cases = [DEFECTIVE, SIMILAR_DEF, ONE, np.eye(3), np.zeros((2, 2)),
                 np.array([[0., 1, 0, 0], [0, 0, 0, 0], [0, 0, 0, 1], [0, 0, 0, 0]]),
                 np.array([[0., -1, 1, 0], [1, 0, 0, 1], [0, 0, 0, -1], [0, 0, 1, 0]]),
                 np.array([[1., 2, 0], [3, 4, 0], [0, 0, 7]]),
                 np.array([[5., 4, 2, 1], [0, 1, -1, -1], [-1, -1, 3, 0], [1, 1, -1, 2]]),
                 np.array([[1j, 1], [0, 1j]])]
        x = sp.Symbol("x")
        for A in cases:
            d = M.DECOMPOSITIONS["frobenius"](A)
            self.assertEqual(list(d), ["P", "C"])
            self.close(A @ d["P"], d["P"] @ d["C"], 1e-9)
            self.assertLess(np.linalg.cond(d["P"]), 1e12)
            self.close(F("charpoly", d["C"]), F("charpoly", A), 1e-9)
            self.close(F("minpoly", d["C"]), F("minpoly", A), 1e-9)
            self.close(F("frobenius_C", A), d["C"])
            self.close(F("frobenius_P", A), d["P"])
            # Teilbarkeit der Invariantenteiler
            polys = frobenius_blocks(d["C"], x)
            for a, b in zip(polys, polys[1:]):
                self.assertTrue(sp.rem(b, a, x, extension=[sp.I]) == 0, (a, b))

    def test_rankfact(self):
        for A in (SINGULAR, TALL, WIDE, ONE, np.array([[math.pi, 2 * math.pi], [math.e, 2 * math.e]]),
                  np.array([[1j, 2j], [1, 2]])):
            d = M.DECOMPOSITIONS["rankfact"](A)
            self.close(d["C"] @ d["F"], A, 1e-10)
            r = np.linalg.matrix_rank(A)
            self.assertEqual(d["C"].shape[1], r)
            self.assertEqual(d["F"].shape[0], r)
            self.close(F("rankfact_C", A), d["C"])
            self.close(F("rankfact_F", A), d["F"])
        self.refuses("rankfact_C", np.zeros((2, 2)))

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_qz(self):
        pairs = [(rnd(6, seed=1), rnd(6, seed=2)), (rnd(5, seed=3, cplx=True), rnd(5, seed=4, cplx=True)),
                 (np.array([[1., 2], [3, 4]]), np.array([[1., 0], [0, 0]])), (ONE, np.array([[2.]])),
                 (rnd(4, seed=5), np.diag([1., 0, 2, 0])), (np.eye(3), np.zeros((3, 3)))]
        for A, B in pairs:
            S, T, Q, Z = F("qz_S", A, B), F("qz_T", A, B), F("qz_Q", A, B), F("qz_Z", A, B)
            self.close(Q @ S @ H(Z), A, 1e-10)
            self.close(Q @ T @ H(Z), B, 1e-10)
            self.unitary(Q)
            self.unitary(Z)
            self.assertEqual(np.count_nonzero(np.tril(S, -1)), 0)
            self.assertEqual(np.count_nonzero(np.tril(T, -1)), 0)


def blocks(J):
    """Jordan-Blöcke als sortierte Liste (λ, Grösse)."""
    J = np.asarray(J, dtype=complex)
    n = J.shape[0]
    out = []
    k = 0
    while k < n:
        s = 1
        while k + s < n and abs(J[k + s - 1, k + s] - 1) < 1e-9 and abs(J[k + s, k + s] - J[k, k]) < 1e-9:
            s += 1
        z = J[k, k]
        out.append((complex(round(z.real, 8) + 0.0, round(z.imag, 8) + 0.0), s))
        k += s
    return sorted(out, key=lambda t: (t[0].real, t[0].imag, t[1]))


def frobenius_blocks(C, x):
    n = C.shape[0]
    out = []
    k = 0
    while k < n:
        e = k
        while e + 1 < n and C[e + 1, e] == 1:
            e += 1
        coeffs = [-sp.nsimplify(complex(v).real, rational=True) - sp.I * sp.nsimplify(complex(v).imag, rational=True)
                  for v in C[k:e + 1, e]]
        out.append(x ** (e - k + 1) + sum(c * x ** t for t, c in enumerate(coeffs)))
        k = e + 1
    return out


class TestSubspaces(Base):
    MATS = (SINGULAR, TALL, WIDE, ONE, np.zeros((2, 3)), CPLX, np.array([[1j, 2j], [1, 2]]),
            np.array([[math.pi, 2 * math.pi, 1], [math.e, 2 * math.e, 2]]))

    def proj(self, B):
        if B.shape[1] == 0:
            return np.zeros((B.shape[0], B.shape[0]))
        Q, _ = np.linalg.qr(B)
        return Q @ H(Q)

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_four_subspaces(self):
        for A in self.MATS:
            r = np.linalg.matrix_rank(A)
            m, n = A.shape
            N, C, R, L = F("nullspace", A), F("colspace", A), F("rowspace", A), F("leftnull", A)
            self.assertEqual(N.shape, (n, n - r))
            self.assertEqual(C.shape, (m, r))
            self.assertEqual(R.shape, (n, r))
            self.assertEqual(L.shape, (m, m - r))
            self.close(A @ N, np.zeros((m, n - r)), 1e-10)
            self.close(H(L) @ A, np.zeros((m - r, n)), 1e-10)
            self.close(self.proj(N), self.proj(sl.null_space(A)), 1e-8)
            self.close(self.proj(C), self.proj(sl.orth(A)), 1e-8)
            self.close(self.proj(R), self.proj(sl.orth(H(A))), 1e-8)
            self.close(self.proj(L), self.proj(sl.null_space(H(A))), 1e-8)

    def test_orthonormal_bases(self):
        for A in self.MATS:
            r = np.linalg.matrix_rank(A)
            m, n = A.shape
            for name, cols, dim in (("orth", r, m), ("onb_row", r, n), ("onb_null", n - r, n), ("onb_left", m - r, m)):
                B = F(name, A)
                self.assertEqual(B.shape, (dim, cols), name)
                if cols:
                    self.unitary(B)
            self.close(A @ F("onb_null", A), np.zeros((m, n - r)), 1e-10)
            self.close(H(F("onb_left", A)) @ A, np.zeros((m - r, n)), 1e-10)

    def test_gramschmidt(self):
        ctx = E.Ctx()
        Q = F("gramschmidt", SINGULAR, ctx=ctx)
        self.assertEqual(Q.shape, (3, 2))
        self.unitary(Q)
        self.assertTrue(ctx.notes)
        for A in (TALL, CPLX, HILB):
            Q = F("gramschmidt", A)
            self.unitary(Q, 1e-9)
            self.close(Q @ H(Q) @ A, A, 1e-9)
        self.assertEqual(F("gramschmidt", np.zeros((2, 2))).shape, (2, 0))


class TestSpectral(Base):
    @unittest.skipUnless(sp, "sympy fehlt")
    def test_charpoly(self):
        x = sp.Symbol("x")
        for A in (SINGULAR, DEFECTIVE, ONE, np.array([[0.5, 1], [2, 1 / 3]])):
            S = sp.Matrix([[sp.nsimplify(v, rational=True) for v in r] for r in A.tolist()])
            ref = [complex(c) for c in S.charpoly(x).all_coeffs()]
            self.close(F("charpoly", A).astype(complex), ref, 1e-13)
        p = F("charpoly", CPLX)
        self.close(F("polyvalm", p, CPLX), np.zeros((3, 3)), 1e-12)
        B = rnd(6, seed=1)                                      # nicht rational: numerisch
        ctx = E.Ctx()
        self.close(F("charpoly", B, ctx=ctx), np.poly(B), 1e-9)
        self.assertTrue(ctx.notes)

    def test_minpoly(self):
        self.close(F("minpoly", np.eye(3)), [1, -1])
        self.close(F("minpoly", DEFECTIVE), [1, -6, 12, -8])
        self.close(F("minpoly", np.diag([2., 2, 3])), [1, -5, 6])
        self.close(F("minpoly", np.zeros((2, 2))), [1, 0])
        self.close(F("minpoly", ONE), [1, -3])
        self.close(F("minpoly", np.array([[1j, 0], [0, 1j]])), [1, -1j])
        A = np.array([[5., 4, 2, 1], [0, 1, -1, -1], [-1, -1, 3, 0], [1, 1, -1, 2]])
        p = F("minpoly", A)
        self.close(F("polyvalm", p, A), np.zeros((4, 4)), 1e-10)
        self.assertLessEqual(p.size, 5)
        for d in range(1, p.size - 1):                          # kein Polynom kleineren Grades annulliert A
            powers = np.column_stack([np.linalg.matrix_power(A, k).ravel() for k in range(d + 1)])
            self.assertEqual(np.linalg.matrix_rank(powers), d + 1)

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_specrad_singvals(self):
        for A in (rnd(5, seed=1), CPLX, DEFECTIVE, ONE):
            self.assertAlmostEqual(F("specrad", A), float(np.max(np.abs(sl.eigvals(A)))), places=4)
        self.close(F("singvals", CPLX), sl.svdvals(CPLX))
        self.close(F("singvals", TALL), sl.svdvals(TALL))

    @unittest.skipUnless(sp, "sympy fehlt")
    def test_multiplicities(self):
        A = np.array([[2., 1, 0, 0], [0, 2, 0, 0], [0, 0, 2, 0], [0, 0, 0, 3]])
        self.close(F("eigmult", A), [[2, 3, 2], [3, 1, 1]])
        self.assertEqual(F("algmult", A, 2), 3.0)
        self.assertEqual(F("geomult", A, 2), 2.0)
        self.assertEqual(F("algmult", A, 5), 0.0)
        self.assertEqual(F("geomult", A, 5), 0.0)
        self.close(F("eigmult", np.array([[0., 2], [1, 0]])), [[-math.sqrt(2), 1, 1], [math.sqrt(2), 1, 1]])
        T = F("eigmult", np.array([[0., -1], [1, 0]]))
        self.close(T, [[-1j, 1, 1], [1j, 1, 1]])
        self.assertEqual(F("algmult", np.array([[0., -1], [1, 0]]), 1j), 1.0)
        Q = np.linalg.qr(rnd(4, seed=3))[0]                     # numerisch, nicht rational
        B = Q @ np.diag([1.5, 1.5, 2.7, 3.1]) @ Q.T
        ctx = E.Ctx()
        self.assertEqual(F("algmult", B, 1.5, ctx=ctx), 2.0)
        self.assertEqual(F("geomult", B, 1.5), 2.0)
        self.assertTrue(ctx.notes)

    def test_inertia(self):
        self.close(F("inertia", np.diag([1., 2, -3, 0, 0])), [2, 1, 2])
        self.assertEqual(F("signature", np.diag([1., 2, -3, 0, 0])), 1.0)
        for A in (rnd(5, seed=1) + rnd(5, seed=1).T, np.array([[0., 1], [1, 0]])):
            w = np.linalg.eigvalsh(A)
            self.close(F("inertia", A), [np.sum(w > 1e-9), np.sum(w < -1e-9), np.sum(abs(w) <= 1e-9)])
        C = np.array([[2., 1j], [-1j, 2]])
        self.close(F("inertia", C), [2, 0, 0])
        self.close(F("inertia", np.array([[1., 1j], [-1j, 1]])), [1, 0, 1])
        self.refuses("inertia", np.array([[1., 2], [3, 4]]))
        self.refuses("signature", np.array([[1., 2], [3, 4]]))

    def test_gershgorin(self):
        for A in (rnd(5, seed=1), CPLX):
            G = F("gershgorin", A)
            for z in np.linalg.eigvals(A):
                self.assertTrue(np.any(np.abs(z - G[:, 0]) <= np.real(G[:, 1]) + 1e-9))
        self.close(F("gershgorin", np.array([[1., 2], [-3, 4]])), [[1, 2], [4, 3]])

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_geig(self):
        for A, B in ((rnd(5, seed=1), rnd(5, seed=2)), (rnd(4, seed=3, cplx=True), rnd(4, seed=4, cplx=True)),
                     (np.array([[1., 2], [3, 4]]), np.array([[2., 0], [1, 1]])), (ONE, np.array([[2.]]))):
            self.same_set(F("geig", A, B), sl.eigvals(A, B), 1e-7)

    def test_geig_infinite(self):
        v = F("geig", np.array([[1., 2], [3, 4]]), np.array([[1., 0], [0, 0]]))
        self.assertTrue(np.isinf(v[-1]))
        self.assertAlmostEqual(float(np.real(v[0])), -0.5)
        A = np.eye(3)                                            # B nilpotent: alle drei unendlich, exakt
        w = F("geig", A, np.array([[0., 1, 0], [0, 0, 1], [0, 0, 0]]))
        self.assertTrue(np.all(np.isinf(w)))
        self.assertTrue(np.all(np.isinf(F("geig", np.eye(2), np.zeros((2, 2))))))
        R = rnd(4, seed=5)                                      # nicht rational, B singulär (QZ)
        B = R.copy()
        B[3] = B[2]
        z = F("geig", rnd(4, seed=6), B)
        self.assertEqual(int(np.sum(np.isinf(np.abs(z)))), 1)
        if sl is not None:
            ref = sl.eigvals(rnd(4, seed=6), B)
            self.same_set(z[:3], ref[np.isfinite(ref)], 1e-6)
        self.refuses("geig", np.array([[1., 0], [0, 0]]), np.array([[1., 0], [0, 0]]), needle="singulär")
        self.refuses("geig", np.eye(2), np.eye(3))

    def test_numrad(self):
        self.assertAlmostEqual(F("numrad", np.array([[0., 1], [0, 0]])), 0.5, places=9)
        self.assertAlmostEqual(F("numrad", np.array([[0., 2], [0, 0]])), 1.0, places=9)
        self.assertEqual(F("numrad", np.zeros((2, 2))), 0.0)
        self.assertEqual(F("numrad", np.array([[-3.]])), 3.0)
        D = np.diag([1., -5, 2j])
        self.assertAlmostEqual(F("numrad", D), 5, places=9)                 # normal: Spektralradius
        S = rnd(4, seed=1) + rnd(4, seed=1).T
        self.assertAlmostEqual(F("numrad", S), float(np.max(np.abs(np.linalg.eigvalsh(S)))), places=9)
        n = 5                                                    # Jordan-Block zu 0: cos(π/(n+1))
        self.assertAlmostEqual(F("numrad", np.diag(np.ones(n - 1), 1)), math.cos(math.pi / (n + 1)), places=8)
        for A in (rnd(6, seed=2), rnd(5, seed=3, cplx=True)):
            w = F("numrad", A)
            self.assertLessEqual(float(np.max(np.abs(np.linalg.eigvals(A)))), w + 1e-9)
            self.assertLessEqual(np.linalg.norm(A, 2) / 2, w + 1e-9)
            self.assertLessEqual(w, np.linalg.norm(A, 2) + 1e-9)
            th = np.linspace(0, 2 * np.pi, 20000)
            brute = float(np.max(M._fov_f(A, th)))
            self.assertLessEqual(brute, w + 1e-9)
            self.assertLess(w - brute, 1e-6)

    def test_fov(self):
        A = np.array([[0., 2], [0, 0]])                          # Kreis mit Radius 1
        p = F("fov", A, 36)
        self.assertEqual(p.size, 36)
        self.close(np.abs(p), np.ones(36), 1e-9)
        B = rnd(4, seed=1, cplx=True)
        w = F("numrad", B)
        self.assertLessEqual(float(np.max(np.abs(F("fov", B)))), w + 1e-9)
        self.refuses("fov", A, 2)

    def test_rayleigh(self):
        A = np.array([[2., 1], [1, 3]])
        w, V = np.linalg.eigh(A)
        self.assertAlmostEqual(F("rayleigh", A, V[:, 1]), w[1])
        self.assertAlmostEqual(F("rayleigh", np.array([[0, -1j], [1j, 0]]), np.array([1, 1j])), 1.0)
        self.assertAlmostEqual(abs(F("rayleigh", CPLX, np.array([1, 1j, 0])) - np.vdot([1, 1j, 0], CPLX @ [1, 1j, 0]) / 2), 0)
        self.refuses("rayleigh", A, np.zeros(2))
        self.refuses("rayleigh", A, np.ones(3))


class TestNorms(Base):
    def test_named(self):
        for A in (TALL, CPLX, rnd(4, seed=1), ONE):
            self.assertAlmostEqual(F("norm1", A), np.linalg.norm(A, 1))
            self.assertAlmostEqual(F("norm2", A), np.linalg.norm(A, 2))
            self.assertAlmostEqual(F("norminf", A), np.linalg.norm(A, np.inf))
            self.assertAlmostEqual(F("normfro", A), np.linalg.norm(A, "fro"))
            self.assertAlmostEqual(F("normmax", A), np.max(np.abs(A)))
            self.assertAlmostEqual(F("normnuc", A), np.linalg.norm(A, "nuc"))
            for p, ref in ((1, 1), (2, 2), (math.inf, np.inf), ("fro", "fro"), ("nuc", "nuc")):
                self.assertAlmostEqual(F("mnorm", A, p), np.linalg.norm(A, ref))
            self.assertAlmostEqual(F("mnorm", A, "max"), np.max(np.abs(A)))
        self.refuses("mnorm", TALL, 3)
        self.refuses("mnorm", TALL, "abc")

    def test_schatten_kyfan(self):
        s = np.linalg.svd(CPLX, compute_uv=False)
        self.assertAlmostEqual(F("schatten", CPLX, 3), float(np.sum(s ** 3) ** (1 / 3)))
        self.assertAlmostEqual(F("schatten", CPLX, 1), np.linalg.norm(CPLX, "nuc"))
        self.assertAlmostEqual(F("schatten", CPLX, 2), np.linalg.norm(CPLX, "fro"))
        self.assertAlmostEqual(F("schatten", CPLX, math.inf), s[0])
        self.assertEqual(F("schatten", np.zeros((2, 2)), 3), 0.0)
        self.refuses("schatten", CPLX, 0.5)
        self.assertAlmostEqual(F("kyfan", CPLX, 2), s[0] + s[1])
        self.assertAlmostEqual(F("kyfan", CPLX, 1), s[0])
        self.refuses("kyfan", CPLX, 4)

    def test_condp(self):
        A = rnd(4, seed=1)
        for p, ref in ((1, 1), (2, 2), (math.inf, np.inf), ("fro", "fro"), ("nuc", "nuc")):
            self.assertAlmostEqual(F("condp", A, p) / np.linalg.cond(A, ref), 1)
        self.assertAlmostEqual(F("condp", A, "max"), np.max(np.abs(A)) * np.max(np.abs(np.linalg.inv(A))))
        self.assertAlmostEqual(F("condp", TALL) / np.linalg.cond(TALL), 1)
        self.assertEqual(F("condp", SINGULAR), math.inf)
        self.assertEqual(F("condp", SINGULAR, 1), math.inf)
        self.refuses("condp", TALL, 1)

    def test_lognorm(self):
        for A in (rnd(4, seed=1), CPLX):
            h = 1e-7
            for p, ref in ((1, 1), (2, 2), (math.inf, np.inf)):
                est = (np.linalg.norm(np.eye(A.shape[0]) + h * A, ref) - 1) / h
                self.assertAlmostEqual(F("lognorm", A, p), est, places=4)
        self.refuses("lognorm", CPLX, "fro")


@unittest.skipUnless(sl, "scipy fehlt")
class TestMatrixFunctions(Base):
    NONSING = (rnd(5, seed=1) + 6 * np.eye(5), rnd(4, seed=2, cplx=True) + 5 * np.eye(4), DEFECTIVE, SIMILAR_DEF, ONE,
               np.array([[1., 1000], [0, 1]]), np.array([[0., 1], [-1, 0]]))

    def test_expm(self):
        cases = list(self.NONSING) + [rnd(6, seed=3) * 8, SINGULAR, np.zeros((3, 3)), np.array([[0., 1], [0, 0]]),
                                      np.array([[1., 1e6], [0, 2]]), rnd(3, seed=4) * 1e-5,
                                      np.array([[-49., 24], [-64, 31]]), np.diag(np.ones(5), 1)]
        for A in cases:
            ref = sl.expm(A)
            self.close(F("expm", A), ref, 1e-10)
        self.assertEqual(F("expm", rnd(3, seed=1)).dtype, float)
        self.close(F("expm", np.array([[0., 1], [0, 0]])), [[1, 1], [0, 1]], 1e-15)
        self.close(F("expm", np.array([[0., -math.pi], [math.pi, 0]])), -np.eye(2), 1e-13)
        self.refuses("expm", np.array([[1e5]]), needle="gross")

    def test_logm(self):
        for A in self.NONSING:
            if np.any(np.abs(np.imag(np.linalg.eigvals(A))) < 1e-7 * np.abs(np.linalg.eigvals(A)))\
                    and np.any(np.real(np.linalg.eigvals(A)) < 0):
                continue
            X = F("logm", A)
            self.close(X, sl.logm(A), 1e-7)
            self.close(F("expm", X), A, 1e-8)
        self.close(F("logm", np.eye(3)), np.zeros((3, 3)))
        self.assertEqual(F("logm", DEFECTIVE).dtype, float)
        self.close(F("logm", np.array([[0., 1], [-1, 0]])), [[0, math.pi / 2], [-math.pi / 2, 0]], 1e-12)
        self.refuses("logm", SINGULAR, needle="singulär")
        self.refuses("logm", np.array([[-1.]]), needle="negativen")
        self.refuses("logm", np.array([[-2., 1], [0, -2]]), needle="negativen")

    def test_sqrtm(self):
        for A in self.NONSING:
            X = F("sqrtm", A)
            self.close(X @ X, A, 1e-9)
            self.close(X, sl.sqrtm(A), 1e-7)
        self.assertEqual(F("sqrtm", DEFECTIVE).dtype, float)
        P = np.array([[1., 1], [1, 1]])                           # singulär, halbeinfach
        self.close(F("sqrtm", P), sl.sqrtm(P), 1e-9)
        Q = np.array([[1., 0, 1], [0, 0, 0], [0, 0, 0]])
        X = F("sqrtm", Q)
        self.close(X @ X, Q, 1e-12)
        self.close(F("sqrtm", np.zeros((2, 2))), np.zeros((2, 2)))
        self.refuses("sqrtm", np.array([[0., 1], [0, 0]]), needle="defekt")
        self.refuses("sqrtm", np.array([[-4.]]), needle="negativen")
        self.refuses("sqrtm", np.array([[-1., 0], [0, -1]]))

    def test_branch_cut_and_grading(self):
        S = np.array([[1., 2, 0], [0, 1, 3], [1, 0, 1]])
        A = S @ np.array([[-2., 1, 0], [0, -2, 1], [0, 0, -2]]) @ np.linalg.inv(S)     # defekt, Eigenwert −2
        self.refuses("logm", A, needle="negativen")
        self.refuses("sqrtm", A, needle="negativen")
        self.refuses("powm", A, 0.5, needle="negativen")
        B = np.array([[0., -2], [1, -3]])                        # Eigenwerte −1, −2, nicht dreieckig
        self.refuses("logm", B, needle="negativen")
        D = np.diag([1e-20, 1.0])                                # stark abgestuft, aber regulär
        self.close(F("sqrtm", D), np.diag([1e-10, 1.0]), 1e-15)
        self.close(F("logm", D), np.diag([math.log(1e-20), 0.0]), 1e-12)
        Q = np.linalg.qr(rnd(5, seed=1))[0]
        N = Q @ np.diag(np.ones(4), 1) @ Q.T                     # nilpotent mit Rauschen: keine Wurzel
        self.refuses("sqrtm", N)

    def test_powm(self):
        for A in self.NONSING:
            for p in (0.5, 1.5, -0.3, 2.25, -1.75):
                self.close(F("powm", A, p), sl.fractional_matrix_power(A, p), 1e-6)
        X = F("powm", DEFECTIVE, 1 / 3)
        self.close(X @ X @ X, DEFECTIVE, 1e-10)
        self.close(F("powm", DEFECTIVE, 3), np.linalg.matrix_power(DEFECTIVE, 3))
        self.close(F("powm", DEFECTIVE, -2), np.linalg.matrix_power(np.linalg.inv(DEFECTIVE), 2))
        self.close(F("powm", SINGULAR, 0), np.eye(3))
        P = np.array([[1., 1], [1, 1]])
        self.close(F("powm", P, 1.5), 2 ** 0.5 * P, 1e-10)
        self.refuses("powm", P, -0.5)
        self.refuses("powm", np.array([[0., 1], [0, 0]]), 0.5, needle="defekt")
        self.refuses("powm", np.array([[-1.]]), 0.5)

    def test_trig(self):
        for A in (rnd(5, seed=1), rnd(4, seed=2, cplx=True), DEFECTIVE, np.array([[0., 1], [0, 0]]), ONE, rnd(4, seed=3) * 20,
                  rnd(3, seed=4) * 1e-6):
            self.close(F("sinm", A), sl.sinm(A), 1e-9)
            self.close(F("cosm", A), sl.cosm(A), 1e-9)
            self.close(F("sinhm", A), sl.sinhm(A), 1e-9)
            self.close(F("coshm", A), sl.coshm(A), 1e-9)
            if np.linalg.norm(A) < 10:                          # sonst löscht sich die Identität numerisch aus
                S, C = F("sinm", A), F("cosm", A)
                self.close(S @ S + C @ C, np.eye(A.shape[0]), 1e-7)
        for A in (rnd(5, seed=1) * 0.3, DEFECTIVE * 0.2, np.array([[0.5]]), rnd(3, seed=5, cplx=True) * 0.4):
            self.close(F("tanm", A), sl.tanm(A), 1e-9)
        self.assertEqual(F("sinm", rnd(3, seed=1)).dtype, float)
        self.assertEqual(F("cosm", rnd(3, seed=1) * 5).dtype, float)
        self.refuses("tanm", np.array([[math.pi / 2]]))

    def test_polyvalm(self):
        p = np.array([2., -3, 0, 1])
        for A in (DEFECTIVE, CPLX, ONE):
            self.close(F("polyvalm", p, A), 2 * A @ A @ A - 3 * A @ A + np.eye(A.shape[0]))
        self.close(F("polyvalm", np.array([1j, 1]), np.eye(2)), (1 + 1j) * np.eye(2))
        self.refuses("polyvalm", p, TALL)


class TestGeneralizedInverses(Base):
    def drazin_ok(self, A, X, k):
        Ak = np.linalg.matrix_power(A, k)
        self.close(Ak @ X @ A, Ak, 1e-9)
        self.close(X @ A @ X, X, 1e-9)
        self.close(A @ X, X @ A, 1e-9)

    def test_drazin(self):
        N = np.array([[0., 1, 0], [0, 0, 1], [0, 0, 0]])
        self.close(F("drazin", N), np.zeros((3, 3)))
        A = np.array([[2., 0, 0, 0], [0, 3, 0, 0], [0, 0, 0, 1], [0, 0, 0, 0]])
        T = np.array([[1., 2, 0, 1], [0, 1, 3, 0], [1, 0, 1, 2], [0, 1, 0, 1]])
        B = T @ A @ np.linalg.inv(T)
        self.drazin_ok(A, F("drazin", A), 2)
        X = F("drazin", B)
        self.drazin_ok(B, X, 2)
        self.close(X, T @ np.diag([0.5, 1 / 3, 0, 0]) @ np.linalg.inv(T), 1e-8)
        self.close(F("drazin", DEFECTIVE), np.linalg.inv(DEFECTIVE))
        self.close(F("drazin", ONE), [[1 / 3]])
        self.close(F("drazin", np.zeros((2, 2))), np.zeros((2, 2)))
        C = np.array([[1j, 1, 0], [0, 0, 1], [0, 0, 0]])
        self.drazin_ok(C, F("drazin", C), 2)
        R = T * math.pi                                           # nicht rational
        Z = R @ A @ np.linalg.inv(R)
        self.drazin_ok(Z, F("drazin", Z), 2)
        self.refuses("drazin", TALL)

    def test_drazin_noisy_nilpotent(self):
        for seed in range(8):
            Q = np.linalg.qr(rnd(5, seed=seed))[0]              # nilpotent, aber mit Rundungsrauschen
            self.close(F("drazin", Q @ np.diag(np.ones(4), 1) @ Q.T), np.zeros((5, 5)), 1e-6)

    def test_group_inverse(self):
        A = np.array([[1., 1], [1, 1]])
        X = F("group_inverse", A)
        self.close(X, A / 4)
        self.close(A @ X @ A, A)
        self.close(X @ A @ X, X)
        self.close(A @ X, X @ A)
        self.close(F("group_inverse", DEFECTIVE), np.linalg.inv(DEFECTIVE))
        self.refuses("group_inverse", np.array([[0., 1], [0, 0]]), needle="Index")

    def test_left_right(self):
        for A in (TALL, np.array([[1j, 1], [2, 3], [1, 1j]])):
            self.close(F("leftinv", A) @ A, np.eye(2), 1e-12)
            self.close(A.conj().T @ A @ F("leftinv", A), A.conj().T, 1e-10)
        self.close(WIDE @ F("rightinv", WIDE), np.eye(2), 1e-12)
        self.refuses("leftinv", WIDE)
        self.refuses("rightinv", TALL)
        self.refuses("leftinv", np.array([[1., 2], [2, 4]]))

    def test_lstsq_minnorm(self):
        b = np.array([1., 2, 3, 5])
        self.close(F("lstsq", TALL, b), np.linalg.lstsq(TALL, b, rcond=None)[0], 1e-10)
        A = np.array([[1., 1], [1, 1], [2, 2]])
        c = np.array([1., 2, 3])
        self.close(F("lstsq", A, c), np.linalg.pinv(A) @ c, 1e-10)
        self.close(F("lstsq", CPLX, np.array([1., 1j, 2])), np.linalg.solve(CPLX, np.array([1., 1j, 2])), 1e-10)
        self.close(F("lstsq", TALL, np.column_stack([b, b])), np.column_stack([F("lstsq", TALL, b)] * 2), 1e-10)
        W = np.array([[1., 2, 3], [4, 5, 6]])
        rhs = np.array([1., 2])
        x = F("minnorm", W, rhs)
        self.close(W @ x, rhs, 1e-10)
        self.close(x, np.linalg.pinv(W) @ rhs, 1e-10)
        self.refuses("minnorm", A, c, needle="lstsq")
        self.refuses("lstsq", TALL, np.ones(2))


class TestEquations(Base):
    @unittest.skipUnless(sl, "scipy fehlt")
    def test_sylvester(self):
        for A, B, C in ((rnd(4, seed=1), rnd(3, seed=2), rnd(4, 3, seed=3)),
                        (rnd(3, seed=4, cplx=True), rnd(3, seed=5, cplx=True), rnd(3, seed=6, cplx=True)),
                        (DEFECTIVE, DEFECTIVE, SINGULAR), (ONE, np.array([[2.]]), np.array([[5.]]))):
            X = F("sylvester", A, B, C)
            self.close(A @ X + X @ B, C, 1e-10)
            self.close(X, sl.solve_sylvester(A, B, C), 1e-9)
        self.assertEqual(F("sylvester", DEFECTIVE, DEFECTIVE, SINGULAR).dtype, float)
        self.refuses("sylvester", np.eye(2), -np.eye(2), np.eye(2), needle="eindeutig")
        self.refuses("sylvester", np.eye(2), np.eye(3), np.eye(2))

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_lyapunov(self):
        for A, Q in ((rnd(4, seed=1) - 4 * np.eye(4), np.eye(4)), (rnd(3, seed=2, cplx=True) - 4 * np.eye(3), rnd(3, seed=3, cplx=True))):
            X = F("lyapunov", A, Q)
            self.close(A @ X + X @ H(A), Q, 1e-10)
            self.close(X, sl.solve_continuous_lyapunov(A, Q), 1e-9)
        X = F("lyapunov", rnd(3, seed=4) - 4 * np.eye(3), np.eye(3))
        self.close(X, X.T, 1e-14)
        self.refuses("lyapunov", np.array([[0., 1], [-1, 0]]), np.eye(2))

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_stein(self):
        for A, Q in ((rnd(4, seed=1) / 5, np.eye(4)), (rnd(3, seed=2, cplx=True) / 5, rnd(3, seed=3, cplx=True)), (DEFECTIVE / 4, SINGULAR)):
            X = F("dlyapunov", A, Q)
            self.close(A @ X @ H(A) - X + Q, np.zeros_like(Q), 1e-10)
            self.close(X, sl.solve_discrete_lyapunov(A, Q, method="direct"), 1e-8)
        self.refuses("dlyapunov", np.eye(2), np.eye(2), needle="eindeutig")

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_care(self):
        cases = [(rnd(4, seed=1), rnd(4, 2, seed=2), np.eye(4), np.eye(2)),
                 (np.array([[0., 1], [0, 0]]), np.array([[0.], [1]]), np.eye(2), np.array([[1.]])),
                 (rnd(3, seed=3, cplx=True), rnd(3, 2, seed=4, cplx=True), np.eye(3), np.eye(2)),
                 (np.array([[1.]]), np.array([[1.]]), np.array([[1.]]), np.array([[2.]]))]
        for A, B, Q, R in cases:
            X = F("care", A, B, Q, R)
            res = H(A) @ X + X @ A - X @ B @ np.linalg.solve(R, H(B)) @ X + Q
            self.close(res, np.zeros_like(Q), 1e-9)
            self.close(X, sl.solve_continuous_are(A, B, Q, R), 1e-7)
            self.assertTrue(np.all(np.linalg.eigvals(A - B @ np.linalg.solve(R, H(B)) @ X).real < 0))
        self.refuses("care", np.array([[0., 1], [-1, 0]]), np.zeros((2, 1)), np.zeros((2, 2)), np.array([[1.]]))
        self.refuses("care", np.eye(2), np.eye(2), np.eye(2), np.zeros((2, 2)), needle="singulär")
        self.refuses("care", np.eye(2), np.eye(3), np.eye(2), np.eye(2))

    @unittest.skipUnless(sl, "scipy fehlt")
    def test_dare(self):
        cases = [(rnd(4, seed=1), rnd(4, 2, seed=2), np.eye(4), np.eye(2)),
                 (np.array([[1., 1], [0, 1]]), np.array([[0.], [1]]), np.eye(2), np.array([[1.]])),
                 (np.array([[0., 1], [0, 0]]), np.array([[0.], [1]]), np.eye(2), np.array([[1.]])),     # A singulär
                 (rnd(3, seed=3, cplx=True), rnd(3, 2, seed=4, cplx=True), np.eye(3), np.eye(2)),
                 (np.array([[0.5]]), np.array([[1.]]), np.array([[1.]]), np.array([[1.]]))]
        for A, B, Q, R in cases:
            X = F("dare", A, B, Q, R)
            K = np.linalg.solve(R + H(B) @ X @ B, H(B) @ X @ A)
            res = H(A) @ X @ A - X - H(A) @ X @ B @ K + Q
            self.close(res, np.zeros_like(Q), 1e-8)
            self.close(X, sl.solve_discrete_are(A, B, Q, R), 1e-6)
            self.assertTrue(np.all(np.abs(np.linalg.eigvals(A - B @ K)) < 1))
        self.refuses("dare", np.eye(2), np.zeros((2, 1)), np.zeros((2, 2)), np.array([[1.]]))


class TestConstructors(Base):
    @unittest.skipUnless(sl, "scipy fehlt")
    def test_against_scipy(self):
        self.close(F("hilbert", 6), sl.hilbert(6))
        self.close(F("invhilbert", 10), sl.invhilbert(10, exact=True).astype(float))
        c, r = np.array([1., 2, 3]), np.array([1., 5, 6, 7])
        self.close(F("toeplitz", c, r), sl.toeplitz(c, r))
        z = np.array([1, 2j, 3])
        self.close(F("toeplitz", z), sl.toeplitz(z))
        self.close(F("hankel", c), sl.hankel(c))
        self.close(F("hankel", c, np.array([3., 4, 5])), sl.hankel(c, [3., 4, 5]))
        self.close(F("circulant", c), sl.circulant(c))
        p = np.array([2., -4, 6, 8])
        self.close(F("companion", p), sl.companion(p))
        for kind, name in (("symmetric", "sym"), ("lower", "lower"), ("upper", "upper")):
            self.close(F("pascal", 6, name), sl.pascal(6, kind=kind).astype(float))
        self.close(F("pascal", 4), sl.pascal(4).astype(float))

    def test_refusals(self):
        self.refuses("toeplitz", np.array([1., 2]), np.array([3., 4]))
        self.refuses("hankel", np.array([1., 2]), np.array([3., 4]))
        self.refuses("companion", np.array([0., 1]))
        self.refuses("companion", np.array([1.]))
        self.refuses("cauchy", np.array([1., 2]), np.array([2., 3]))
        self.refuses("pascal", 3, "abc")
        self.refuses("hilbert", 0)
        self.refuses("hilbert", 2.5)
        self.refuses("magic", 2)
        self.refuses("hadamard_matrix", 6)
        self.refuses("hadamard_matrix", 92, needle="Konstruktion")
        self.refuses("rotation3", np.zeros(3), 1.0)
        self.refuses("rotation3", np.ones(2), 1.0)
        self.refuses("rotation3", "w", 1.0)
        self.refuses("householder", np.zeros(3))
        self.refuses("givens", 3, 1, 1, 0.5)
        self.refuses("givens", 3, 1, 2)
        self.refuses("permmatrix", np.array([1., 1, 2]))
        self.refuses("permmatrix", np.array([1., 2, 4]))

    def test_invhilbert_identity(self):
        for n in (1, 2, 5, 9):
            self.close(F("hilbert", n) @ F("invhilbert", n), np.eye(n), 1e-3)

    def test_vandermonde_cauchy(self):
        x = np.array([1., 2, 3])
        self.close(F("vandermonde", x), np.vander(x, increasing=True))
        self.close(F("vandermonde", x, 2), [[1, 1], [1, 2], [1, 3]])
        self.assertAlmostEqual(np.linalg.det(F("vandermonde", x)), 2.0)
        y = np.array([-1., -2, 5])
        C = F("cauchy", x, y)
        self.assertAlmostEqual(C[1, 2], 1 / (2 - 5))
        self.assertEqual(F("cauchy", np.arange(1., 3), y).shape, (2, 3))

    def test_rosser(self):
        A = F("rosser")
        self.close(A, A.T)
        k = math.sqrt(10405)
        s = math.sqrt(26)
        ref = sorted([-10 * k, 0, 510 - 100 * s, 1000, 1000, 510 + 100 * s, 1020, 10 * k])
        self.close(np.sort(np.linalg.eigvalsh(A)), np.array(ref), 1e-9)

    def test_magic(self):
        for n in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 21, 22):
            X = F("magic", n)
            total = n * (n * n + 1) / 2
            self.assertEqual(sorted(X.ravel().tolist()), [float(v) for v in range(1, n * n + 1)], n)
            self.close(X.sum(axis=0), np.full(n, total))
            self.close(X.sum(axis=1), np.full(n, total))
            self.assertEqual(np.trace(X), total, n)
            self.assertEqual(np.trace(np.fliplr(X)), total, n)

    def test_hadamard_matrix(self):
        for n in (1, 2, 4, 8, 12, 16, 20, 24, 28, 32, 36, 44, 48, 60, 64, 108):
            X = F("hadamard_matrix", n)
            self.assertTrue(set(np.unique(X)) <= {-1.0, 1.0})
            self.close(X @ X.T, n * np.eye(n))

    def test_rotations(self):
        self.close(F("rotation2", math.pi / 2), [[0, -1], [1, 0]], 1e-15)
        deg = E.Ctx(angle="deg")
        self.close(F("rotation2", 90, ctx=deg), [[0, -1], [1, 0]], 1e-15)
        self.close(F("rotation3", "z", 90, ctx=deg), [[0, -1, 0], [1, 0, 0], [0, 0, 1]], 1e-15)
        self.close(F("rotation3", np.array([1., 0, 0]), math.pi / 2), [[1, 0, 0], [0, 0, -1], [0, 1, 0]], 1e-15)
        ax = np.array([1., 2, 3])
        R = F("rotation3", ax, 0.7)
        self.unitary(R, 1e-14)
        self.assertAlmostEqual(np.linalg.det(R), 1)
        self.close(R @ ax, ax, 1e-14)
        self.assertAlmostEqual(np.trace(R), 1 + 2 * math.cos(0.7))
        if sl is not None:
            K = np.array([[0, -3, 2], [3, 0, -1], [-2, 1, 0]]) / math.sqrt(14)
            self.close(R, sl.expm(0.7 * K), 1e-13)
        self.close(F("rotation3", "x", 1.0), F("rotation3", np.array([2., 0, 0]), 1.0))
        self.close(F("rotation3", "y", 1.0), F("rotation3", np.array([0., 5, 0]), 1.0))

    def test_householder_givens(self):
        v = np.array([1., 2, 2])
        P = F("householder", v)
        self.close(P @ v, -v)
        self.close(P @ P, np.eye(3))
        w = np.array([1j, 2])
        Q = F("householder", w)
        self.close(Q @ w, -w)
        self.unitary(Q)
        G = F("givens", 3.0, 4.0)
        self.close(G @ [3, 4], [5, 0], 1e-14)
        self.assertEqual(G.dtype, float)
        Gc = F("givens", 1j, 1.0)
        self.close(Gc @ [1j, 1], [math.sqrt(2), 0], 1e-14)
        Gn = F("givens", 4, 1, 3, 0.4)
        self.unitary(Gn, 1e-14)
        self.assertAlmostEqual(Gn[0, 2], math.sin(0.4))
        self.assertAlmostEqual(Gn[2, 0], -math.sin(0.4))
        self.close(F("givens", 2, 1, 2, 90, ctx=E.Ctx(angle="deg")), [[0, 1], [-1, 0]], 1e-15)

    def test_perm_commutation_family(self):
        P = F("permmatrix", np.array([3., 1, 2]))
        self.close(P @ SINGULAR, SINGULAR[[2, 0, 1]])
        A = rnd(2, 3, seed=1)
        K = F("commutation", 2, 3)
        self.close(K @ F("vec", A), F("vec", A.T))
        self.close(F("commutation", 3).shape and F("commutation", 3) @ F("commutation", 3), np.eye(9))
        S = rnd(4, seed=2)
        S = S + S.T
        self.close(F("duplication", 4) @ F("vech", S), F("vec", S))
        self.close(F("elimination", 4) @ F("vec", S), F("vech", S))
        B = rnd(4, seed=3)
        self.close(F("elimination", 4) @ F("vec", B), F("vech", B))
        self.close(F("elimination", 4) @ F("duplication", 4), np.eye(10))

    def test_block_symplectic(self):
        self.close(F("jordan_block", 2, 3), [[2, 1, 0], [0, 2, 1], [0, 0, 2]])
        self.close(F("jordan_block", 1j, 1), [[1j]])
        J = F("symplectic_J", 2)
        self.close(J @ J, -np.eye(4))
        self.close(J.T, -J)


class TestZZCoverage(unittest.TestCase):
    """Läuft zuletzt: jede Funktion muss oben wenigstens einmal aufgerufen worden sein."""

    @unittest.skipUnless(sl and sp, "scipy oder sympy fehlt")
    def test_every_function_exercised(self):
        self.assertEqual(sorted(set(M.FUNCTIONS) - USED), [])


if __name__ == "__main__":
    unittest.main()
