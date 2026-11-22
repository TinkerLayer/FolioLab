"""Variablen einer Matrix für eine gewählte Eigenschaft: bekannte Lösungen, Unmöglichkeit, Gegenprobe durch Probieren."""
import itertools
import unittest

from labcalc import expr as E
from labcalc import matprops as P

try:
    from labcalc import matsolve as S
    HAS = S.available()
except ImportError:
    S, HAS = None, False


def vals(sol):
    return {k: v["text"] for k, v in sol["values"].items()}


def num(x):
    return int(x) if x == int(x) else float(x)


@unittest.skipUnless(HAS, "SymPy fehlt")
class KnownAnswers(unittest.TestCase):
    def test_singular(self):
        r = S.solve([["a", 2], [3, 4]], "singular")
        self.assertEqual(r["status"], "solved")
        self.assertEqual(vals(r["solutions"][0]), {"a": "3/2"})

    def test_symmetric_keeps_free_variable(self):
        r = S.solve([[1, "a"], [3, "b"]], "symmetric")
        self.assertEqual(vals(r["solutions"][0]), {"a": "3"})
        self.assertEqual(r["solutions"][0]["free"], ["b"])

    def test_idempotent_diagonal_has_four_solutions(self):
        r = S.solve([["a", 0], [0, "b"]], "idempotent")
        got = {tuple(sorted(vals(s).items())) for s in r["solutions"]}
        want = {(("a", x), ("b", y)) for x in "01" for y in "01"}
        self.assertEqual(got, want)

    def test_positive_definite_interval(self):
        r = S.solve([["a", 1], [1, 2]], "positive_definite")
        self.assertEqual(r["status"], "solved")
        self.assertIn("(1/2, ∞)", r["solutions"][0]["conditions"][0]["text"])

    def test_nilpotent(self):
        r = S.solve([["a", 1], [0, "b"]], "nilpotent")
        self.assertEqual(vals(r["solutions"][0]), {"a": "0", "b": "0"})

    def test_defective_needs_nonzero(self):
        r = S.solve([[1, "a"], [0, 1]], "defective")
        self.assertEqual(r["status"], "solved")
        self.assertEqual(r["solutions"][0]["conditions"][0]["text"], "a ≠ 0")

    def test_rotation_holds_for_all_angles(self):
        self.assertEqual(S.solve([["cos(t)", "-sin(t)"], ["sin(t)", "cos(t)"]], "rotation")["status"], "always")

    def test_rotation_identity_angle(self):
        r = S.solve([["cos(t)", "-sin(t)"], ["sin(t)", "cos(t)"]], "identity")
        self.assertEqual(r["status"], "solved")
        self.assertAlmostEqual(r["solutions"][0]["values"]["t"]["num"], 0.0)

    def test_complex_domain(self):
        r = S.solve([["a", 0], [0, 1]], "unitary", domain="complex")
        self.assertEqual(r["status"], "solved")
        self.assertIn("a_re ∈ [-1, 1]", r["solutions"][0]["conditions"][0]["text"])

    def test_every_solution_is_rechecked(self):
        r = S.solve([["a", "b"], ["b", "a"]], "orthogonal")
        self.assertEqual(len(r["solutions"]), 4)
        for s in r["solutions"]:
            self.assertEqual(P.check(s["matrix"], "orthogonal")["state"], "yes")

    def test_no_variables(self):
        self.assertEqual(S.solve([[1, 0], [0, 1]], "identity")["status"], "always")
        self.assertEqual(S.solve([[1, 2], [0, 1]], "identity")["status"], "impossible")


@unittest.skipUnless(HAS, "SymPy fehlt")
class Impossible(unittest.TestCase):
    def test_fixed_entry(self):
        self.assertEqual(S.solve([["a", 1], [0, "a"]], "identity")["status"], "impossible")

    def test_no_real_root(self):
        r = S.solve([["a", 2], [0, "b"]], "orthogonal")
        self.assertEqual(r["status"], "impossible")
        self.assertIn("sum of squares", r["reason"]["en"])

    def test_sign_conditions(self):
        self.assertEqual(S.solve([["a", 1], [1, "-a"]], "positive_definite")["status"], "impossible")

    def test_shape(self):
        r = S.solve([["a", 1, 2], [0, "a", 3]], "symmetric")
        self.assertEqual(r["status"], "impossible")
        self.assertIn("size", r["reason"]["en"])

    def test_each_alone_but_not_together(self):
        r = S.solve([["a", "b"], ["b", "a"]], ["orthogonal", "singular"])
        self.assertEqual(r["status"], "impossible")
        self.assertEqual(set(r["alone"].values()), {"solved"})
        self.assertIn("not all at once", r["reason"]["en"])

    def test_unknown_goal_refused(self):
        with self.assertRaises(E.CalcError):
            S.solve([["a"]], "no_such_property")


@unittest.skipUnless(HAS, "SymPy fehlt")
class AgainstBruteForce(unittest.TestCase):
    """„unmöglich“, „immer“ und „vollständig“ dürfen dem Durchprobieren kleiner Werte nie widersprechen."""
    TEMPLATES = ([["a", 1], [1, "b"]], [["a", "b"], ["-b", "a"]], [["a", 0], ["b", 1]])
    GOALS = ("singular", "regular", "symmetric", "idempotent", "involutory", "nilpotent", "unipotent", "orthogonal",
             "rotation", "reflection", "normal", "positive_definite", "positive_semidefinite", "indefinite",
             "row_stochastic", "z_matrix", "m_matrix", "sdd_row", "wdd_row", "defective", "diagonalizable",
             "real_diagonalizable", "hurwitz_stable", "schur_stable", "real_spectrum", "permutation", "binary",
             "rank_one", "toeplitz", "circulant", "householder", "symplectic", "copositive", "p_matrix")

    @staticmethod
    def member(p, pt):
        sp = S.sp
        try:
            for k, v in p.values.items():
                if sp.simplify(v.subs(pt) - pt[k]) != 0:
                    return False
            return all(sp.N(x.subs(pt)) > 0 for x in p.gt) and all(sp.N(x.subs(pt)) >= 0 for x in p.ge) \
                and all(sp.N(x.subs(pt)) != 0 for x in p.ne)
        except (TypeError, ZeroDivisionError):
            return False

    def test_grid(self):
        sp = S._need()
        grid = [-2, -1, 0, sp.Rational(1, 2), 1, 2]
        for T in self.TEMPLATES:
            M, syms = S.parse_cells(T)
            names = sorted(syms)
            pts = []
            for vs in itertools.product(grid, repeat=len(names)):
                pt = dict(zip([syms[k] for k in names], vs))
                pts.append((pt, [[num(x) if x.is_Integer else float(x) for x in M.subs(pt).row(i)]
                                 for i in range(M.rows)]))
            for g in self.GOALS:
                with self.subTest(goal=g, template=T):
                    truth = [(pt, P.check(A, g)["state"] == "yes") for pt, A in pts]
                    keep = []
                    st = S.solve(T, g, keep=keep)["status"]
                    if st == "impossible":
                        self.assertFalse(any(y for _, y in truth))
                    if st == "always":
                        self.assertTrue(all(y for _, y in truth))
                    if st == "solved":
                        for pt, y in truth:
                            self.assertEqual(any(self.member(p, pt) for p in keep), y, str(pt))

    def test_every_property_answers(self):
        ok = {"always", "solved", "example", "impossible", "undetermined"}
        for g in (p["id"] for gr in P.CATALOG for p in gr["props"]):
            with self.subTest(goal=g):
                r = S.solve([["a", 1], [0, "b"]], g, limit_s=4)
                self.assertIn(r["status"], ok)
                if r["status"] in ("solved", "example"):
                    self.assertEqual(P.check(r["solutions"][0]["matrix"], g)["state"], "yes")


@unittest.skipUnless(HAS, "SymPy fehlt")
class Guarded(unittest.TestCase):
    def test_runs_in_own_process(self):
        r = S.solve_guarded({"cells": [["a", 2], [3, 4]], "goals": ["singular"]})
        self.assertEqual(r["status"], "solved")

    def test_error_comes_back(self):
        with self.assertRaises(E.CalcError):
            S.solve_guarded({"cells": [["a", 2], [3]], "goals": ["singular"]})


if __name__ == "__main__":
    unittest.main()
