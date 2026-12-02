"""laboverlay: reference curves on a figure, in the module's view and in the report."""
import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import labbundle as LB  # noqa: E402
import laboverlay as O  # noqa: E402
import labproject as LP  # noqa: E402
import labstyle as S  # noqa: E402
from labbundle import Bundle  # noqa: E402


def stress_fig():
    fig, ax = plt.subplots(figsize=(5, 3.5))
    ax.plot([0, 1, 2, 3], [0, 100, 180, 200], label="Messung")
    ax.set_xlabel("Dehnung [%]")
    ax.set_ylabel("Spannung [MPa]")
    ax.set_xlim(0, 3)
    ax.set_ylim(0, 220)
    ax.legend()
    return fig


def curve(**kw):
    return {"id": "r1", "name": "Vergleich", "x": [0, 1, 2], "y": [0, 50, 90], "xunit": "%", "yunit": "MPa", **kw}


def build(styles=None, **req):
    b = Bundle("x", "X", "T", "de")
    b.add_figure(stress_fig(), "a", "Kurve.")
    b.set_source({**({"styles": styles} if styles is not None else {}), **req}, {})
    return b.to_dict()


class Clean(unittest.TestCase):
    def test_needs_two_points_and_equal_lengths(self):
        self.assertIsNone(O.clean_one({"x": [1], "y": [2]}))
        self.assertIsNone(O.clean_one({"x": [1, 2], "y": [2]}))
        self.assertIsNone(O.clean_one({"x": [1, None], "y": [2, 3]}))
        self.assertIsNone(O.clean_one("no curve"))

    def test_bad_values_become_defaults(self):
        c = O.clean_one({"x": [1, 2, "a"], "y": [3, 4, 5], "color": "red;", "ls": "wavy", "lw": 99, "ax": -3, "id": "../x"}, 1)
        self.assertEqual(c["color"], O.PALETTE[1])
        self.assertEqual(c["ls"], O.LINESTYLES[1])
        self.assertEqual(c["lw"], 6)
        self.assertEqual(c["ax"], 0)
        self.assertEqual(c["id"], "r1")
        self.assertIsNone(c["x"][2])
        self.assertTrue(c["on"])

    def test_off_stays_off(self):
        self.assertFalse(O.clean_one(curve(on=False))["on"])

    def test_limit_and_unique_ids(self):
        got = O.clean([curve() for _ in range(O.MAX_CURVES + 3)])
        self.assertEqual(len(got), O.MAX_CURVES)
        self.assertEqual(len({c["id"] for c in got}), O.MAX_CURVES)

    def test_palette_is_distinct(self):
        self.assertEqual(len(set(O.PALETTE)), len(O.PALETTE))

    def test_thin_keeps_the_peak(self):
        n = O.MAX_POINTS * 4
        y = [0.0] * n
        y[1234] = 9.0
        xs, ys = O.thin(list(range(n)), y)
        self.assertLessEqual(len(xs), O.MAX_POINTS + 2)
        self.assertIn(9.0, ys)
        self.assertEqual((xs[0], xs[-1]), (0, n - 1))


class Units(unittest.TestCase):
    def test_axis_unit(self):
        for label, unit in (("Spannung [MPa]", "MPa"), ("Strain / %", "%"), ("Force in N", "N"), ("T (°C)", "°C"),
                            ("Strain [%] (apparent)", "%"), ("Zeit", ""), ("Probe (neu)", "")):
            self.assertEqual(O.axis_unit(label), unit, label)

    def test_conversion(self):
        self.assertAlmostEqual(O.conversion("GPa", "MPa")["scale"], 1000)
        k = O.conversion("°C", "K")
        self.assertTrue(k["ok"])
        self.assertAlmostEqual(25 * k["scale"] + k["offset"], 298.15)
        self.assertFalse(O.conversion("N", "MPa")["ok"])
        self.assertTrue(O.conversion("", "MPa")["ok"])


class Draw(unittest.TestCase):
    def test_converted_into_the_axis_unit_and_range_kept(self):
        fig = stress_fig()
        lim = fig.axes[0].get_ylim()
        done, notes = O.draw(fig, O.clean([curve(y=[0, 0.05, 0.09], yunit="GPa")]))
        self.assertEqual(notes, [])
        self.assertAlmostEqual(float(done[0]["y"][2]), 90)
        self.assertEqual(fig.axes[0].get_ylim(), lim)
        plt.close(fig)

    def test_off_curve_is_not_drawn(self):
        fig = stress_fig()
        n = len(fig.axes[0].lines)
        self.assertEqual(O.draw(fig, O.clean([curve(on=False)])), ([], []))
        self.assertEqual(len(fig.axes[0].lines), n)
        plt.close(fig)

    def test_wrong_unit_is_refused_with_a_note(self):
        fig = stress_fig()
        n = len(fig.axes[0].lines)
        done, notes = O.draw(fig, O.clean([curve(yunit="N")]))
        self.assertEqual(done, [])
        self.assertEqual(len(notes), 1)
        self.assertEqual(len(fig.axes[0].lines), n)
        plt.close(fig)


class Table(unittest.TestCase):
    def test_csv_with_units_in_the_head(self):
        t = O.read_table("probe.csv", "Dehnung [%];Spannung [MPa]\n0,5;10\n1,0;20\n1,5;30\n".encode("utf-8"))
        self.assertEqual(t["name"], "probe")
        self.assertEqual([c["unit"] for c in t["columns"]], ["%", "MPa"])
        self.assertEqual(t["columns"][0]["values"], [0.5, 1.0, 1.5])

    def test_no_numbers(self):
        with self.assertRaises(ValueError):
            O.read_table("x.txt", b"nur\nworte\n")

    @staticmethod
    def xlsx(rows):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        for r, row in enumerate(rows, start=1):
            for c, v in enumerate(row, start=1):
                if v is not None:
                    ws.cell(r, c, v)
        buf = __import__("io").BytesIO()
        wb.save(buf)
        return buf.getvalue()

    @staticmethod
    def pairs(t, xname, yname):
        col = {c["name"]: c for c in t["columns"]}
        return [(a, b) for a, b in zip(col[xname]["values"], col[yname]["values"]) if a is not None and b is not None]

    def test_excel_single_table_keeps_its_keys(self):
        t = O.read_table("p.xlsx", self.xlsx([["Zeit [s]", "Kraft [N]"], [0, 1.5], [1, 2.5], [2, 3.5]]))
        self.assertEqual([(c["key"], c["name"], c["unit"]) for c in t["columns"]], [("c0", "Zeit", "s"), ("c1", "Kraft", "N")])
        self.assertEqual(self.pairs(t, "Zeit", "Kraft"), [(0, 1.5), (1, 2.5), (2, 3.5)])

    def test_excel_sheet_with_several_tables(self):
        """Lab sheet: end points of two trials with their mean below, then three titration curves side by side, each with
        a title row and a row of column heads ("mL", "pH"); one column of the curves is empty."""
        rows = [[], [],
                [None, "Trial 1", None, None, "Trial 2"],
                [None, "mL", "pH", None, "mL", "pH"],
                [None, 5.0, 8.2, None, 4.5, 8.2], [None, 5.2, 8.2, None, 4.4, 8.2], [None, 4.9, 8.2, None, 4.6, 8.2],
                [],
                [None, "=AVERAGE(B5:B7)", None, None, "=AVERAGE(E5:E7)"],
                [None, "=_xlfn.STDEV.P(B5:B7)", None, None, "=_xlfn.STDEV.P(E5:E7)"],
                [], [],
                [None, "Curve 1", None, None, None, "Curve 2", None, None, "Curve 3"],
                [None, "mL", "pH", "LF", None, "mL", "pH", None, "mL", "pH"]]
        for k in range(8):
            rows.append([None, k * 0.5, 3 + k * 0.4, None, None] + ([k * 0.25, 3.1 + k * 0.5] if k < 5 else [None, None])
                        + [None, 2 + k * 0.1, 3.2 + k * 0.3])
        t = O.read_table("lab.xlsx", self.xlsx(rows))
        names = [(c["name"], c["unit"]) for c in t["columns"]]
        self.assertEqual(names, [("Trial 1", "mL"), ("Trial 1 · pH", ""), ("Trial 2", "mL"), ("Trial 2 · pH", ""),
                                 ("Curve 1", "mL"), ("Curve 1 · pH", ""), ("Curve 2", "mL"), ("Curve 2 · pH", ""),
                                 ("Curve 3", "mL"), ("Curve 3 · pH", "")])
        self.assertEqual(len({c["key"] for c in t["columns"]}), len(names))
        self.assertEqual(self.pairs(t, "Trial 1", "Trial 1 · pH"), [(5.0, 8.2), (5.2, 8.2), (4.9, 8.2)])   # no mean, no SD
        self.assertEqual(self.pairs(t, "Curve 1", "Curve 1 · pH")[0], (0.0, 3.0))                        # no end point mixed in
        self.assertEqual(len(self.pairs(t, "Curve 1", "Curve 1 · pH")), 8)
        self.assertEqual(len(self.pairs(t, "Curve 2", "Curve 2 · pH")), 5)
        self.assertEqual(self.pairs(t, "Trial 1", "Curve 1 · pH"), [])                                   # blocks never pair
        self.assertTrue(all(len(c["values"]) == t["rows"] for c in t["columns"]))

    def test_excel_empty_row_inside_a_table_keeps_the_columns(self):
        t = O.read_table("g.xlsx", self.xlsx([["V [mL]", "pH"], [0, 3.0], [1, 3.5], [], [2, 4.0], [3, 4.6]]))
        self.assertEqual([c["key"] for c in t["columns"]], ["c0", "c1"])
        self.assertEqual(self.pairs(t, "V", "pH"), [(0, 3.0), (1, 3.5), (2, 4.0), (3, 4.6)])


class Report(unittest.TestCase):
    def test_style_keeps_curves(self):
        self.assertEqual(S.clean({"overlays": [curve()]})["overlays"][0]["id"], "r1")
        self.assertNotIn("overlays", S.clean({"preset": "nature-1"}))

    def test_caption_citation_and_data(self):
        got = build({"a": {"overlays": [curve(cite="Beispiel, A. (2020). Eine Quelle.")]}})
        fig = next(i for i in got["items"] if i["kind"] == "figure")
        self.assertIn("Zum Vergleich überlagert: Vergleich~\\cite{", fig["caption"])
        self.assertTrue(fig["cites"])
        data = [i for i in got["items"] if i["kind"] == "data" and i["id"].startswith("referenz-a-")]
        self.assertEqual(len(data), 1)
        csv = base64.b64decode(got["files"][data[0]["file"]]).decode("utf-8")
        self.assertIn("y_MPa", csv)

    def test_english_caption(self):
        b = Bundle("x", "X", "T", "en")
        b.add_figure(stress_fig(), "a", "Curve.")
        b.set_source({"styles": {"a": {"overlays": [curve()]}}}, {})
        self.assertIn("Superimposed for comparison: Vergleich.", b.to_dict()["items"][0]["caption"])

    def test_switched_off_leaves_no_trace(self):
        got = build({"a": {"overlays": [curve(on=False, cite="Beispiel, A. (2020). Eine Quelle.")]}})
        fig = next(i for i in got["items"] if i["kind"] == "figure")
        self.assertEqual(fig["caption"], "Kurve.")
        self.assertFalse(fig.get("cites"))
        self.assertFalse([i for i in got["items"] if i["kind"] == "data"])

    def test_spec_from_before_references_is_unchanged(self):
        old = {"a": {"preset": "nature-1"}}
        self.assertEqual(build(old)["items"][0]["caption"], "Kurve.")
        self.assertEqual(build(old)["files"]["fig/a.png"], build(old)["files"]["fig/a.png"])

    def test_live_view_lists_the_reference(self):
        got = build({"a": {"overlays": [curve()]}}, preview={"item": "a", "live": True})
        live = got["items"][0]["live"]
        self.assertEqual((live["axes"][0]["xunit"], live["axes"][0]["yunit"]), ("%", "MPa"))
        self.assertIn("Referenz: Vergleich", [s["label"] for s in live["series"]])

    def test_prime_in_a_name_is_latex_safe(self):
        self.assertNotIn("′", LB.tex_escape("2,2′-Bipyridin"))


class Route(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old = os.environ.get("FOLIO_SUITE_DIR")
        os.environ["FOLIO_SUITE_DIR"] = self.tmp.name
        self.me = LP.ModuleEnvs("ignored", "ftir")

    def tearDown(self):
        if self.old is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.old
        self.tmp.cleanup()

    def test_saved_per_environment_and_figure(self):
        r = self.me.route("overlay_save", {"figure": "a", "curves": [curve()]}, list)
        self.assertEqual(r["curves"][0]["id"], "r1")
        again = LP.ModuleEnvs("ignored", "ftir")
        self.assertEqual(again.route("overlay_load", {}, list)["curves"]["a"][0]["name"], "Vergleich")
        self.me.route("create", {"name": "Zweite"}, list)
        self.assertEqual(self.me.route("overlay_load", {}, list)["curves"], {})

    def test_empty_list_removes_the_figure(self):
        self.me.route("overlay_save", {"figure": "a", "curves": [curve()]}, list)
        self.me.route("overlay_save", {"figure": "a", "curves": []}, list)
        self.assertEqual(self.me.route("overlay_load", {}, list)["curves"], {})

    def test_bad_requests(self):
        with self.assertRaises(LP.EnvError):
            self.me.route("overlay_save", {"figure": "../x", "curves": []}, list)
        with self.assertRaises(LP.EnvError):
            self.me.route("overlay_parse", {"name": "x.csv", "text": ""}, list)
        with self.assertRaises(LP.EnvError):
            self.me.route("overlay_nonsense", {}, list)

    def test_parse_and_factor(self):
        t = self.me.route("overlay_parse", {"name": "x.csv", "text": "a [N];b [mm]\n1;2\n3;4\n"}, list)
        self.assertEqual([c["unit"] for c in t["columns"]], ["N", "mm"])
        self.assertAlmostEqual(self.me.route("overlay_factor", {"from": "kN", "to": "N"}, list)["scale"], 1000)


if __name__ == "__main__":
    unittest.main()
