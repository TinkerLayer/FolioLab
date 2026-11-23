"""Composed figures: parts that are off until chosen, options, a second panel, the legend and spread number labels."""
import base64
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import labbundle  # noqa: E402
import labcompose as LC  # noqa: E402
import labstyle  # noqa: E402

PARTS = [{"id": "a", "label": "A"}, {"id": "a.nr", "label": "Numbers", "parent": "a"},
         {"id": "b", "label": "B", "off": True, "caption": "the b line", "steps": ["bstep"]}]
OPTS = [{"id": "x", "label": "x", "default": "t", "choices": [["t", "time"], ["e", "strain"]], "words": {"e": "strain-"}}]


def first(show=None, options=None):
    show = {"a", "a.nr"} if show is None else show
    fig, ax = plt.subplots(figsize=(4, 3))
    x = [0, 1, 2] if (options or {}).get("x", "t") == "t" else [0, 10, 20]
    if "a" in show:
        labstyle.layer(ax.plot(x, [1, 2, 3], label="line a"), "a")
    if "b" in show:
        labstyle.layer(ax.plot(x, [3, 2, 1], label="line b"), "b")
    ax.legend()
    fig.tight_layout()
    return fig


def second(show=None, options=None):
    fig, ax = plt.subplots()
    labstyle.layer(ax.bar([1, 2], [2, 3]), "bars")
    if "mean" in (show or ()):
        labstyle.layer(ax.axhline(2.5, label="mean"), "mean")
        ax.legend()
    return fig


def build(styles=None, describe=False, preview=None):
    b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
    b.add_figure(first, "one", "Curve over {opt:x}{?a| with a}{parts}.", parts=PARTS, options=OPTS, steps=["base"],
                 presets=[{"id": "p", "label": "Only b", "on": ["b", "nope"]}], name="Curve")
    b.add_panel(second, "two", "Second", "Bars{parts}.", parts=[{"id": "bars", "label": "Bars"},
                                                               {"id": "mean", "label": "Mean", "off": True, "caption": "the mean"}],
                steps=["pstep"])
    req = {"styles": styles or {}}
    if describe:
        req["describe_figures"] = True
    if preview:
        req["preview"] = preview
    b.set_source(req, {})
    return b.to_dict()


def item(d, fid="one"):
    return next(i for i in d["items"] if i.get("id") == fid)


class Declared(unittest.TestCase):
    def test_active_follows_default_choice_and_parent(self):
        self.assertEqual(LC.active(PARTS), {"a", "a.nr"})
        self.assertEqual(LC.active(PARTS, {"parts": {"b": {"hidden": False}}}), {"a", "a.nr", "b"})
        self.assertEqual(LC.active(PARTS, {"parts": {"a": {"hidden": True}}}), set())      # the numbers go with it

    def test_options_keep_only_real_choices(self):
        self.assertEqual(LC.clean_options([{"id": "x", "choices": [["t", "time"]]}]), [])
        o = LC.clean_options(OPTS)
        self.assertEqual(LC.chosen_options(o, {"options": {"x": "e"}}), {"x": "e"})
        self.assertEqual(LC.chosen_options(o, {"options": {"x": "bad"}}), {"x": "t"})
        self.assertEqual(LC.option_words("over {opt:x}", o, {"options": {"x": "e"}}), "over strain-")

    def test_presets_drop_unknown_parts(self):
        self.assertEqual(LC.clean_presets([{"id": "p", "on": ["a", "zz"]}], ["a"])[0]["on"], ["a"])


class LeavePoints(unittest.TestCase):
    """Single points left out of a fitted function: an option whose value is a list."""
    OPT = LC.points_option([1, 2, 3, 4, 5], "In the fit", " Not in the fit: no. {list}.", default=[4], min_left=3, needs="a", of="m1")

    def test_declared(self):
        o = LC.clean_options([self.OPT])[0]
        self.assertEqual((o["kind"], o["default"], o["min"], o["needs"], o["of"]), ("points", "4", 3, "a", "m1"))
        self.assertEqual(LC.clean_options([LC.points_option([1, 2, 3], "x", "y", min_left=3)]), [])    # none could go

    def test_chosen_points_in_order_unknown_dropped(self):
        o = LC.clean_options([self.OPT])
        self.assertEqual(LC.chosen_options(o), {"ohne": "4"})
        self.assertEqual(LC.chosen_options(o, {"options": {"ohne": "5, 2,99"}}), {"ohne": "2,5"})
        self.assertEqual(LC.chosen_options(o, {"options": {"ohne": ""}}), {"ohne": ""})
        self.assertEqual(LC.chosen_options(o, {"options": {"ohne": "1,2,3"}}), {"ohne": "4"})          # too few would stay

    def test_choice_made_on_another_series_does_not_apply(self):
        o = LC.clean_options([self.OPT])
        self.assertEqual(LC.chosen_options(o, {"options": {"ohne": "2", "ohne:of": "m1"}}), {"ohne": "2"})
        self.assertEqual(LC.chosen_options(o, {"options": {"ohne": "2", "ohne:of": "m2"}}), {"ohne": "4"})
        self.assertEqual(labstyle.clean({"options": {"ohne": "2", "ohne:of": "m2"}})["options"]["ohne:of"], "m2")

    def test_left_out_sentence_follows_the_citations(self):
        def make(show=None, options=None):
            fig, ax = plt.subplots(figsize=(3, 2))
            ax.plot([0, 1], [0, 1])
            return fig
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_citation("src", "misc", title="A source")
        b.add_figure(make, "one", "Fit.{opt:ohne}", cites=["src"], options=[self.OPT])
        b.styles = {"one": {"options": {"ohne": "1,2"}}}
        cap = next(i for i in b.to_dict()["items"] if i.get("id") == "one")["caption"]
        self.assertEqual(cap, "Fit~\\cite{src}. Not in the fit: no. 1, 2.")

    def test_caption_names_them_only_while_any_is_out(self):
        o = LC.clean_options([self.OPT])
        self.assertEqual(LC.option_words("Fit.{opt:ohne}", o, {"options": {"ohne": "1,2"}}), "Fit. Not in the fit: no. 1, 2.")
        self.assertEqual(LC.option_words("Fit.{opt:ohne}", o, {"options": {"ohne": ""}}), "Fit.")

    def test_long_list_survives_the_style(self):
        v = ",".join(str(i) for i in range(1, 120))
        self.assertEqual(labstyle.clean({"options": {"ohne": v}})["options"]["ohne"], v)

    def test_points_are_located_in_the_image(self):
        def make(show=None, options=None):
            fig, ax = plt.subplots(figsize=(4, 3))
            ax.plot([0, 1, 2], [0, 1, 2], "o")
            ax.set_xlim(0, 1.5)                          # point 3 is zoomed out of view
            ax._lab_points = [{"option": "ohne", "points": [(1, 0, 0), (3, 2, 2)]}, {"option": "ohne2", "points": [(2, 1, 1)]}]
            return fig
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(make, "one", "Fit.")
        b.set_source({"describe_figures": True, "preview": {"item": "one", "svg": True}}, {})
        pts = item(b.to_dict())["describe"]["now"]["points"]
        self.assertEqual([(p["option"], p["id"], p["panel"]) for p in pts], [("ohne", "1", 0), ("ohne2", "2", 0)])
        self.assertLess(pts[0]["x"], pts[1]["x"])
        self.assertGreater(pts[0]["y"], pts[1]["y"])     # from the top of the image


class InBundle(unittest.TestCase):
    def test_preview_returns_file_names_without_the_measurement(self):
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(first, "one", "Curve.", parts=PARTS, options=OPTS)
        b.set_source({"preview": {"item": "one", "svg": False}}, {"run.csv": b"private bytes"})
        d = b.to_dict()
        self.assertEqual(d["source"]["files"], {"run.csv": ""})
        self.assertEqual(d["source"]["request"]["preview"]["item"], "one")
        self.assertTrue(b.source["files"]["run.csv"])                           # the bundle itself keeps them
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(first, "one", "Curve.", parts=PARTS, options=OPTS)
        b.set_source({}, {"run.csv": b"kept"})
        self.assertEqual(base64.b64decode(b.to_dict()["source"]["files"]["run.csv"]), b"kept")

    def test_default_leaves_off_parts_out(self):
        it = item(build())
        self.assertEqual(it["caption"], "Curve over time with a.")
        self.assertEqual({p["id"]: p.get("shown", True) for p in it["parts"]}, {"a": True, "a.nr": True, "b": False})
        self.assertNotIn("two", [i.get("id") for i in build()["items"]])        # a panel is no figure of its own

    def test_switching_on_changes_drawing_caption_and_steps(self):
        d = build({"one": {"parts": {"b": {"hidden": False}, "a": {"hidden": True}}, "options": {"x": "e"}}}, describe=True)
        it = item(d)
        self.assertEqual(it["caption"], "Curve over strain- with the b line.")
        shown = {p["id"] for p in it["parts"] if p.get("shown", True)}
        self.assertEqual(shown, {"b"})
        self.assertEqual({e["part"] for e in it["describe"]["elements"] if e.get("part")}, {"b"})

    def test_catalogue_lists_parts_options_and_the_other_figure(self):
        c = item(build(describe=True))["describe"]["compose"]
        self.assertEqual([p["id"] for p in c["parts"]], ["a", "a.nr", "b"])
        self.assertEqual(c["presets"][0]["on"], ["b"])
        self.assertEqual([o["id"] for o in c["others"]], ["two"])
        self.assertEqual(c["others"][0]["name"], "Second")

    def test_two_panels_stay_vector_and_caption_names_both(self):
        d = build({"one": {"combine": {"figure": "two", "layout": "side", "parts": {"mean": {"hidden": False}}}}})
        it = item(d)
        self.assertEqual(it["caption"], "(a) Curve over time with a. (b) Bars with the mean.")
        pdf = base64.b64decode(d["files"][it["file"]])
        self.assertNotIn(b"/Subtype /Image", pdf)
        self.assertEqual(set(it["needs"]["steps"]), {"base", "pstep"})
        ids = {p["id"]: p.get("shown", True) for p in it["parts"]}
        self.assertTrue(ids["b:mean"])

    def test_missing_second_figure_falls_back_to_the_first(self):
        it = item(build({"one": {"combine": {"figure": "gone"}}}))
        self.assertEqual(it["caption"], "Curve over time with a.")

    def test_drawn_figure_joins_as_image(self):
        drawn = first()
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(first, "one", "One.", parts=PARTS)
        b.add_figure(drawn, "old", "Old.")
        b.set_source({"styles": {"one": {"combine": {"figure": "old"}}}}, {})
        d = b.to_dict()
        self.assertIn(b"/Subtype /Image", base64.b64decode(d["files"][item(d)["file"]]))
        self.assertNotIn("parts", item(d))        # one panel declares nothing: the report keeps every methods step


class Legend(unittest.TestCase):
    def _fig(self):
        fig, ax = plt.subplots(figsize=(4, 3))
        ax.plot([0, 1], [0, 1], label="one")
        ax.plot([0, 1], [1, 0], label="two")
        ax.legend()
        return fig, ax

    def test_clean_keeps_position_and_columns(self):
        s = labstyle.clean({"legend": {"loc": "below", "ncol": 2, "at": {"0": [0.5, 0.9], "x": [1, 1], "1": [9, 9]}}})
        self.assertEqual(s["legend"]["loc"], "below")
        self.assertEqual(s["legend"]["ncol"], 2)
        self.assertEqual(sorted(s["legend"]["at"]), ["0", "1"])     # "x" is no axes
        self.assertEqual(s["legend"]["at"]["1"], [2.5, 2.5])        # kept near the figure

    def test_dragged_legend_sits_where_it_was_dropped(self):
        fig, ax = self._fig()
        labstyle.apply(fig, {"legend": {"at": {"0": [0.25, 0.75]}}})
        fig.draw_without_rendering()
        e = ax.get_legend().get_window_extent(fig._get_renderer())
        x, y = ax.transAxes.inverted().transform((e.x0, e.y1))
        self.assertAlmostEqual(x, 0.25, delta=0.02)
        self.assertAlmostEqual(y, 0.75, delta=0.02)
        plt.close(fig)

    def test_legend_below_stays_under_the_axis(self):
        fig, ax = self._fig()
        ax.set_xlabel("x")
        labstyle.apply(fig, {"legend": {"loc": "below", "ncol": 2}})
        fig.draw_without_rendering()
        r = fig._get_renderer()
        self.assertLess(ax.get_legend().get_window_extent(r).y1, ax.xaxis.get_tightbbox(r).y1)
        plt.close(fig)

    def test_wide_legend_gets_fewer_columns_in_a_panel(self):
        fig = plt.figure(figsize=(6, 3), layout="constrained")
        a, _b = fig.subfigures(1, 2)
        ax = a.subplots()
        for k in range(4):
            ax.plot([0, 1], [k, k], label=f"a rather long legend entry number {k}")
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncols=4)
        labstyle.fit_legends(fig)
        labstyle.legends_below(fig)
        self.assertEqual(ax.get_legend()._ncols, 1)
        plt.close(fig)


    def test_wide_legend_beside_the_plot_does_not_collapse_a_panel(self):
        import warnings

        def wide(show=None, options=None):
            fig, ax = plt.subplots(figsize=(6.4, 3.6))
            for k in range(4):
                ax.plot([0, 1], [k, k + 1], label=f"A rather long legend entry number {k} with its unit [N/mm]")
            ax.legend()
            return fig
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(wide, "a", "A.", parts=[{"id": "x", "label": "x"}])
        b.add_panel(second, "b", "B", "B.", parts=[{"id": "bars", "label": "Bars"}])
        b.set_source({"styles": {"a": {"legend": {"loc": "outside"}, "combine": {"figure": "b"}}}}, {})
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            d = b.to_dict()
        self.assertTrue(d["files"][item(d, "a")["file"]])


    def test_long_legend_inside_the_plot_does_not_collapse_a_panel(self):
        import warnings

        def wide(show=None, options=None):
            fig, ax = plt.subplots(figsize=(6.4, 3.6))
            for k in range(5):
                ax.plot([0, 1], [k, k + 1], label=f"A very long legend entry inside the plot number {k} with its unit [N/mm]")
            ax.legend(loc="upper left")
            return fig
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(wide, "a", "A.", parts=[{"id": "x", "label": "x"}])
        b.add_panel(second, "b", "B", "B.", parts=[{"id": "bars", "label": "Bars"}])
        b.set_source({"styles": {"a": {"combine": {"figure": "b"}}}}, {})
        with warnings.catch_warnings():
            warnings.simplefilter("error", UserWarning)
            self.assertTrue(b.to_dict()["files"])

    def test_twin_axes_keep_their_entries_when_the_legend_moves(self):
        fig, ax = plt.subplots()
        twin = ax.twinx()
        a, = ax.plot([0, 1], [0, 1], label="mass")
        b, = twin.plot([0, 1], [1, 0], label="DTG")
        ax.legend([a, b], ["mass", "DTG"])
        labstyle.apply(fig, {"legend": {"loc": "below", "ncol": 2}})
        self.assertEqual([t.get_text() for t in ax.get_legend().get_texts()], ["mass", "DTG"])
        plt.close(fig)

    def test_hidden_twin_curve_leaves_the_legend(self):
        fig, ax = plt.subplots()
        twin = ax.twinx()
        a, = ax.plot([0, 1], [0, 1], label="mass")
        b, = twin.plot([0, 1], [1, 0], label="DTG")
        ax.legend([a, b], ["mass", "DTG"])
        b.set_visible(False)
        labstyle.apply(fig, {"legend": {"loc": "upper left"}})
        self.assertEqual([t.get_text() for t in ax.get_legend().get_texts()], ["mass"])
        plt.close(fig)


class Spread(unittest.TestCase):
    def test_overlapping_labels_move_apart(self):
        fig, ax = plt.subplots(figsize=(3, 2))
        ax.set_xlim(0, 10)
        ax.set_ylim(0, 10)
        xs = [5, 5.05, 5.1, 5.15]
        ax.plot(xs, [5] * 4, "o", ls="none")
        labels = [ax.annotate(str(i), (x, 5), textcoords="offset points", xytext=(4, 3), fontsize=8) for i, x in enumerate(xs)]
        self.assertGreater(labstyle.spread_labels(fig), 0)
        fig.draw_without_rendering()
        r = fig._get_renderer()
        boxes = [t.get_window_extent(r) for t in labels]
        for i, p in enumerate(boxes):
            for q in boxes[i + 1:]:
                self.assertFalse(p.overlaps(q))
        plt.close(fig)


    def _combined(self, spec, first_spreads, second_spreads):
        seen = {}

        def labelled(key):
            def make(show=None, options=None):
                fig, ax = plt.subplots(figsize=(3, 2))
                ax.set_xlim(0, 10)
                ax.set_ylim(0, 10)
                seen[key] = [ax.annotate(str(i), (5 + i * 0.05, 5), textcoords="offset points", xytext=(4, 3), fontsize=8)
                             for i in range(4)]
                return fig
            return make
        b = labbundle.Bundle("zugversuch", "Pull", "Test", lang="en")
        b.add_figure(labelled("a"), "a", "A.", parts=[{"id": "x", "label": "x"}], spread=first_spreads)
        b.add_panel(labelled("b"), "b", "B", "B.", parts=[{"id": "y", "label": "y"}], spread=second_spreads)
        b.set_source({"styles": {"a": {"combine": {"figure": "b"}, **spec}}}, {})
        b.to_dict()
        return {k: any(t.xyann != (4, 3) for t in v) for k, v in seen.items()}

    def test_each_panel_spreads_as_declared(self):
        self.assertEqual(self._combined({}, False, True), {"a": False, "b": True})
        self.assertEqual(self._combined({}, True, False), {"a": True, "b": False})

    def test_user_choice_holds_for_both_panels(self):
        self.assertEqual(self._combined({"spread": True}, False, False), {"a": True, "b": True})
        self.assertEqual(self._combined({"spread": False}, True, True), {"a": False, "b": False})


class OldSpecs(unittest.TestCase):
    def test_spec_with_only_hidden_parts_still_works(self):
        it = item(build({"one": {"parts": {"a": {"hidden": True}}}}))
        self.assertEqual(it["caption"], "Curve over time.")


if __name__ == "__main__":
    unittest.main()
