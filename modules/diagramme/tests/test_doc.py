"""The document: formulas cannot escape, raw settings are filtered, limits hold, old and partial documents open."""
import ast
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import helpers as H  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import figure as F  # noqa: E402
from diagramme import formula as FX  # noqa: E402
from diagramme import messages as MSG  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme.messages import DiagError, FormulaError, Notes  # noqa: E402


class Formulas(unittest.TestCase):
    ATTACKS = ("__import__('os')", "__import__", "x.__class__", "x.real", "().__class__.__bases__", "open('a')", "eval('1')", "exec('1')",
               "getattr(x, 'a')", "lambda: 1", "[i for i in x]", "{1: 2}", "x[0]", "f'{x}'", "(y := 3)", "globals()", "compile('1','','exec')",
               "np.sum(x)", "print(1)", "type(x)", "zeros(1000000000)", "seq(0, 1e12)", "rand(10)", "sum(x)", "nsolve(x, 1)")

    def test_attacks_are_refused_before_evaluation(self):
        for src in self.ATTACKS:
            with self.subTest(src), self.assertRaises(FormulaError):
                FX.evaluate(src, {"x": np.arange(3.0)}, 3)

    def test_names_with_dunder_are_refused(self):
        with self.assertRaises(FormulaError):
            FX.evaluate("__x + 1", {"__x": np.arange(3.0)}, 3)

    def test_only_allowed_calls_in_the_tree(self):
        tree = FX.parse("sin(x) + max(x, 1) * sqrt(abs(x))")
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call)}
        self.assertTrue(calls <= FX.ALLOWED)

    def test_long_formula(self):
        with self.assertRaises(FormulaError):
            FX.parse("x+" * 400 + "x")

    def test_values(self):
        x = np.array([1.0, 4.0])
        np.testing.assert_allclose(FX.evaluate("2 * sqrt(x) + 1", {"x": x}, 2), [3, 5])
        np.testing.assert_allclose(FX.evaluate("3", {}, 2), [3, 3])
        np.testing.assert_allclose(FX.evaluate("x^2", {"x": x}, 2), [1, 16])

    def test_constants_of_the_rechner(self):
        from labcalc import units as U
        np.testing.assert_allclose(FX.evaluate("Rgas", {}, 1), [U.CONSTANTS["Rgas"][0]])

    def test_filter(self):
        x = np.array([1.0, 2.0, np.nan, 4.0])
        self.assertEqual(FX.mask("x > 1.5", {"x": x}, 4).tolist(), [False, True, False, True])
        self.assertTrue(FX.mask("", {"x": x}, 4).all())

    def test_to_python_has_no_names_of_its_own(self):
        self.assertEqual(FX.to_python("2 * sin(x) + 1"), "2 * np.sin(x) + 1")
        self.assertIsNone(FX.to_python("mean(x)"))                  # no direct form
        self.assertIsNone(FX.to_python("q + 1"))

    def test_bad_formula_in_a_table_is_a_warning(self):
        notes = Notes()
        raw = H.simple_doc()
        raw["tables"][0]["derived"] = [{"key": "d", "name": "D", "formula": "__import__('os').system('calc')"}]
        doc = D.normalise(raw, notes)
        tabs = T.resolve(doc, None, notes)
        self.assertTrue(notes.items)
        self.assertTrue(np.isnan(tabs["t1"].values("d")).all())

    def test_derived_column(self):
        raw = H.simple_doc()
        raw["tables"][0]["derived"] = [{"key": "d", "name": "Doppelt", "unit": "N", "formula": "y * 2"}]
        tabs = T.resolve(D.normalise(raw))
        np.testing.assert_allclose(tabs["t1"].values("d"), tabs["t1"].values("y") * 2)

    def test_column_name_as_variable(self):
        raw = H.simple_doc()
        raw["tables"][0]["derived"] = [{"key": "d", "name": "D", "formula": "Kraft * 2"}]
        notes = Notes()
        tabs = T.resolve(D.normalise(raw), None, notes)
        self.assertEqual(notes.items, [])
        np.testing.assert_allclose(tabs["t1"].values("d"), tabs["t1"].values("y") * 2)


class RawSettings(unittest.TestCase):
    def test_refused_rc_keys(self):
        for key in ("animation.ffmpeg_path", "animation.convert_path", "savefig.directory", "text.usetex", "text.latex.preamble", "pgf.preamble",
                    "pgf.texsystem", "ps.usedistiller", "figure.hooks", "axes.prop_cycle", "backend", "backend_fallback", "webagg.port", "tk.window_focus",
                    "keymap.save", "figure.dpi", "figure.figsize", "savefig.dpi", "savefig.format", "savefig.bbox", "image.lut", "font.foo.path",
                    "path.effects", "path.sketch", "interactive", "toolbar", "not.a.group", "font.family;x"):
            with self.subTest(key):
                self.assertTrue(D.rc_refused(key))
                self.assertEqual(D.filter_rc({key: 1}), {})

    def test_allowed_rc_keys(self):
        for key in ("font.size", "axes.linewidth", "xtick.direction", "lines.linewidth", "legend.frameon", "grid.alpha", "mathtext.fontset"):
            self.assertFalse(D.rc_refused(key), key)

    def test_rc_values_must_be_plain(self):
        notes = Notes()
        out = D.filter_rc({"font.size": {"a": 1}, "lines.linewidth": [1, [2]], "grid.alpha": float("inf"), "axes.linewidth": 2}, notes)
        self.assertEqual(out, {"axes.linewidth": 2})
        self.assertEqual(len(notes.items), 3)

    def test_refused_extra_keys(self):
        for key in ("transform", "path_effects", "picker", "url", "clip_path", "agg_filter", "figure", "axes", "data", "gid", "sketch_params",
                    "fmt_func", "formatter", "locator", "callback", "hook_x", "my_transform", "Bad-Key", "a.b"):
            with self.subTest(key):
                self.assertTrue(D.extra_refused(key))
                self.assertEqual(D.filter_extra({key: 1}), {})

    def test_allowed_extra(self):
        self.assertEqual(D.filter_extra({"drawstyle": "steps-mid", "markevery": 3, "dashes": [2, 1]}),
                         {"drawstyle": "steps-mid", "markevery": 3, "dashes": [2, 1]})

    def test_extra_long_list_or_text_refused(self):
        self.assertEqual(D.filter_extra({"dashes": [1] * 1000}), {})
        self.assertEqual(D.filter_extra({"label": "x" * 5000}), {})

    def test_refused_keys_never_reach_a_layer(self):
        notes = Notes()
        raw = H.simple_doc()
        raw["panels"][0]["layers"][0]["extra"] = {"transform": "x", "picker": True, "lw": 2}
        doc = D.normalise(raw, notes)
        self.assertEqual(doc["panels"][0]["layers"][0]["extra"], {"lw": 2})
        self.assertEqual(len(notes.items), 2)

    def test_style_values_are_checked(self):
        s = D.clean_style({"lw": 999, "alpha": -3, "color": "not a colour", "marker": "evil", "cmap": "nope", "hatch": "zz", "edgecolor": "#123456"})
        self.assertEqual(s["lw"], 20)
        self.assertEqual(s["alpha"], 0)
        self.assertEqual(s["edgecolor"], "#123456")
        for k in ("color", "marker", "cmap", "hatch"):
            self.assertNotIn(k, s)


class Caps(unittest.TestCase):
    def test_figure_size_and_dpi(self):
        d = D.normalise({"figure": {"width_mm": 1e9, "height_mm": -5, "dpi": 1e9}})
        self.assertEqual(d["figure"]["width_mm"], 1200.0)
        self.assertEqual(d["figure"]["height_mm"], 20.0)
        self.assertEqual(d["figure"]["dpi"], 1200)

    def test_pixel_limit(self):
        notes = Notes()
        d = D.normalise({"figure": {"width_mm": 1200, "height_mm": 1200, "dpi": 1200}})
        pix = F.checked_dpi(d, None, notes)
        w = 1200 / 25.4 * pix
        self.assertLessEqual(w * w, D.LIMITS["pixels"] * 1.01)
        self.assertTrue(notes.items)

    def test_panels_layers_notes(self):
        L = D.LIMITS
        layer = {"type": "line"}
        d = D.normalise({"panels": [{"layers": [layer] * (L["layers"] + 5), "notes": [{"kind": "text"}] * (L["notes"] + 5),
                                     "fits": [{"model": "linear"}] * (L["fits"] + 5)}] * (L["panels"] + 5)})
        self.assertEqual(len(d["panels"]), L["panels"])
        self.assertEqual(len(d["panels"][0]["layers"]), L["layers"])
        self.assertEqual(len(d["panels"][0]["notes"]), L["notes"])
        self.assertEqual(len(d["panels"][0]["fits"]), L["fits"])
        self.assertLessEqual(sum(len(p["layers"]) for p in d["panels"]), L["layers_total"])

    def test_ids_stay_unique(self):
        d = D.normalise({"panels": [{"id": "p", "layers": [{"id": "x", "type": "line"}, {"id": "x", "type": "line"}]}, {"id": "p"}]})
        ids = [lr["id"] for lr in d["panels"][0]["layers"]]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(len({p["id"] for p in d["panels"]}), 2)

    def test_rows_and_cells(self):
        L = D.LIMITS
        n = Notes()
        raw = {"tables": [{"columns": [{"key": "a", "values": [1.0] * (L["rows"] + 10)}]}]}
        d = D.normalise(raw, n)
        self.assertEqual(len(d["tables"][0]["columns"][0]["values"]), L["rows"])
        self.assertTrue(n.items)
        n = Notes()
        col = {"values": [1.0] * L["rows"]}
        raw = {"tables": [{"columns": [{"key": f"c{i}", **col} for i in range(L["cells"] // L["rows"] + 2)]}]}
        d = D.normalise(raw, n)
        total = sum(len(c.get("values") or []) for c in d["tables"][0]["columns"])
        self.assertLessEqual(total, L["cells"])
        self.assertTrue(n.items)

    def test_grid_too_large(self):
        raw = {"tables": [{"id": "t", "columns": [{"key": f"c{i}", "values": [1.0, 2.0]} for i in range(3)]}]}
        d = D.normalise(raw)
        from diagramme import layers as L
        from diagramme.tables import Frame
        f = Frame({"x": np.arange(1000.0), "y": np.arange(1000.0) + 0.5, "z": np.arange(1000.0)}, 1000)
        with self.assertRaises(DiagError):
            L.grid_xyz(f, {"id": "l", "opts": {}})
        self.assertTrue(d)

    def test_long_script_is_switched_off(self):
        n = Notes()
        d = D.normalise({"script": {"mode": "after", "code": "x" * (D.LIMITS["script"] + 1)}}, n)
        self.assertEqual(d["script"], {"mode": "off", "code": ""})
        self.assertTrue(n.items)


class RoundTrip(unittest.TestCase):
    def full(self):
        raw = H.doc_with([{"id": "l1", "type": "scatter", **H.T, "err": {"y": {"kind": "u"}}, "style": {"color": "#112233", "ms": 3},
                           "ops": [{"op": "smooth", "window": 5}], "extra": {"markevery": 2}, "where": "x > 2", "label": "Daten"}],
                         letters=True, style={"preset": "paper", "palette": "tol-bright", "rc": {"axes.linewidth": 1.1}})
        p = raw["panels"][0]
        p["fits"] = [{"id": "f1", "layer": "l1", "model": "poly", "degree": 2, "band": {"pred": True, "level": 0.9}, "residuals": True}]
        p["notes"] = [{"id": "n1", "kind": "arrow", "x": 1, "y": 2, "x2": 3, "y2": 4, "text": "a"}]
        p["axes"] = {"x": {"label": "t", "unit": "s", "scale": "log", "ticks": {"format": "printf", "pattern": "%.1f"}},
                     "y": {"min": 0, "max": 10, "break": {"from": 3, "to": 5}}, "y2": {"label": "r"}}
        p["legend"] = {"loc": "below", "ncol": 2, "title": "L"}
        raw["script"] = {"mode": "after", "code": "results['a'] = 1"}
        return raw

    def test_normalise_is_idempotent(self):
        once = D.normalise(self.full())
        self.assertEqual(D.normalise(once), once)

    def test_json_round_trip(self):
        once = D.normalise(self.full())
        back = json.loads(json.dumps(once, allow_nan=False))
        self.assertEqual(D.normalise(back), once)

    def test_template_has_no_data_and_no_script(self):
        d = D.normalise(self.full())
        t = D.strip_data(d)
        for tab in t["tables"]:
            for c in tab["columns"]:
                self.assertNotIn("values", c)
        self.assertEqual(t["script"], {"mode": "off", "code": ""})
        self.assertIn("values", d["tables"][0]["columns"][0])        # the original keeps them
        D.normalise(t)

    def test_dataset_table_keeps_no_values(self):
        d = D.normalise({"tables": [{"source": {"type": "dataset", "dataset": "s-1"}, "columns": [{"key": "a", "values": [1, 2]}]}]})
        self.assertNotIn("values", d["tables"][0]["columns"][0])


class OldAndPartial(unittest.TestCase):
    def test_empty(self):
        for raw in (None, {}, {"panels": []}, {"panels": [{}]}, {"tables": None, "figure": None, "panels": None, "script": None}):
            with self.subTest(raw):
                n = Notes()
                d = D.normalise(raw, n)
                self.assertEqual(d["schema"], D.SCHEMA)
                self.assertEqual(len(d["panels"]), 1)
                F.render(d, None, "de", "png", 50, n)

    def test_not_a_document(self):
        for raw in (1, "x", [1]):
            with self.subTest(raw), self.assertRaises(DiagError):
                D.normalise(raw)

    def test_wrong_types_everywhere(self):
        raw = {"schema": 5, "title": {"a": 1}, "tables": [5, {"id": {}, "columns": "x", "derived": 3, "source": 9}, {"columns": [{"key": 1}, 5, {"key": "ok", "values": "no"}]}],
               "figure": {"width_mm": "wide", "grid": {"rows": "a", "width_ratios": 3}, "style": {"rc": 5, "palette": 5, "font": 7}},
               "panels": [{"id": 5, "kind": "nope", "at": 5, "axes": {"x": 5, "y": {"ticks": 5, "grid": True, "scale_opts": 2, "break": 3, "secondary": 1}},
                           "layers": [5, {"type": "line", "err": 3, "ops": 5, "style": 5, "extra": 5, "opts": 5}, {"type": "nope"}], "fits": [5, {"model": "nope"}, {"model": "linear", "range": 5, "omit": 5, "bounds": 3}],
                           "notes": [5, {"kind": "nope"}, {"kind": "text", "x": "a"}], "legend": 5, "share": 5, "view": 5, "inset": 5}],
               "script": {"mode": 5, "code": 5}}
        n = Notes()
        d = D.normalise(raw, n)
        F.render(d, None, "de", "png", 50, n)

    def test_future_keys_and_version_are_ignored(self):
        raw = H.simple_doc()
        raw.update(schema="diagramme/9", future={"a": 1})
        raw["panels"][0]["future"] = 1
        raw["panels"][0]["layers"][0]["future"] = 1
        n = Notes()
        d = D.normalise(raw, n)
        self.assertTrue(any("version" in x["en"] for x in n.items))
        self.assertNotIn("future", d)
        self.assertNotIn("future", d["panels"][0])
        self.assertNotIn("future", d["panels"][0]["layers"][0])

    def test_unknown_layer_type_is_skipped(self):
        n = Notes()
        d = D.normalise({"panels": [{"layers": [{"type": "hologram"}, {"type": "line"}]}]}, n)
        self.assertEqual(len(d["panels"][0]["layers"]), 1)
        self.assertTrue(n.items)

    def test_layer_with_table_that_is_gone(self):
        n = Notes()
        d = D.normalise({"panels": [{"layers": [{"type": "line", "table": "gone"}]}]}, n)
        self.assertTrue(n.items)
        F.render(d, None, "de", "png", 50, n)

    def test_minimal_from_outline(self):
        raw = {"schema": "diagramme/1", "tables": [{"id": "t1", "name": "Run A", "columns": [{"key": "c1", "name": "Force", "unit": "N", "values": [1, 2, 3]},
                                                                                       {"key": "c2", "name": "Disp", "unit": "mm", "values": [2, 4, 5]}],
                                                    "derived": [{"key": "d1", "name": "Stress", "unit": "MPa", "formula": "c1 / 3.2"}]}],
               "panels": [{"layers": [{"type": "line", "table": "t1", "x": "c2", "y": "d1"}]}]}
        n = Notes()
        out = F.render(D.normalise(raw, n), None, "de", "png", 60, n)
        self.assertEqual(n.items, [])
        self.assertEqual(out["image"][:4], b"\x89PNG")


class Messages(unittest.TestCase):
    def test_raises_have_both_languages(self):
        """`raise DiagError("deutsch", "english")` everywhere in the package."""
        missing = []
        for path in sorted((ROOT / "diagramme").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call) and isinstance(node.exc.func, ast.Name) \
                        and node.exc.func.id in ("DiagError", "FormulaError", "ScriptError") and len(node.exc.args) != 2:
                    missing.append(f"{path.name}:{node.lineno}")
        self.assertEqual(missing, [])

    def test_notes_have_both_languages(self):
        missing = []
        for path in sorted((ROOT / "diagramme").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "add" \
                        and isinstance(node.func.value, (ast.Name, ast.Attribute)) and getattr(node.func.value, "id", getattr(node.func.value, "attr", "")) == "notes" \
                        and len(node.args) < 2:
                    missing.append(f"{path.name}:{node.lineno}")
        self.assertEqual(missing, [])

    def test_error_en(self):
        e = DiagError("Hallo", "Hello")
        self.assertEqual(MSG.en(str(e)), "Hello")
        self.assertEqual(MSG.annotate({"error": "Hallo"})["error_en"], "Hello")

    def test_sdk_messages(self):
        self.assertEqual(MSG.en("Freigabe nicht gefunden"), "Share not found")

    def test_no_backslash_in_fstring_expressions(self):
        """Python 3.10: a parser of that version would refuse these. Checked on the source tokens of each f-string."""
        import re
        bad = []
        for path in sorted((ROOT / "diagramme").glob("*.py")):
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                for m in re.finditer(r"""\bf(['"])(.*?)(?<!\\)\1""", line):
                    for expr in re.findall(r"\{([^{}]*)\}", m.group(2)):
                        if "\\" in expr or m.group(1) in expr:
                            bad.append(f"{path.name}:{i}")
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
