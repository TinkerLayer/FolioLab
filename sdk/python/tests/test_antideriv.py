"""Integrale ohne Grenzen: jede Stammfunktion wird hier unabhängig gegen den Integranden abgeleitet."""
import math
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from labcalc import antideriv as A           # noqa: E402
from labcalc import expr as E                # noqa: E402

try:
    import sympy  # noqa: F401
    HAS_SYMPY = True
except ImportError:
    HAS_SYMPY = False


def anti(src, x="x", angle="rad"):
    return A.antiderivative(E.parse(src), x, angle)


def value(node, x, angle="rad", **names):
    return float(E.evaluate(node, E.Ctx(names=names, angle=angle), {"x": x}))


@unittest.skipUnless(HAS_SYMPY, "SymPy fehlt")
class Antiderivatives(unittest.TestCase):
    def assert_primitive(self, src, points, angle="rad", **names):
        F, _ = anti(src, angle=angle)
        f = E.parse(src)
        for p in points:
            h = 1e-5 * max(1.0, abs(p))
            slope = (value(F, p + h, angle, **names) - value(F, p - h, angle, **names)) / (2 * h)
            self.assertAlmostEqual(slope, value(f, p, angle, **names), places=4, msg=f"{src} bei {p}")

    def test_textbook_forms(self):
        for src, at, want in [("x^2", 3, 9), ("1/x", -2, math.log(2)), ("cos(x)", 0.5, math.sin(0.5)), ("exp(x)", 1, math.e),
                              ("1/(x^2+1)", 1, math.pi / 4), ("ln(x)", 1, -1)]:
            self.assertAlmostEqual(value(anti(src)[0], at), want, places=9, msg=src)

    def test_derivative_returns_the_integrand(self):
        for src, pts in [("x^3 - 2*x + 1", (-2, 0.5, 3)), ("sin(x)*cos(x)", (0.3, 1.2)), ("x*exp(-x^2)", (-1, 0.7)),
                         ("sqrt(1-x^2)", (-0.5, 0.6)), ("tan(x)", (0.4, 2.2)), ("abs(x)", (-1.5, 2.0)),
                         ("(2*x+1)/(x^2+x+1)", (-3, 2))]:
            self.assert_primitive(src, pts)

    def test_parameters_stay_symbols(self):
        self.assert_primitive("a*x^2 + b", (1.0, 2.0), a=3.0, b=-1.0)

    def test_condition_on_a_parameter_is_named(self):
        F, notes = anti("x^n")
        self.assertAlmostEqual(value(F, 2.0, n=2.0), 8 / 3)
        self.assertTrue(any("n ≠ -1" in de for de, _ in notes))

    def test_degree_mode(self):
        self.assert_primitive("sin(x)", (30.0, 75.0), angle="deg")

    def test_denominator_without_closed_roots(self):
        src = "(2*x^3+5*x^2+4*x+1)/(x^4+2*x^3+3*x^2+24*x)"
        F, notes = anti(src)
        self.assertTrue(any("numerisch" in de for de, _ in notes))
        self.assert_primitive(src, (-5.0, -1.0, 0.7, 4.0))
        exact = E.evaluate(E.parse(f"integral({src}, x, 1, 3)"), E.Ctx())
        self.assertAlmostEqual(value(F, 3.0) - value(F, 1.0), float(exact), places=7)

    def test_no_elementary_result_is_refused(self):
        with self.assertRaises(A.AntiderivError) as c:
            anti("sin(x)/x")
        self.assertIn("Si", str(c.exception))

    def test_variable_is_never_guessed(self):
        self.assertEqual(A.var_of(E.parse("t^2")), "t")
        self.assertEqual(A.var_of(E.parse("a*x"), known={"a"}), "x")
        with self.assertRaises(A.AntiderivError):
            A.var_of(E.parse("a*x"))

    def test_evaluated_inside_a_function(self):
        ctx = E.Ctx(funcs={"F": (["t"], E.parse("integral(t^2, t)"))})
        self.assertAlmostEqual(float(E.evaluate(E.parse("F(3)", ctx.callables()), ctx)), 9)

    def test_definite_integrals_are_unchanged(self):
        self.assertAlmostEqual(float(E.evaluate(E.parse("integral(x^2, x, 0, 3)"), E.Ctx())), 9, places=9)
        with self.assertRaises(E.CalcError):
            E.evaluate(E.parse("integral(x^2, x, 1)"), E.Ctx())

    def test_check_rejects_a_wrong_result(self):
        self.assertEqual(A._check(E.parse("x"), E.parse("x^3"), "x", "rad", set()), "bad")
        self.assertEqual(A._check(E.parse("x"), E.parse("x^2/2"), "x", "rad", set()), "ok")
        self.assertTrue(np.isfinite(value(anti("x")[0], 2.0)))


if __name__ == "__main__":
    unittest.main()
