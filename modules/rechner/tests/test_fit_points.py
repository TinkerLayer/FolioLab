"""Einzelne Punkte aus einer Anpassung nehmen, nur für eine Abbildung (labcompose.points_option)."""
import base64
import copy
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402

import labcompose  # noqa: E402
from rechner import bundle as B  # noqa: E402
from rechner import fitpoints as FP  # noqa: E402
from rechner import graph as G  # noqa: E402
from rechner import plots as P  # noqa: E402

VIEW = {"xmin": -1, "xmax": 7, "ymin": -5, "ymax": 60}
XS = ["1", "2", "3", "4", "5", "6"]
YS = ["2", "4", "30", "8", "10", "12"]            # y = 2 x, Zeile 3 ist der Ausreisser


def table(tid="t", x="x1", y="y1", xs=XS, ys=YS):
    return {"id": tid, "kind": "table", "table": {"cols": [{"name": x, "values": list(xs)}, {"name": y, "values": list(ys)}]}}


def request(rows, styles=None, **extra):
    req = {"values": [], "envs": [{"id": "e1", "name": "Blatt", "items": []}], "angle": "rad", "lang": "de",
           "plots": [{"title": "Messung", "view": VIEW, "env": "", "rows": rows}], **extra}
    if styles is not None:
        req["styles"] = {"diagramm1": styles}
    return req


def figure_item(bundle, fid="diagramm1"):
    return next(i for i in bundle["items"] if i.get("id") == fid and i.get("kind") == "figure")


def options_of(rows, lang="de"):
    out = {}
    plot = {"view": VIEW, "rows": rows}
    res, _fns = G.evaluate(plot, {}, lang, out)
    items, _data = G.plan(plot, res, lang)
    return G.fit_choices(items, out, "diagramm1")


def drawn(rows, options=None, show=None, lang="de"):
    """Das Bild und seine Achsen, gezeichnet wie im Bericht."""
    handles = {}
    plot = {"view": VIEW, "rows": rows}
    res, fns = G.evaluate(plot, {}, lang, handles)
    items, _data = G.plan(plot, res, lang)
    fits = G.fit_choices(items, handles, "diagramm1")
    stats = G.key_figures(plot, res, items, lang)
    fig = G.painter(plot, items, lang, None, [], stats, res, fns, fits)(show=show, options=options)
    plt.close(fig)
    return fig, fig.axes[0], fits


def legend_texts(ax):
    return [t.get_text() for t in ax.get_legend().get_texts()]


class Regression(unittest.TestCase):
    ROWS = [table(), {"id": "r", "src": "y1 ~ m x1"}]

    def test_option_is_declared(self):
        fits = options_of(self.ROWS)
        self.assertEqual(len(fits), 1)
        opt = labcompose.clean_options(FP.options(fits, "Messung", "de"))[0]
        self.assertEqual(opt["id"], "ohne-r")
        self.assertEqual([c[0] for c in opt["choices"]], ["1", "2", "3", "4", "5", "6"])
        self.assertEqual(opt["min"], 2)                     # ein Parameter: mehr als einer muss bleiben
        self.assertEqual(opt["label"], "Punkte im Ausgleich")
        self.assertEqual(opt["needs"], "z.r")
        self.assertEqual(opt["of"], "diagramm1:r")
        self.assertIn("Werte im Bericht", opt["hint"])
        en = labcompose.clean_options(FP.options(options_of(self.ROWS, "en"), "Run.", "en"))[0]
        self.assertEqual(en["label"], "Points in the fit")
        self.assertEqual(en["text"], " Not in the fit: no. {list}.")

    def test_outlier_brings_the_parameter_back(self):
        full = G.compute({"rows": self.ROWS, "view": VIEW})["rows"]["r"]["params"]["m"]
        self.assertGreater(abs(full - 2.0), 0.3)
        fits = options_of(self.ROWS)
        new, fn = fits[0]["refit"]([2])
        self.assertAlmostEqual(new["params"]["m"], 2.0, places=6)
        self.assertAlmostEqual(new["r2"], 1.0, places=9)
        self.assertEqual(new["n"], 5)
        self.assertAlmostEqual(float(fn(4.0)), 8.0, places=5)

    def test_drawing_follows_and_the_point_stays_hollow(self):
        _f, whole, _fits = drawn(self.ROWS)
        _f, ax, _fits = drawn(self.ROWS, {"ohne-r": "3"})
        before = next(t for t in legend_texts(whole) if t.startswith("y1 ~"))
        after = next(t for t in legend_texts(ax) if t.startswith("y1 ~"))
        self.assertNotEqual(before, after)
        self.assertIn("m = 2", after)
        self.assertIn("R² = 1,0000", after)
        hollow = next(l for l in ax.get_lines() if l.get_label() == "nicht im Ausgleich")
        self.assertEqual(hollow.get_markerfacecolor(), "white")
        self.assertEqual(list(hollow.get_xdata()), [3.0])
        self.assertEqual(list(hollow.get_ydata()), [30.0])
        curve = next(l for l in ax.get_lines() if l.get_label().startswith("y1 ~"))
        k = len(curve.get_xdata()) // 2
        self.assertAlmostEqual(curve.get_ydata()[k], 2 * curve.get_xdata()[k], places=4)

    def test_hollow_point_goes_with_its_curve_and_data(self):
        word = "nicht im Ausgleich"
        labels = lambda ax: [l.get_label() for l in ax.get_lines()]     # noqa: E731
        self.assertIn(word, labels(drawn(self.ROWS, {"ohne-r": "3"}, {"z.r", "z.t.1"})[1]))
        self.assertNotIn(word, labels(drawn(self.ROWS, {"ohne-r": "3"}, {"z.r"})[1]))      # Messpunkte aus
        off = drawn(self.ROWS, {"ohne-r": "3"}, {"z.t.1"})[1]                              # Kurve aus
        self.assertNotIn(word, labels(off))
        self.assertEqual(off._lab_points, [])

    def test_nothing_left_out_draws_as_before(self):
        def lines(ax):
            return [(l.get_label(), l.get_xdata().tolist() if hasattr(l.get_xdata(), "tolist") else list(l.get_xdata()),
                     l.get_ydata().tolist() if hasattr(l.get_ydata(), "tolist") else list(l.get_ydata()))
                    for l in ax.get_lines()]
        plot = {"view": VIEW, "rows": self.ROWS}
        res, _fns = G.evaluate(plot, {}, "de")
        items, _data = G.plan(plot, res, "de")
        old = G.painter(plot, items, "de")()                # ohne die neuen Angaben
        plt.close(old)
        def image(f):
            buf = io.BytesIO()
            f.savefig(buf, format="png", dpi=80)
            return buf.getvalue()
        pixels = image(old)
        for opts in (None, {}, {"ohne-r": ""}):
            fig, ax, _fits = drawn(self.ROWS, opts)
            self.assertEqual(repr(lines(ax)), repr(lines(old.axes[0])))
            self.assertEqual(legend_texts(ax), legend_texts(old.axes[0]))
            self.assertEqual(image(fig), pixels)

    def test_bundle_caption_and_report_values(self):
        plain = B.build(request(copy.deepcopy(self.ROWS)), lang="de")
        none = B.build(request(copy.deepcopy(self.ROWS), {"options": {"ohne-r": ""}}), lang="de")
        chosen = B.build(request(copy.deepcopy(self.ROWS), {"options": {"ohne-r": "3,5"}}), lang="de")
        self.assertEqual(figure_item(plain)["caption"], "Messung")
        self.assertEqual(figure_item(none)["caption"], "Messung")
        self.assertEqual(figure_item(chosen)["caption"], "Messung. Nicht im Ausgleich: Nr. 3, 5.")
        text = "text-diagramm1-anpassung.tex"
        self.assertEqual(plain["files"][text], chosen["files"][text])       # der Text bleibt beim Ausgleich über alle
        self.assertNotEqual(none["files"]["fig/diagramm1.png"], chosen["files"]["fig/diagramm1.png"])

    def test_points_on_the_curve_follow(self):
        rows = [table(ys=["0", "2", "20", "6", "8", "10"]), {"id": "r", "src": "y1 ~ m x1 + b"}]     # y = 2 x - 2
        plot = {"view": VIEW, "rows": rows}
        handles = {}
        res, fns = G.evaluate(plot, {}, "de", handles)
        items, _data = G.plan(plot, res, "de")
        pts = G.report_points(fns, {it["row"]: it["part"] for it in items if it.get("row") in fns}, G.view_bounds(plot))
        fits = G.fit_choices(items, handles, "diagramm1")
        fig = G.painter(plot, items, "de", None, pts, [], res, fns, fits)(
            show={"z.r", "z.t.1", "poi.null"}, options={"ohne-r": "3"})
        plt.close(fig)
        root = next(l for l in fig.axes[0].get_lines() if l.get_label() == "Nullstellen")
        self.assertAlmostEqual(float(root.get_xdata()[0]), 1.0, places=5)

    def test_second_panel_of_a_combination(self):
        req = request(copy.deepcopy(self.ROWS), {"options": {"ohne-r": "3"},
                                                 "combine": {"figure": "diagramm2", "options": {"ohne-r": "5"}}},
                      describe_figures=True)
        req["plots"].append({"title": "Zweite", "view": VIEW, "env": "", "rows": copy.deepcopy(self.ROWS)})
        it = figure_item(B.build(req, lang="de"))
        self.assertEqual(it["caption"], "(a) Messung. Nicht im Ausgleich: Nr. 3. (b) Zweite. Nicht im Ausgleich: Nr. 5.")
        self.assertEqual({p["panel"] for p in it["describe"]["now"]["points"]}, {0, 1})

    def test_stopped_title_and_parts_words_keep_their_place(self):
        fits = options_of(self.ROWS)
        cap = FP.caption("Messung.", fits)
        opts = labcompose.clean_options(FP.options(fits, "Messung.", "de"))
        words = labcompose.option_words(cap, opts, {"options": {"ohne-r": "3"}})
        from labbundle import compose_caption
        parts = [{"id": "poi.max", "caption": "den Hochpunkten", "cites": [], "note": ""}]
        self.assertEqual(compose_caption(words, [], parts, {"poi.max": True, "z.r": True}, "de")[0],
                         "Messung mit den Hochpunkten. Nicht im Ausgleich: Nr. 3.")
        self.assertEqual(compose_caption(labcompose.option_words(cap, opts), [], parts, {"poi.max": True, "z.r": True}, "de")[0],
                         "Messung mit den Hochpunkten.")
        self.assertEqual(compose_caption(words, [], [], {"z.r": False}, "de")[0], "Messung.")   # ohne Kurve kein Zusatz

    def test_describe_has_clickable_points(self):
        req = request(copy.deepcopy(self.ROWS), {"options": {"ohne-r": "3"}}, describe_figures=True,
                      preview={"item": "diagramm1", "svg": True})
        it = figure_item(B.build(req, lang="de"))
        pts = it["describe"]["now"]["points"]
        self.assertEqual([p["id"] for p in pts], XS)
        self.assertTrue(all(p["option"] == "ohne-r" and 0 <= p["x"] <= 1 and 0 <= p["y"] <= 1 for p in pts))
        self.assertIn("nicht im Ausgleich", [e.get("text") for e in it["describe"]["elements"]])
        self.assertEqual(it["describe"]["compose"]["options"][0]["id"], "ohne-r")

    def test_old_saved_style_behaves_as_before(self):
        a = B.build(request(copy.deepcopy(self.ROWS), {"font_size": 9}), lang="de")
        self.assertEqual(figure_item(a)["caption"], "Messung")

    def test_too_few_and_too_many_points(self):
        three = [table(xs=["1", "2"], ys=["2", "4"]), {"id": "r", "src": "y1 ~ m x1"}]     # 2 Punkte, 2 müssen bleiben
        self.assertEqual(options_of(three), [])
        it = figure_item(B.build(request(three), lang="de"))
        self.assertEqual(it["caption"], "Messung")
        at = [str(i) for i in range(1, 61)]
        many = [table(xs=at, ys=[str(2 * i) for i in range(1, 61)]), {"id": "r", "src": "y1 ~ m x1"}]
        self.assertEqual(len(options_of(many)), 1)
        over = [str(i) for i in range(1, 62)]
        lots = [table(xs=over, ys=[str(2 * i) for i in range(1, 62)]), {"id": "r", "src": "y1 ~ m x1"}]
        self.assertEqual(options_of(lots), [])
        self.assertNotIn("{opt", figure_item(B.build(request(lots), lang="de"))["caption"])

    def test_gaps_keep_the_table_row_numbers(self):
        rows = [table(xs=["1", "", "3", "4", "5"], ys=["2", "9", "6", "40", "10"]), {"id": "r", "src": "y1 ~ m x1"}]
        fits = options_of(rows)
        self.assertEqual([p[0] for p in fits[0]["points"]], [1, 3, 4, 5])
        _f, ax, _fits = drawn(rows, {"ohne-r": "4"})
        self.assertIn("m = 2", next(t for t in legend_texts(ax) if t.startswith("y1 ~")))

    def test_parameters_for_other_rows_keep_the_full_fit(self):
        rows = [*self.ROWS, {"id": "o", "src": "y = m*x"}]
        full = G.compute({"rows": rows, "view": VIEW})["rows"]["r"]["params"]["m"]
        _f, ax, _fits = drawn(rows, {"ohne-r": "3"})
        other = next(l for l in ax.get_lines() if l.get_label().startswith("y = m"))
        x, y = other.get_xdata(), other.get_ydata()
        self.assertAlmostEqual(y[len(x) // 2], full * x[len(x) // 2], places=6)

    def test_scaled_lhs_keeps_its_normalisation(self):
        rows = [table(ys=["2", "4", "6", "8", "10", "30"]), {"id": "r", "src": "y1/max(y1) ~ m x1"}]
        fits = options_of(rows)
        new, _fn = fits[0]["refit"]([5])
        self.assertAlmostEqual(new["params"]["m"], 2.0 / 30.0, places=6)    # max(y1) bleibt 30

    def test_failed_refit_says_so(self):
        rows = [table(xs=["1", "1", "2", "2"], ys=["1", "2", "3", "4"]), {"id": "r", "src": "y1 ~ m x1"}]
        fits = options_of(rows)

        def boom(omit):
            raise G.E.CalcError("nein")
        fits[0]["refit"] = boom
        plot = {"view": VIEW, "rows": rows}
        res, fns = G.evaluate(plot, {}, "de")
        items, _data = G.plan(plot, res, "de")
        fig = G.painter(plot, items, "de", None, [], [], res, fns, fits)(options={"ohne-r": "1"})
        plt.close(fig)
        self.assertTrue(any("nicht berechenbar" in t for t in legend_texts(fig.axes[0])))


class TwoRegressions(unittest.TestCase):
    ROWS = [table(), table("u", "x2", "y2", ys=["3", "6", "9", "12", "50", "18"]),
            {"id": "r", "src": "y1 ~ m x1"}, {"id": "s", "src": "y2 ~ k x2"}]

    def test_each_has_its_own_choice(self):
        fits = options_of(self.ROWS)
        self.assertEqual([f["id"] for f in fits], ["ohne-r", "ohne-s"])
        opts = labcompose.clean_options(FP.options(fits, "Messung", "de"))
        self.assertEqual(opts[0]["label"], "Punkte im Ausgleich: y1")
        self.assertEqual(opts[1]["label"], "Punkte im Ausgleich: y2")
        self.assertIn("(y2)", opts[1]["text"])
        self.assertNotEqual(opts[0]["of"], opts[1]["of"])

    def test_they_are_independent(self):
        _f, whole, _x = drawn(self.ROWS)
        _f, ax, _x = drawn(self.ROWS, {"ohne-r": "3"})
        lab = lambda a, h: next(t for t in legend_texts(a) if t.startswith(h))   # noqa: E731
        self.assertNotEqual(lab(whole, "y1 ~"), lab(ax, "y1 ~"))
        self.assertEqual(lab(whole, "y2 ~"), lab(ax, "y2 ~"))
        _f, both, _x = drawn(self.ROWS, {"ohne-r": "3", "ohne-s": "5"})
        self.assertIn("m = 2", lab(both, "y1 ~"))
        self.assertIn("k = 3", lab(both, "y2 ~"))
        self.assertIn("nicht im Ausgleich: y1", legend_texts(both))
        self.assertIn("nicht im Ausgleich: y2", legend_texts(both))

    def test_caption_names_which(self):
        it = figure_item(B.build(request(copy.deepcopy(self.ROWS), {"options": {"ohne-s": "5"}}), lang="de"))
        self.assertEqual(it["caption"], "Messung. Nicht im Ausgleich (y2): Nr. 5.")

    def test_clickable_points_of_both(self):
        req = request(copy.deepcopy(self.ROWS), {}, describe_figures=True)
        pts = figure_item(B.build(req, lang="de"))["describe"]["now"]["points"]
        self.assertEqual({p["option"] for p in pts}, {"ohne-r", "ohne-s"})

    def test_a_shared_parameter_name_draws_each_with_its_own_value(self):
        rows = [table(ys=["2", "4", "6", "8", "10", "12"]), table("u", "x2", "y2", ys=["5", "10", "15", "20", "25", "30"]),
                {"id": "r", "src": "y1 ~ a x1"}, {"id": "s", "src": "y2 ~ a x2"}]
        res = G.compute({"rows": rows, "view": VIEW})["rows"]
        for rid, slope in (("r", 2), ("s", 5)):
            self.assertAlmostEqual(res[rid]["params"]["a"], slope, places=5)
            line = [(x, y) for x, y in zip(res[rid]["x"], res[rid]["y"]) if x is not None and y is not None and abs(x) > 0.5]
            self.assertTrue(line)
            for x, y in line[::40]:
                self.assertAlmostEqual(y / x, slope, places=4)

    def test_same_quantity_twice_is_told_apart(self):
        rows = [table(), {"id": "r", "src": "y1 ~ m x1"}, {"id": "s", "src": "y1 ~ k x1^2"}]
        names = [f["name"] for f in options_of(rows)]
        self.assertEqual(len(set(names)), 2)


class FitRow(unittest.TestCase):
    ROWS = [table(), {"id": "f", "kind": "fit", "of": "t", "model": "lin"}]

    def test_refit_and_caption(self):
        fits = options_of(self.ROWS)
        self.assertEqual(fits[0]["min"], 3)                 # zwei Parameter
        _f, ax, _x = drawn(self.ROWS, {"ohne-f": "3"})
        self.assertTrue(any("R² = 1,0000" in t for t in legend_texts(ax)))
        self.assertIn("nicht im Ausgleich", legend_texts(ax))
        it = figure_item(B.build(request(copy.deepcopy(self.ROWS), {"options": {"ohne-f": "3"}}), lang="de"))
        self.assertEqual(it["caption"], "Messung. Nicht im Ausgleich: Nr. 3.")

    def test_fit_on_the_second_column(self):
        rows = [{"id": "t", "kind": "table", "table": {"cols": [{"name": "x1", "values": XS}, {"name": "y1", "values": XS},
                                                                {"name": "y2", "values": YS}]}},
                {"id": "f", "kind": "fit", "of": "t", "y": "y2", "model": "prop"}]
        fits = options_of(rows)
        self.assertEqual(fits[0]["data"], "z.t.2")
        self.assertEqual(fits[0]["points"][2], (3, 3.0, 30.0))
        new, _fn = fits[0]["refit"]([2])
        self.assertAlmostEqual(new["params"][0]["value"], 2.0, places=9)

    def test_points_the_model_cannot_use_are_not_offered(self):
        rows = [table(xs=["-1", "1", "2", "3", "4"], ys=["1", "1", "2", "3", "4"]),
                {"id": "f", "kind": "fit", "of": "t", "model": "log"}]
        self.assertEqual([p[0] for p in options_of(rows)[0]["points"]], [2, 3, 4, 5])


class LegacyPlot(unittest.TestCase):
    FN = {"kind": "data", "fit": "lin", "name": "Messdaten",
          "data": {"x": [1, 2, 3, 4, 5, 6], "y": [2, 4, 30, 8, 10, 12]}}

    def req(self, styles=None):
        out = {"sheet": {"values": [], "cards": []}, "ctx": {},
               "plots": [{"title": "Alt", "functions": [copy.deepcopy(self.FN)], "view": VIEW}]}
        if styles is not None:
            out["styles"] = {"diagramm1": styles}
        return out

    def test_option_and_refit(self):
        ctx = P.make_ctx({})
        plot = {"functions": [self.FN], "view": VIEW}
        items, _f, stats = P.plan(plot, ctx, "de")
        fits = P.fit_choices(plot, items, "diagramm1")
        self.assertEqual((fits[0]["id"], fits[0]["min"]), ("ohne-f-0-fit", 3))
        fig = P.figure(plot, ctx, "de", None, None, items, [], stats, fits, {"ohne-f-0-fit": "3"})
        plt.close(fig)
        ax = fig.axes[0]
        self.assertTrue(any("R² = 1,0000" in t for t in legend_texts(ax)))
        hollow = next(l for l in ax.get_lines() if l.get_label() == "nicht im Ausgleich")
        self.assertEqual(list(hollow.get_ydata()), [30.0])
        fit = next(l for l in ax.get_lines() if l.get_label().startswith("Gerade"))
        k = len(fit.get_xdata()) // 2
        self.assertAlmostEqual(fit.get_ydata()[k], 2 * fit.get_xdata()[k], places=5)

    def test_bundle(self):
        plain = B.build(self.req(), lang="de")
        chosen = B.build(self.req({"options": {"ohne-f-0-fit": "3"}, "font_size": 9}), lang="de")
        self.assertEqual(figure_item(plain)["caption"], "Alt")
        self.assertEqual(figure_item(chosen)["caption"], "Alt. Nicht im Ausgleich: Nr. 3.")
        self.assertEqual(base64.b64decode(plain["files"]["text-diagramm1-anpassung.tex"]),
                         base64.b64decode(chosen["files"]["text-diagramm1-anpassung.tex"]))

    def test_describe_points(self):
        req = {**self.req({}), "describe_figures": True, "preview": {"item": "diagramm1"}}
        pts = figure_item(B.build(req, lang="de"))["describe"]["now"]["points"]
        self.assertEqual([p["id"] for p in pts], ["1", "2", "3", "4", "5", "6"])

    def test_too_few_points(self):
        plot = {"functions": [{**self.FN, "data": {"x": [1, 2, 3], "y": [1, 2, 3]}}], "view": VIEW}
        items = P.plan(plot, P.make_ctx({}), "de")[0]
        self.assertEqual(P.fit_choices(plot, items, "diagramm1"), [])


if __name__ == "__main__":
    unittest.main()
