"""Scales, tick formats, broken, twin and secondary axes, layout, legends, annotations, hit map."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import helpers as H  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import figure as F  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme import tickfmt  # noqa: E402
from diagramme.messages import DiagError, Notes  # noqa: E402


def scene_of(raw, lang="de", dpi=80):
    notes = Notes()
    doc = D.normalise(raw, notes)
    tabs = T.resolve(doc, None, notes)
    ctx = F.style_context(doc, notes)
    ctx.__enter__()
    try:
        s = F.build(doc, tabs, lang, notes, dpi=dpi)
        s.fig.canvas.draw()
    finally:
        ctx.__exit__(None, None, None)
    return s, notes


class Scales(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_each_scale(self):
        expect = {"linear": "linear", "log": "log", "symlog": "symlog", "logit": "logit", "sqrt": "function", "reciprocal": "function",
                  "custom": "function"}
        for scale in D.SCALES:
            with self.subTest(scale):
                axis = {"scale": scale}
                y = "y"
                raw = H.simple_doc(axes={"y": axis})
                if scale == "custom":
                    axis["scale_opts"] = {"forward": "x * 2", "inverse": "x / 2"}
                if scale == "logit":
                    n = len(raw["tables"][0]["columns"][0]["values"])
                    raw["tables"][0]["columns"].append({"key": "p", "name": "p", "values": np.linspace(0.05, 0.95, n).tolist()})
                    y = "p"
                    raw["panels"][0]["layers"][0]["y"] = y
                s, notes = scene_of(raw)
                self.assertEqual(notes.items, [])
                self.assertEqual(s.panels[0].ax.get_yscale(), expect[scale])

    def test_log_rejects_nonpositive_limit(self):
        s, notes = scene_of(H.simple_doc(axes={"y": {"scale": "log", "min": -1}}))
        self.assertTrue(any("positive" in n["en"] for n in notes.items))
        self.assertGreater(s.panels[0].ax.get_ylim()[0], 0)

    def test_custom_scale_mismatch_falls_back(self):
        s, notes = scene_of(H.simple_doc(axes={"y": {"scale": "custom", "scale_opts": {"forward": "x * 2", "inverse": "x + 1"}}}))
        self.assertTrue(notes.items)
        self.assertEqual(s.panels[0].ax.get_yscale(), "linear")

    def test_custom_scale_cannot_run_code(self):
        s, notes = scene_of(H.simple_doc(axes={"y": {"scale": "custom", "scale_opts": {"forward": "__import__('os')", "inverse": "x"}}}))
        self.assertTrue(notes.items)
        self.assertEqual(s.panels[0].ax.get_yscale(), "linear")

    def test_limits_and_reverse(self):
        s, _ = scene_of(H.simple_doc(axes={"x": {"min": 2, "max": 8, "reverse": True}}))
        self.assertEqual(tuple(s.panels[0].ax.get_xlim()), (8.0, 2.0))

    def test_hit_map_of_log_axis_has_a_map(self):
        s, _ = scene_of(H.simple_doc(axes={"y": {"scale": "log"}}))
        h = F.hitmap(s)["panels"][0]["axes"]["y"]
        self.assertEqual(h["scale"], "log")
        (a, va), (b, vb) = h["map"][0], h["map"][-1]
        self.assertEqual((a, b), (0.0, 1.0))
        np.testing.assert_allclose([va, vb], h["lim"])
        mid = h["map"][32][1]
        np.testing.assert_allclose(mid, np.sqrt(va * vb), rtol=1e-6)     # halfway up a log axis: the geometric mean


class Ticks(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_formats(self):
        f = tickfmt.fmt_tick
        self.assertEqual(f(1.5, "fixed", 2, "", True), "1,50")
        self.assertEqual(f(-1.5, "fixed", 1, "", False), "−1.5")
        self.assertEqual(f(0.25, "percent", 0, "", False), "25 %")
        self.assertEqual(f(1500, "engineering", 1, "", False), "1.5 k")
        self.assertEqual(f(0.002, "engineering", 0, "", False), "2 m")
        self.assertIn("10^{3}", f(1500, "scientific", 1, "", False))
        self.assertEqual(f(2.5, "printf", 0, "%.3f V", False), "2.500 V")
        self.assertEqual(f(float("nan"), "fixed", 1, "", False), "")
        self.assertEqual(f(float("inf"), "printf", 0, "%d", False), "")

    def test_printf_check(self):
        for good in ("%.2f", "%g", "%d", "%5.1e", "%.1f %%", "x=%+.3g"):
            self.assertEqual(D.check_printf(good), good)
        for bad in ("", "%s", "%r", "%x", "%f %f", "no placeholder", "%(a)s", "{0}", "%*d", "%n", "%.2f\n", "%" + "9" * 50 + "f"):
            with self.subTest(bad), self.assertRaises(DiagError):
                D.check_printf(bad)

    def test_bad_printf_in_a_document_falls_back(self):
        d = D.normalise(H.simple_doc(axes={"y": {"ticks": {"format": "printf", "pattern": "%s"}}}))
        self.assertEqual(d["panels"][0]["axes"]["y"]["ticks"]["format"], "auto")

    def test_step_count_minor_and_manual_labels(self):
        s, n = scene_of(H.simple_doc(axes={"x": {"ticks": {"step": 2, "minor": 1}}, "y": {"ticks": {"values": [3, 5], "labels": ["a", "b"]}}}))
        self.assertEqual(n.items, [])
        ax = s.panels[0].ax
        locs = ax.get_xticks()
        np.testing.assert_allclose(np.diff(locs), 2.0)
        self.assertEqual([t.get_text() for t in ax.get_yticklabels()], ["a", "b"])

    def test_too_fine_step_is_refused(self):
        _, n = scene_of(H.simple_doc(axes={"x": {"ticks": {"step": 1e-6}}}))
        self.assertTrue(any("step" in x["en"] for x in n.items))

    def test_decimal_comma(self):
        s, _ = scene_of(H.simple_doc(axes={"y": {"ticks": {"format": "fixed", "decimals": 1}}}))
        self.assertTrue(any("," in t.get_text() for t in s.panels[0].ax.get_yticklabels()))
        s, _ = scene_of(H.simple_doc(axes={"y": {"ticks": {"format": "fixed", "decimals": 1}}}), lang="en")
        self.assertFalse(any("," in t.get_text() for t in s.panels[0].ax.get_yticklabels()))

    def test_category_names_stay(self):
        raw = H.doc_with([{"id": "l", "type": "box", **H.CAT}])
        s, _ = scene_of(raw)
        self.assertEqual([t.get_text() for t in s.panels[0].ax.get_xticklabels()], ["A", "B", "C", "D"])

    def test_spine_and_grid(self):
        s, _ = scene_of(H.simple_doc(axes={"x": {"spine": {"position": "zero"}, "grid": {"major": True}}, "y": {"spine": {"visible": False}}}))
        ax = s.panels[0].ax
        self.assertEqual(ax.spines["bottom"].get_position(), ("data", 0.0))
        self.assertFalse(ax.spines["left"].get_visible())
        self.assertTrue(any(g.get_visible() for g in ax.get_xgridlines()))


class SpecialAxes(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_twin_y(self):
        raw = H.simple_doc()
        raw["panels"][0]["layers"].append({"id": "l2", "type": "line", "table": "t1", "x": "x", "y": "z", "on": "y2"})
        raw["panels"][0]["axes"] = {"y2": {"label": "Rechts", "scale": "log"}}
        s, n = scene_of(raw)
        self.assertEqual(n.items, [])
        p = s.panels[0]
        self.assertIn("y2", p.twins)
        self.assertEqual(p.twins["y2"].get_yscale(), "log")
        self.assertEqual(p.twins["y2"].get_ylabel(), "Rechts")
        h = F.hitmap(s)["panels"][0]["axes"]
        self.assertIn("y2", h)

    def test_twin_x_and_both(self):
        raw = H.simple_doc()
        raw["panels"][0]["layers"] += [{"id": "l2", "type": "line", "table": "t1", "x": "z", "y": "y", "on": "x2"},
                                       {"id": "l3", "type": "line", "table": "t1", "x": "z", "y": "z", "on": "x2y2"}]
        s, n = scene_of(raw)
        self.assertEqual(n.items, [])
        self.assertEqual(set(s.panels[0].twins), {"x2", "y2", "x2y2"})

    def test_secondary_axis(self):
        s, n = scene_of(H.simple_doc(axes={"x": {"secondary": {"forward": "x + 273.15", "inverse": "x - 273.15"}}, "x2": {"label": "T [K]"}}))
        self.assertEqual(n.items, [])
        self.assertIn("x", s.panels[0].secondary)
        self.assertEqual(s.panels[0].secondary["x"].get_xlabel(), "T [K]")

    def test_secondary_with_bad_pair_is_a_warning(self):
        s, n = scene_of(H.simple_doc(axes={"x": {"secondary": {"forward": "x + 1", "inverse": "x + 1"}}}))
        self.assertTrue(n.items)
        self.assertEqual(s.panels[0].secondary, {})

    def test_broken_y(self):
        s, n = scene_of(H.simple_doc(axes={"y": {"break": {"from": 4, "to": 5}}}))
        self.assertEqual(n.items, [])
        p = s.panels[0]
        self.assertEqual(len(p.segments), 2)
        self.assertEqual(p.segments[1].get_ylim()[1], 4.0)
        self.assertEqual(p.segments[0].get_ylim()[0], 5.0)
        self.assertEqual(len(F.hitmap(s)["panels"][0]["segments"]), 2)

    def test_broken_x(self):
        s, n = scene_of(H.simple_doc(axes={"x": {"break": {"from": 4, "to": 7, "ratio": 2}}}))
        self.assertEqual(n.items, [])
        p = s.panels[0]
        self.assertEqual(p.segments[0].get_xlim()[1], 4.0)
        self.assertEqual(p.segments[1].get_xlim()[0], 7.0)


class Layout(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_exact_size(self):
        notes = Notes()
        doc = D.normalise({**H.simple_doc(legend={"loc": "below", "ncol": 2}), "figure": {"width_mm": 127, "height_mm": 76.2}}, notes)
        out = F.render(doc, None, "de", "png", 100, notes)
        self.assertEqual((out["hitmap"]["image"]["width"], out["hitmap"]["image"]["height"]), (500, 300))
        import io
        from matplotlib import image as I
        arr = I.imread(io.BytesIO(out["image"]), format="png")
        self.assertEqual(arr.shape[:2], (300, 500))

    def test_grid_spans_and_letters(self):
        raw = {"tables": [H.line_table()], "figure": {"letters": True, "width_mm": 160, "height_mm": 120, "grid": {"rows": 2, "cols": 2}},
               "panels": [{"id": "a", "at": {"row": 0, "col": 0, "colspan": 2}, "layers": [{"type": "line", **H.T}]},
                          {"id": "b", "at": {"row": 1, "col": 0}, "layers": [{"type": "scatter", **H.T}]},
                          {"id": "c", "at": {"row": 1, "col": 1}, "layers": [{"type": "bar", **H.T}]}]}
        s, n = scene_of(raw)
        self.assertEqual(n.items, [])
        a, b, c = (p.ax.get_position() for p in s.panels)
        self.assertGreater(a.width, 1.5 * b.width)
        self.assertEqual(s.panels[1].ax.get_title(loc="left"), "(b)")

    def test_inset_and_shared_axis(self):
        raw = {"tables": [H.line_table()], "figure": {"grid": {"rows": 1, "cols": 2}, "width_mm": 160},
               "panels": [{"id": "a", "at": {"col": 0}, "layers": [{"type": "line", **H.T}]},
                          {"id": "b", "at": {"col": 1}, "share": {"y": "a"}, "layers": [{"type": "line", **H.T}]},
                          {"id": "i", "inset": {"of": "a", "x": .6, "y": .1, "w": .3, "h": .3}, "layers": [{"type": "line", **H.T}]}]}
        s, n = scene_of(raw)
        self.assertEqual(n.items, [])
        self.assertIn(s.by_id["i"].ax, s.by_id["a"].ax.child_axes)
        self.assertTrue(s.by_id["a"].ax.get_shared_y_axes().joined(s.by_id["a"].ax, s.by_id["b"].ax))

    def test_every_preset_and_palette(self):
        for preset in F.PRESETS:
            for pal in F.PALETTES:
                with self.subTest(preset=preset, palette=pal):
                    raw = H.simple_doc()
                    raw["figure"]["style"] = {"preset": preset, "palette": pal}
                    _, n = scene_of(raw)
                    self.assertEqual(n.items, [])

    def test_palette_order_starts_colour_blind_safe(self):
        self.assertEqual(list(F.PALETTES)[:2], ["okabe-ito", "tol-bright"])

    def test_every_legend_location(self):
        for loc in D.LEGEND_LOCS:
            with self.subTest(loc):
                raw = H.simple_doc(legend={"loc": loc})
                raw["panels"][0]["layers"].append({"id": "l2", "type": "line", "table": "t1", "x": "x", "y": "z", "label": "Zwei"})
                s, n = scene_of(raw)
                self.assertEqual(n.items, [])
                self.assertEqual(s.panels[0].ax.get_legend() is None, loc == "none")

    def test_below_legend_stays_inside(self):
        raw = H.simple_doc(legend={"loc": "below", "ncol": 3})
        raw["panels"][0]["layers"].append({"id": "l2", "type": "line", "table": "t1", "x": "x", "y": "z", "label": "Zwei"})
        s, _ = scene_of(raw)
        rend = s.fig.canvas.get_renderer()
        lg = s.panels[0].ax.get_legend()
        self.assertGreaterEqual(lg.get_window_extent(rend).y0, 0.0)
        self.assertLess(lg.get_window_extent(rend).y1, s.panels[0].ax.get_window_extent(rend).y0)

    def test_rc_applies(self):
        raw = H.simple_doc()
        raw["figure"]["style"] = {"rc": {"axes.linewidth": 3.0, "axes.prop_cycle": "x", "figure.hooks": ["os:system"]}}
        notes = Notes()
        doc = D.normalise(raw, notes)
        self.assertEqual(set(doc["figure"]["style"]["rc"]), {"axes.linewidth"})
        self.assertEqual(len(notes.items), 2)
        s, _ = scene_of(raw)
        self.assertEqual(s.panels[0].ax.spines["left"].get_linewidth(), 3.0)

    def test_invalid_rc_value_is_ignored(self):
        raw = H.simple_doc()
        raw["figure"]["style"] = {"rc": {"axes.linewidth": "thick"}}
        _, n = scene_of(raw)
        self.assertTrue(any("axes.linewidth" in x["en"] for x in n.items))


class Annotations(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_every_kind_in_every_system(self):
        for kind in D.NOTE_KINDS:
            for coords in D.NOTE_COORDS:
                with self.subTest(kind=kind, coords=coords):
                    n = {"id": "n1", "kind": kind, "coords": coords, "x": .2, "y": .2, "x2": .6, "y2": .6, "text": "Text", "value": 12.345, "unit": "MPa"}
                    s, notes = scene_of(H.simple_doc(notes=[n]))
                    self.assertEqual(notes.items, [])
                    hit = F.hitmap(s)["panels"][0]["notes"]
                    self.assertEqual(hit[0]["id"], "n1")

    def test_value_label_uses_comma(self):
        s, _ = scene_of(H.simple_doc(notes=[{"id": "n", "kind": "value", "x": 3, "y": 3, "value": 12.5, "digits": 1, "unit": "MPa", "text": "E ="}]))
        texts = [t.get_text() for t in s.panels[0].ax.texts]
        self.assertIn("E = 12,5 MPa", texts)

    def test_second_point_is_required(self):
        _, n = scene_of(H.simple_doc(notes=[{"id": "n", "kind": "arrow", "x": 1, "y": 1}]))
        self.assertTrue(n.items)

    def test_broken_mathtext_is_shown_literally(self):
        s, n = scene_of(H.simple_doc(title="$\\frac{1", notes=[{"id": "n", "kind": "text", "x": 3, "y": 3, "text": "a $ b"}]))
        self.assertEqual(n.items, [])
        s.fig.canvas.draw()


class HitMap(unittest.TestCase):
    def tearDown(self):
        plt.close("all")

    def test_pixels_and_limits(self):
        s, _ = scene_of(H.simple_doc(axes={"x": {"min": 0, "max": 10}, "y": {"min": 0, "max": 10}}), dpi=100)
        h = F.hitmap(s)
        self.assertEqual(h["image"]["dpi"], 100.0)
        p = h["panels"][0]
        self.assertEqual(p["axes"]["x"]["lim"], [0.0, 10.0])
        x0, y0, x1, y1 = p["box"]
        self.assertTrue(0 <= x0 < x1 <= h["image"]["width"])
        self.assertTrue(0 <= y0 < y1 <= h["image"]["height"])
        # a data point read back from its pixel
        raw = s.panels[0].ax.transData.transform((5.0, 5.0))
        fx = (raw[0] - x0) / (x1 - x0)
        fy = ((h["image"]["height"] - raw[1]) - y0) / (y1 - y0)
        self.assertAlmostEqual(fx, 0.5, places=2)
        self.assertAlmostEqual(fy, 0.5, places=2)

    def test_ids_of_everything(self):
        raw = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear"}], notes=[{"id": "n1", "kind": "text", "x": 2, "y": 3, "text": "t"}],
                           legend={"loc": "upper left"})
        s, _ = scene_of(raw)
        p = F.hitmap(s)["panels"][0]
        self.assertEqual(p["layers"][0]["id"], "l1")
        self.assertTrue(p["layers"][0]["pts"])
        self.assertEqual(p["fits"][0]["id"], "f1")
        self.assertEqual(p["notes"][0]["id"], "n1")
        self.assertIsNotNone(p["legend"])


if __name__ == "__main__":
    unittest.main()
