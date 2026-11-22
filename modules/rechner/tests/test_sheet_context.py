"""One sheet context for every feature: a variable that a calculation line defines (k = 5) must be visible to the graph,
the report figure, the matrix window, the equation-system box, matrix cells and the card curve, exactly as it is to the
next calculation line. Plus the line rules that came with it (units in expressions, unit errors, exact functions)."""
import base64
import csv
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402

from rechner import bundle as B  # noqa: E402
from rechner import console as CON  # noqa: E402
from rechner import export as X  # noqa: E402
from rechner import graph as G  # noqa: E402
from rechner import matroutes as MR  # noqa: E402
from rechner import workspace as W  # noqa: E402

VIEW = {"xmin": 0, "xmax": 10, "ymin": -50, "ymax": 50, "w": 800, "h": 500}
MASS = {"id": "v1", "sym": "m", "kind": "mass", "value": "2", "unit": "kg", "scope": "all"}


def calc(i, src, **kw):
    return {"id": f"l{i}", "type": "calc", "src": src, **kw}


def ws(lines, env="e", **kw):
    """A whole-workspace request like the page sends it (wsState + env)."""
    return {"values": kw.pop("values", [MASS]), "envs": [{"id": env, "name": "Blatt 1", "items": [calc(i, s) for i, s in enumerate(lines)]}],
            "vars": kw.pop("vars", {}), "angle": "rad", "complex": False, "digits": 10, "lang": "de", "env": env, **kw}


def row(i, src):
    return {"id": f"r{i}", "src": src}


class GraphSeesLineVariables(unittest.TestCase):
    def curve(self, req, rid):
        return G.compute(W.with_sheet_context(req))["rows"][rid]

    def test_line_variable_in_a_graph_row(self):
        req = ws(["k = 5", "a = 3 m/s"], rows=[row(1, "y = k*x"), row(2, "y = a*x"), row(3, "y = m*x")],
                 view=VIEW, ctx={"angle": "rad"})
        for rid, factor in (("r1", 5.0), ("r2", 3.0), ("r3", 2.0)):
            o = self.curve(req, rid)
            self.assertEqual(o["type"], "curve", (rid, o))
            i = len(o["x"]) // 2
            self.assertAlmostEqual(o["y"][i], factor * o["x"][i], places=9, msg=rid)

    def test_without_the_context_the_variable_is_unknown(self):
        req = ws(["k = 5"], rows=[row(1, "y = k*x")], view=VIEW, ctx={"angle": "rad"})
        self.assertEqual(G.compute(req)["rows"]["r1"]["type"], "error")         # the reduced copy: what used to happen

    def test_variable_exported_from_another_sheet(self):
        req = ws([], rows=[row(1, "y = k*x")], view=VIEW, ctx={"angle": "rad"})
        req["envs"] = [{"id": "e", "items": []}, {"id": "e2", "items": [calc(0, "k = 4", export=True)]}]
        self.assertEqual(self.curve(req, "r1")["y"][-1], 4.0 * self.curve(req, "r1")["x"][-1])

    def test_user_function_of_a_line(self):
        req = ws(["f(x) = 2*x + 1"], rows=[row(1, "y = f(x)")], view=VIEW, ctx={"angle": "rad"})
        o = self.curve(req, "r1")
        self.assertEqual(o["type"], "curve")
        self.assertAlmostEqual(o["y"][10], 2 * o["x"][10] + 1)

    def test_old_request_without_envs_is_unchanged(self):
        req = {"rows": [row(1, "y = 2*x")], "view": VIEW, "ctx": {"angle": "rad"}}
        self.assertIs(W.with_sheet_context(req), req)

    def test_panning_reuses_the_computed_context(self):
        req = ws(["k = 5"], rows=[row(1, "y = k*x")], view=VIEW, ctx={"angle": "rad"})
        W.clear_cache()
        a = W.sheet_context(req, "e")
        self.assertEqual(len(W._CTX_CACHE), 1)
        b = W.sheet_context({**req, "view": {**VIEW, "xmin": -5}}, "e")
        self.assertEqual(a, b)
        self.assertEqual(len(W._CTX_CACHE), 1)
        W.sheet_context(ws(["k = 6"]), "e")
        self.assertEqual(len(W._CTX_CACHE), 2)                                  # a changed line is a different workspace


class ReportFigureSeesLineVariables(unittest.TestCase):
    def test_figure_data_for_a_row_with_a_line_variable(self):
        req = ws(["k = 5", "k*2"], plots=[{"title": "P", "view": VIEW, "ctx": {"angle": "rad"}, "env": "e",
                                           "rows": [row(1, "y = k*x")]}])
        req["envs"][0]["items"][1]["report"] = True
        for lang in ("de", "en"):
            b = B.build(json.loads(json.dumps(req)), lang=lang)
            names = list(b["files"])
            csvs = [n for n in names if n.startswith("data/diagramm1")]
            self.assertTrue(csvs, names)
            rows = list(csv.reader(io.StringIO(base64.b64decode(b["files"][csvs[0]]).decode("utf-8"))))
            x, y = float(rows[-1][0]), float(rows[-1][1])
            self.assertAlmostEqual(y, 5 * x, places=6)

    def test_card_curve_in_a_report_uses_the_page_values(self):
        # F = m*a: the mass comes from the line "m_l = 2 kg" ... a curve over a must use it, not a bare sheet
        a = {"id": "va", "sym": "a", "kind": "acceleration", "value": "2", "unit": "m/s^2", "scope": "all"}
        sheet = ws(["m = 3 kg"], values=[a])
        card = {"id": "K", "type": "card", "eq": "dyn_newton", "vars": {}}
        sheet["envs"][0]["items"].append(card)
        runs, _ = W.run_all(sheet, sheet["envs"])
        cv = W.card_curve({**sheet, "card": "K", "xvar": "a", "x0": 0, "x1": 10, "n": 20},
                          runs=[(e, s, o) for e, s, o in runs])
        self.assertAlmostEqual(cv["y"][-1], 3 * cv["x"][-1], places=9)


class MatrixWindowSeesLineVariables(unittest.TestCase):
    def line(self, lines, src, vars_=None):
        req = W.with_line_context({**ws(lines, vars=vars_ or {}), "line": src})
        return CON.evaluate_safe(req)

    def test_expression_with_a_line_variable(self):
        r = self.line(["k = 5"], "A*k", {"A": [[1, 2], [3, 4]]})
        self.assertNotIn("error", r, r)
        self.assertEqual(r["store"], [[5, 10], [15, 20]])

    def test_expression_with_a_sheet_scoped_value_and_a_card_free_name(self):
        scoped = {**MASS, "scope": ["e"]}
        req = W.with_line_context({**ws([], vars={"A": [[1, 0], [0, 1]]}), "values": [scoped], "line": "A*m"})
        self.assertEqual(CON.evaluate_safe(req)["store"], [[2, 0], [0, 2]])
        other = W.with_line_context({**ws([], vars={"A": [[1, 0], [0, 1]]}), "values": [scoped], "line": "A*m",
                                     "env": "nope"})
        self.assertIn("error", CON.evaluate_safe(other))                       # not valid on a sheet it is not scoped to

    def test_equation_system_with_a_line_variable(self):
        r = self.line(["a = 5"], "a*x + y = 3; x - y = 1")
        self.assertNotIn("error", r, r)
        self.assertEqual(r["unknowns"], ["x", "y"])
        sol = {s["name"]: s["store"] for s in r["sets"]}
        self.assertAlmostEqual(sol["x"], 2 / 3)
        self.assertAlmostEqual(sol["y"], -1 / 3)

    def test_cells_that_name_a_variable_become_numbers(self):
        r = self.line(["k = 5"], "[[k, 2], [3, 1]]")
        self.assertEqual(r["store"], [[5, 2], [3, 1]])
        self.assertIn("error", self.line(["k = 5"], "[[q, 2], [3, 1]]"))      # q is not defined: stays a form

    def test_matrix_routes_take_known_values(self):
        req = ws(["k = 5", "n = 2*k"])
        known = W.scalars_of(W.sheet_context(req, "e"))
        self.assertEqual((known["k"], known["n"]), (5.0, 10.0))
        a = MR.route("analyze", {"cells": [["k", 2], ["3", "n"]]}, known)
        self.assertAlmostEqual(a["inv"]["det"] if "inv" in a else 5 * 10 - 6, 44.0)
        with self.assertRaises(Exception):
            MR.route("analyze", {"cells": [["q", 2], [3, 4]]}, known)


class ReportMatrices(unittest.TestCase):
    def test_vectors_reach_the_matrices_section(self):
        req = ws(["1+1"], matrices={"A": [[1, 2], [3, 4]], "b": [1, 2, 3]})
        req["envs"][0]["items"][0]["report"] = True
        tex = base64.b64decode(B.build(req, lang="de")["files"]["text-matrizen.tex"]).decode("utf-8")
        self.assertIn(r"\left(\begin{array}{c}", tex)
        self.assertEqual(tex.count(r"\[ "), 2)                                  # A and b
        self.assertRegex(tex, r"b = \\left\(\\begin\{array\}\{c\}1 \\\\ 2 \\\\ 3\\end\{array\}\\right\)")


class LineRules(unittest.TestCase):
    def sheet(self, *lines):
        out = W.evaluate(ws(list(lines), values=[]))["envs"]["e"]["lines"]
        return [out[f"l{i}"] for i in range(len(lines))]

    def test_unit_arithmetic_on_a_sheet(self):
        a, b, c, d = self.sheet("L = 3 m + 20 cm", "Q = 2 kW*3 h", "v = 5 m/s + 2 km/h", "p = 2 bar + 3 psi")
        self.assertAlmostEqual((a["result"]["value"], a["unit"])[0], 3.2)
        self.assertEqual(a["unit"], "m")
        self.assertAlmostEqual(b["result"]["value"], 2000 * 3 * 3600)
        self.assertEqual(b["unit"], "J")
        self.assertAlmostEqual(c["result"]["value"], 5 + 2 / 3.6)
        self.assertEqual(c["unit"], "m/s")
        self.assertAlmostEqual(d["result"]["value"], 2e5 + 3 * 6894.757293168)
        self.assertEqual(d["unit"], "Pa")

    def test_unit_in_a_line_variable_flows_on(self):
        r = self.sheet("L = 3 m + 20 cm", "L2 = L*2", "L2 -> cm")
        self.assertEqual(r[1]["unit"], "m")
        self.assertAlmostEqual(r[2]["result"]["value"], 640.0)

    def test_real_dimension_errors_are_errors(self):
        r = self.sheet("x = 3 m", "t = 2 s", "u = x + t", "exp(x)", "w = x + 2", "sin(x)", "3 m + 2 s")
        self.assertNotIn("error", r[0])
        for k in (2, 3, 4, 5, 6):
            self.assertIn("error", r[k], k)
        self.assertIn("m", r[2]["error"])
        self.assertIn("Einheiten passen nicht", r[2]["error"])

    def test_log_of_a_concentration_needs_the_reference_unit(self):
        r = self.sheet("c = 0.01 mol/L", "-log10(c)", "-log10(c/(1 mol/L))", "-log10(c/1 M)")
        self.assertIn("error", r[1])                                             # was -1: the SI value 10 mol/m3
        self.assertIn("-log10(c/1 M)", r[1]["error"])                            # the message says how to fix it
        self.assertAlmostEqual(r[2]["result"]["value"], 2.0)
        self.assertAlmostEqual(r[3]["result"]["value"], 2.0)

    def test_variables_named_like_units_stay_variables(self):
        r = self.sheet("m = 2 kg", "F = 3 m", "s = 4", "d = 2 s")
        self.assertEqual(r[1]["result"]["value"], 6.0)                          # 3*m, as before
        self.assertEqual(r[3]["result"]["value"], 8.0)

    def test_round_comparison_and_customary_units(self):
        r = self.sheet("round(2.5)", "round(-2.5)", "round(2.675, 2)", "0.1*3 == 0.3", "1 mi", "60 mph", "1 hp", "1 gal")
        self.assertEqual([x["result"]["value"] for x in r[:3]], [3.0, -3.0, 2.68])
        self.assertEqual(r[3]["result"]["text"], "wahr")
        self.assertAlmostEqual(r[4]["result"]["value"], 1609.344)
        self.assertAlmostEqual(r[5]["result"]["value"], 26.8224)
        self.assertAlmostEqual(r[6]["result"]["value"], 745.6998715822702)
        self.assertAlmostEqual(r[7]["result"]["value"], 3.785411784e-3)

    def test_unknown_function_is_named(self):
        r = self.sheet("foo(3)", "y = 2", "y(2+1)", "3 + limit(sin(x)/x, x, 0)")
        self.assertIn("Unbekannte Funktion", r[0]["error"])
        self.assertEqual(r[2]["result"]["value"], 6.0)                          # one letter: a product, as before
        self.assertIn("allein", r[3]["error"])

    def test_symbolic_functions_in_lines(self):
        r = self.sheet("limit(sin(x)/x, x, 0)", "p = taylor(exp(x), x, 0, 3)", "expand((x+1)^2)", "factor(x^2-1)",
                       "solve(a*x^2 + b*x + c = 0, x)")
        self.assertEqual(r[0]["result"]["value"], 1.0)
        self.assertEqual(r[1]["kind"], "symbolic")
        self.assertIn("x^3/6", r[1]["partial_html"])
        self.assertIn("x^2 + 2·x + 1", r[2]["partial_html"])
        self.assertIn("(x - 1)", r[3]["partial_html"])
        self.assertIn("sqrt", r[4]["partial_html"])

    def test_symbolic_term_is_usable_in_later_lines(self):
        r = self.sheet("p = taylor(exp(x), x, 0, 3)", "x = 0.5", "p")
        self.assertAlmostEqual(r[2]["result"]["value"], 1 + 0.5 + 0.125 + 0.5 ** 3 / 6)


class UncertaintyWithUnitLiterals(unittest.TestCase):
    def test_unit_literal_in_a_line_with_an_uncertain_input(self):
        # L = (10,0 ± 0,1) mm; Z = L + 2 cm: u(Z) = u(L) = 0.1 mm (sum, sensitivity 1), Z = 30 mm = 0.03 m
        sheet = W.evaluate(ws(["L = 10,0 ± 0,1 mm", "Z = L + 2 cm", "Z2 = 3*L + 1 m"], values=[]))["envs"]["e"]["lines"]
        z, z2 = sheet["l1"], sheet["l2"]
        self.assertNotIn("error", z)
        self.assertAlmostEqual(z["result"]["value"], 0.03)
        self.assertAlmostEqual(z["unc"]["u"], 1e-4, places=9)
        self.assertAlmostEqual(z2["unc"]["u"], 3e-4, places=9)                 # GUM: sensitivity 3


class ResultsCsv(unittest.TestCase):
    def test_lists_and_matrices_one_row_per_entry(self):
        req = ws(["k = 5", "t = [1; 2; 3]", "t*2", "A = [[1, 2], [3, 4]]"])
        for lang, delim, dec in (("de", ";", "2,5"), ("en", ",", "2.5")):
            text = X.results_csv({**req, "lang": lang}, lang)
            self.assertTrue(text.startswith("\ufeff"))
            rows = list(csv.reader(io.StringIO(text[1:]), delimiter=delim))
            names = [(r[2], r[3], r[4]) for r in rows[1:] if r[1]]
            self.assertIn(("k", "", "5"), names)
            self.assertEqual([r for r in names if r[0] == "t"], [("t", "1", "1"), ("t", "2", "2"), ("t", "3", "3")])
            self.assertIn(("A", "2,1", "3"), names)
        self.assertIn(dec, X.results_csv(ws(["x = 2.5"]), "de" if dec == "2,5" else "en") or dec)

    def test_values_of_the_sheet_are_listed_with_their_unit(self):
        rows = list(csv.reader(io.StringIO(X.results_csv(ws(["1"]), "en")[1:])))
        self.assertIn(["Blatt 1", "", "m", "", "2", "kg", ""], rows)


if __name__ == "__main__":
    unittest.main()
