"""Transponieren mit ^T und ^H, Matrixfunktionen neben gleichnamigen Variablen, korrigierte Grundfunktionen."""
import unittest

import numpy as np

from labcalc import expr as E
from labcalc import solve as SV


def calc(src, **names):
    ctx = E.Ctx(names={k: np.asarray(v, dtype=complex if np.iscomplexobj(v) else float) if isinstance(v, list) else v
                       for k, v in names.items()}, complex_ok=True)
    return E.evaluate(E.parse(src, ctx.callables()), ctx), ctx


A = [[1, 2, 3], [4, 5, 6]]
Z = [[1, 2], [3, 4]]


class Transpose(unittest.TestCase):
    def test_matrix(self):
        r, _ = calc("A^T", A=A)
        np.testing.assert_array_equal(r, np.array(A).T)

    def test_product_and_double(self):
        r, _ = calc("A^T*A", A=A)
        np.testing.assert_array_equal(r, np.array(A).T @ np.array(A))
        r, _ = calc("Z^T^T", Z=Z)
        np.testing.assert_array_equal(r, Z)
        r, _ = calc("(Z*Z^T)^T", Z=Z)
        np.testing.assert_array_equal(r, np.array(Z) @ np.array(Z).T)

    def test_hermitian(self):
        C = [[1 + 2j, 3], [4j, 5]]
        r, _ = calc("C^H", C=C)
        np.testing.assert_array_equal(r, np.conj(np.array(C)).T)
        r, _ = calc("C^T", C=C)
        np.testing.assert_array_equal(r, np.array(C).T)

    def test_scalar_power_stays(self):
        r, _ = calc("2^T", T=3.0)
        self.assertEqual(float(r), 8.0)

    def test_list_power_stays_when_T_is_a_value(self):
        r, _ = calc("t^T", t=[0.0, 1.0, 2.0], T=2.0)
        np.testing.assert_array_equal(r, [0, 1, 4])

    def test_matrix_wins_with_note(self):
        r, ctx = calc("Z^T", Z=Z, T=3.0)
        np.testing.assert_array_equal(r, np.array(Z).T)
        self.assertTrue(any("mpow" in n for n in ctx.notes))

    def test_vectors_are_columns(self):
        v, w = [1.0, 2.0, 3.0], [4.0, 5.0, 6.0]
        r, _ = calc("v^T*w", v=v, w=w)
        self.assertEqual(float(r), 32.0)
        r, _ = calc("v*w^T", v=v, w=w)
        np.testing.assert_array_equal(r, np.outer(v, w))

    def test_free_names(self):
        ctx = E.Ctx(names={"A": np.array(Z, float)})
        self.assertEqual(SV.free_names(E.parse("A^T*x", ctx.callables()), ctx), ["x"])

    def test_units_pass_through(self):
        self.assertEqual(E.dims_of(E.parse("A^T"), {"A": (1, 0, 0, 0, 0, 0, 0)}), (1, 0, 0, 0, 0, 0, 0))


class NamesNextToFunctions(unittest.TestCase):
    def test_variable_named_like_function(self):
        r, _ = calc("perm(2)", perm=3.0)
        self.assertEqual(float(r), 6.0)

    def test_function_without_variable(self):
        r, _ = calc("perm(Z)", Z=Z)
        self.assertEqual(float(r), 10.0)

    def test_not_reserved(self):
        for n in ("perm", "ref", "vec", "inertia", "signature", "magic"):
            self.assertNotIn(n, E.BUILTINS)
            self.assertIn(n, E.MATFUNCS)

    def test_own_function_wins(self):
        st = E.split_statement("perm(x) = x + 1")
        self.assertEqual(st[0], "func")


class CorrectedBasics(unittest.TestCase):
    def test_norm_2_is_spectral(self):
        r, _ = calc("norm(Z, 2)", Z=Z)
        self.assertAlmostEqual(float(r), np.linalg.norm(np.array(Z, float), 2), 12)
        r, _ = calc("norm(Z)", Z=Z)
        self.assertAlmostEqual(float(r), np.linalg.norm(np.array(Z, float), "fro"), 12)

    def test_integer_det_exact(self):
        r, _ = calc("det(Z)", Z=Z)
        self.assertEqual(float(r), -2.0)
        r, _ = calc("det(M)", M=[[100000001.0, 100000000.0], [100000000.0, 99999999.0]])
        self.assertEqual(float(r), -1.0)
        r, _ = calc("det(M)", M=[[0.0, 1.0], [1.0, 0.0]])
        self.assertEqual(float(r), -1.0)
        r, _ = calc("det(M)", M=[[1.0, 2.0], [2.0, 4.0]])
        self.assertEqual(float(r), 0.0)

    def test_integer_det_against_numpy(self):
        rng = np.random.default_rng(3)
        for n in range(1, 7):
            for _ in range(10):
                M = rng.integers(-5, 6, (n, n)).astype(float)
                r, _ctx = calc("det(M)", M=M.tolist())
                self.assertAlmostEqual(float(r), float(np.linalg.det(M)), 6)

    def test_rref_relative(self):
        r, _ = calc("rref(M)", M=[[1e-13, 0.0], [0.0, 1.0]])
        np.testing.assert_array_almost_equal(r, np.eye(2))

    def test_eig_keeps_small_imaginary(self):
        r, _ = calc("eig(M)", M=[[0.0, 1e-13], [-1e-13, 0.0]])
        self.assertAlmostEqual(abs(np.imag(r)).max(), 1e-13, 20)

    def test_complex_svd_pinv_cond(self):
        C = [[1j, 0.0], [0.0, 2.0]]
        r, _ = calc("svd(C)", C=C)
        np.testing.assert_array_almost_equal(sorted(r), [1, 2])
        r, _ = calc("cond(C)", C=C)
        self.assertAlmostEqual(float(r), 2.0)
        r, _ = calc("pinv(C)", C=C)
        np.testing.assert_array_almost_equal(r, np.linalg.inv(np.array(C)))


if __name__ == "__main__":
    unittest.main()
