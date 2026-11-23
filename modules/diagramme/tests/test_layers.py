"""Every layer type draws, every operation runs, and the hit map finds what was drawn."""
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
from diagramme import layers as L  # noqa: E402
from diagramme import ops as OP  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme.messages import Notes  # noqa: E402


def draw(layer, **fig):
    notes = Notes()
    doc = D.normalise(H.doc_with([{"id": "l1", **layer}], **fig), notes)
    return F.render(doc, None, "de", "png", 60, notes), notes


class EveryLayer(unittest.TestCase):
    def test_cases_cover_all_types(self):
        self.assertEqual(set(H.LAYER_CASES), set(D.LAYER_TYPES))
        self.assertEqual(set(L.DRAW), set(D.LAYER_TYPES))

    def test_each_type_draws(self):
        for t, spec in H.LAYER_CASES.items():
            with self.subTest(t):
                out, notes = draw({"type": t, **spec})
                self.assertEqual(notes.items, [])
                self.assertEqual(out["image"][:4], b"\x89PNG")
                hit = out["hitmap"]["panels"][0]
                self.assertEqual([x["id"] for x in hit["layers"]], ["l1"])

    def test_each_type_in_vector_formats(self):
        for t in ("line", "contourf", "surface", "pie", "ternary_scatter"):
            for fmt, magic in (("pdf", b"%PDF"), ("svg", b"<?xm")):
                with self.subTest(t=t, fmt=fmt):
                    notes = Notes()
                    doc = D.normalise(H.doc_with([{"id": "l1", "type": t, **H.LAYER_CASES[t]}]), notes)
                    out = F.render(doc, None, "en", fmt, 60, notes, hit=False)
                    self.assertEqual(out["image"][:4], magic)

    def test_missing_column_is_a_warning_not_a_crash(self):
        out, notes = draw({"type": "line", "table": "t1", "x": "x", "y": "nope"})
        self.assertTrue(notes.items)
        self.assertEqual(out["image"][:4], b"\x89PNG")

    def test_missing_table(self):
        _, notes = draw({"type": "line", "table": "tX", "x": "x", "y": "y"})
        self.assertTrue(any("tX" in n["en"] for n in notes.items))

    def test_type_in_wrong_panel_is_refused(self):
        notes = Notes()
        doc = D.normalise({"tables": [H.line_table()], "panels": [{"kind": "polar", "layers": [{"type": "bar", **H.T}]}]}, notes)
        F.render(doc, None, "de", "png", 60, notes)
        self.assertTrue(notes.items)

    def test_extra_refused_by_call_is_dropped_with_warning(self):
        out, notes = draw({"type": "line", **H.T, "extra": {"no_such_arg": 3}})
        self.assertTrue(any("extra" in n["en"] for n in notes.items))
        self.assertEqual(out["image"][:4], b"\x89PNG")

    def test_error_bars_all_kinds(self):
        for err in ({"kind": "const", "value": 0.2}, {"kind": "const", "value": 0.1, "relative": True}, {"kind": "col", "col": "u"},
                    {"kind": "asym", "minus": "u", "plus": "z"}, {"kind": "u"}):
            with self.subTest(err["kind"]):
                _, notes = draw({"type": "scatter", **H.T, "err": {"y": err, "x": {"kind": "const", "value": 0.05}}})
                self.assertEqual(notes.items, [])

    def test_hidden_layer_is_not_drawn(self):
        out, _ = draw({"type": "line", **H.T, "hidden": True})
        self.assertEqual(out["hitmap"]["panels"][0]["layers"], [])

    def test_kde_integrates_to_one(self):
        v = np.random.default_rng(1).normal(0, 1, 500)
        g = np.linspace(-6, 6, 1001)
        self.assertAlmostEqual(float(np.sum(L.kde(v, g)) * (g[1] - g[0])), 1.0, places=2)

    def test_ternary_corners(self):
        x, y = L.ternary_xy([1, 0, 0], [0, 1, 0], [0, 0, 1])
        np.testing.assert_allclose(x, [0.0, 1.0, 0.5])
        np.testing.assert_allclose(y, [0.0, 0.0, np.sqrt(3) / 2])

    def test_long_table_grid_is_regular(self):
        notes = Notes()
        doc = D.normalise({"tables": [H.grid_table()], "panels": [{"layers": [{"id": "l", "type": "heatmap", **H.G}]}]}, notes)
        f = T.frame(T.resolve(doc)["t2"], doc["panels"][0]["layers"][0], notes)
        X, Y, Z = L.grid_xyz(f, doc["panels"][0]["layers"][0])
        self.assertEqual(Z.shape, (Y.size, X.size))
        self.assertEqual((X.size, Y.size), (21, 16))


class Operations(unittest.TestCase):
    def frame(self, x, y):
        return H.frame_of(x, y)

    def test_normalise(self):
        f = OP.apply(self.frame([0, 1, 2], [1, 2, 4]), [{"op": "normalise", "mode": "max"}])
        np.testing.assert_allclose(f["y"], [0.25, 0.5, 1.0])
        f = OP.apply(self.frame([0, 1, 2], [1, 2, 3]), [{"op": "normalise", "mode": "minmax"}])
        np.testing.assert_allclose(f["y"], [0, 0.5, 1])

    def test_offset_scale(self):
        f = OP.apply(self.frame([0, 1], [1, 2]), [{"op": "offset", "x": 1, "y": 2}, {"op": "scale", "y": 10}])
        np.testing.assert_allclose(f["x"], [1, 2])
        np.testing.assert_allclose(f["y"], [30, 40])

    def test_baseline_linear(self):
        x = np.linspace(0, 10, 101)
        f = OP.apply(self.frame(x, 2 + 3 * x), [{"op": "baseline", "mode": "linear"}])
        np.testing.assert_allclose(f["y"], 0, atol=1e-9)

    def test_derivative_integral(self):
        x = np.linspace(0, 1, 201)
        f = OP.apply(self.frame(x, x ** 2), [{"op": "derivative"}])
        np.testing.assert_allclose(f["y"][5:-5], 2 * x[5:-5], atol=1e-6)
        f = OP.apply(self.frame(x, 2 * x), [{"op": "integral"}])
        np.testing.assert_allclose(f["y"], x ** 2, atol=1e-4)

    def test_smooth_keeps_a_line(self):
        x = np.linspace(0, 1, 50)
        f = OP.apply(self.frame(x, 3 * x + 1), [{"op": "smooth", "window": 9, "order": 2}])
        np.testing.assert_allclose(f["y"], 3 * x + 1, atol=1e-9)

    def test_group_mean_and_sd(self):
        f = OP.apply(self.frame([1, 1, 2, 2], [1, 3, 5, 9]), [{"op": "group", "spread": "sd"}])
        np.testing.assert_allclose(f["x"], [1, 2])
        np.testing.assert_allclose(f["y"], [2, 7])
        np.testing.assert_allclose(f["yerr_lo"], [np.std([1, 3], ddof=1), np.std([5, 9], ddof=1)])

    def test_sort_downsample_rolling(self):
        f = OP.apply(self.frame([3, 1, 2], [30, 10, 20]), [{"op": "sort"}])
        np.testing.assert_allclose(f["y"], [10, 20, 30])
        x = np.arange(5000.0)
        y = np.sin(x / 50)
        y[2345] = 9
        f = OP.apply(self.frame(x, y), [{"op": "downsample", "n": 200}])
        self.assertLessEqual(f.n, 202)
        self.assertEqual(float(f["y"].max()), 9.0)                  # peaks survive
        f = OP.apply(self.frame(x[:20], np.ones(20)), [{"op": "rolling", "window": 5}])
        np.testing.assert_allclose(f["y"], 1.0)

    def test_every_op_in_a_figure(self):
        ops = [{"op": o} for o in D.OPS if o != "group"] + [{"op": "group"}]
        _, notes = draw({"type": "line", **H.T, "ops": ops})
        self.assertEqual(notes.items, [])

    def test_where_filter(self):
        out, notes = draw({"type": "scatter", **H.T, "where": "x > 5 and y > 0"})
        self.assertEqual(notes.items, [])
        pts = out["hitmap"]["panels"][0]["layers"][0]["pts"]
        self.assertLess(len(pts), 40)


if __name__ == "__main__":
    unittest.main()
