"""IN-9: every figure of the report has the points it draws as a data item next to it, so they reach the CSV export and
the Diagramme module can plot them again. Synthetic curves only.

Mapping: figure <id> -> data item "<id>-daten"; the curve of a single measurement ("verlauf") is the data item
"messdaten" itself. The specimen sketch "probe" is a drawing, not data.
"""
import base64
import csv
import io
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT.parents[1] / "sdk" / "python"), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labdataset as DSET  # noqa: E402
import numpy as np  # noqa: E402
import zvsynth as Z  # noqa: E402
from flps import analyse, bundle  # noqa: E402
from flps import dataset as ZD  # noqa: E402
from flps.parser import parse_bytes  # noqa: E402
from test_dataset import A0, L0, V, curve  # noqa: E402
from test_peaks import STAIR, polyline  # noqa: E402

NO_DATA = {"probe"}                                   # drawing of the specimen, no points
BAD_LABEL = re.compile(r"[°²³µ|]|(?<!\\)%")           # labels are LaTeX: $^2$, $\mu$, \%


def _single():
    """Stress curve with strain, comparison group and reference material: verlauf, linear, abweichung, feld,
    kandidaten, probe."""
    eps, sig = curve()
    ds = DSET.from_columns("Synthetische Kurve", [{"key": "e", "name": "Dehnung", "unit": "%", "values": eps * 100},
                                                  {"key": "s", "name": "Spannung", "unit": "MPa", "values": sig}])
    raw, name, c = ZD.make_raw(ds, {"load": "s", "ext": "e"}, {"a0_mm2": A0, "l0_mm": L0, "speed_mm_min": V},
                               {"share": "s-5e7a0001", "title": "Synthetische Kurve", "version": 1,
                                "created": "2026-11-18T10:00:00"})
    cfg = analyse.Config.from_dict({**c, "displacement_source": "probe", "material_ref": "EN AW-5052-H38",
                                    "width_mm": 2.0, "thickness_mm": A0 / 2.0})      # width: the sketch is drawn
    return analyse.run(parse_bytes(raw, name), cfg)


def _peaks(**cfg):
    """Staircase with 4 load peaks (as test_peaks.Outputs): lastspitzen and lastspitzen-ausgleich."""
    _t, y = polyline(STAIR)
    ds = DSET.from_columns("Treppe", [{"key": "dl", "name": "Verlängerung", "unit": "mm", "values": np.arange(y.size) * 0.01},
                                      {"key": "F", "name": "Kraft", "unit": "N", "values": y}])
    raw, name, c = ZD.make_raw(ds, {"load": "F", "ext": "dl"}, {"l0_mm": 10.0, "speed_mm_min": 6.0},
                               {"share": "s-5e7a0003", "title": "Treppe", "version": 1, "created": "2026-11-18T10:00:00"})
    return analyse.run(parse_bytes(raw, name),
                       analyse.Config.from_dict({**c, "displacement_source": "probe", "peak_drop_frac": 0.02, **cfg}))


def _series():
    """Two stress-strain runs: the overlays verlauf and dehnung and the key values kennwerte."""
    eps, sig = Z.with_break(*Z.steel(1500))
    out = []
    for i, f in enumerate((1.0, 0.95)):
        r = Z.run(eps, sig * f, f"p{i}")
        r.name = f"Probe_{i + 1}"
        out.append(r)
    return out


def _csv(b, it):
    rows = list(csv.reader(io.StringIO(base64.b64decode(b["files"][it["file"]]).decode("utf-8"))))
    return rows[0], rows[1:]


class FigureData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {"single": [_single()], "peaks_N": [_peaks()],
                     "peaks_MPa": [_peaks(specimen_mode="manuell", a0_mm2=4.0)], "series": _series()}
        cls.built = {(k, lang): bundle.build(rs, {}, {"items": []}, lang=lang)
                     for k, rs in cls.cases.items() for lang in ("de", "en")}

    @staticmethod
    def _want(b, fid):
        single = not any(i.get("kind") == "data" and i["id"].startswith("messdaten-") for i in b["items"])
        return "messdaten" if (fid == "verlauf" and single) else f"{fid}-daten"

    def test_fixtures_cover_every_figure(self):
        figs = {i["id"] for b in self.built.values() for i in b["items"] if i["kind"] == "figure"}
        self.assertTrue({"verlauf", "linear", "abweichung", "feld", "kandidaten", "probe", "lastspitzen",
                         "lastspitzen-ausgleich", "dehnung", "kennwerte"} <= figs, figs)
        series = {i["id"] for i in self.built[("series", "de")]["items"] if i["kind"] == "figure"}
        self.assertEqual(series, {"verlauf", "dehnung", "kennwerte"})

    def test_every_figure_has_its_data(self):
        for key, b in self.built.items():
            data = {i["id"]: i for i in b["items"] if i["kind"] == "data"}
            figs = [i["id"] for i in b["items"] if i["kind"] == "figure"]
            self.assertEqual(len(data), len([i for i in b["items"] if i["kind"] == "data"]), key)   # unique ids
            self.assertFalse(set(data) & set(figs), key)                                          # no clash with figures
            for fid in figs:
                if fid in NO_DATA:
                    continue
                want = self._want(b, fid)
                self.assertIn(want, data, (key, fid, sorted(data)))
                it = data[want]
                head, rows = _csv(b, it)
                self.assertEqual(head, it["columns"], (key, want))
                self.assertGreater(it["rows"], 0, (key, want))
                self.assertEqual(len(rows), it["rows"], (key, want))
                self.assertTrue(it["description"], (key, want))
                for ax in ("x", "y"):
                    col = it["plot"].get(ax)
                    self.assertIn(col, head, (key, want, ax))
                    self.assertTrue(it["labels"].get(col), (key, want, col))
                    self.assertTrue(any(r[head.index(col)] for r in rows), (key, want, col))   # the plotted columns hold numbers
                for col, lab in it["labels"].items():
                    self.assertIn(col, head, (key, want))
                    self.assertNotRegex(lab, BAD_LABEL, (key, want, col))
                    self.assertEqual(lab.count("$") % 2, 0, (key, want, col))

    def test_points_match_the_figures(self):
        r = self.cases["single"][0]
        b = self.built[("single", "de")]
        data = {i["id"]: i for i in b["items"] if i["kind"] == "data"}
        head, rows = _csv(b, data["linear-daten"])
        self.assertEqual(head, ["t_s", "sigma_MPa", "fit_sigma_MPa", "fitfenster"])
        self.assertEqual(len(rows), len(r.t))                                    # chart2_fit(full=True): every point
        i = (r.fit.lo + r.fit.hi) // 2
        self.assertAlmostEqual(float(rows[i][2]), r.fit.k * r.t[i] + r.fit.q, delta=1e-3 * abs(r.fit.q) + 1e-3)
        self.assertEqual(rows[i][3], "Fitfenster")
        head, rows = _csv(b, data["abweichung-daten"])
        self.assertEqual(head, ["t_s", "dev_sigma_MPa", "thr_sigma_MPa"])
        self.assertAlmostEqual(float(rows[0][2]), r.config.yield_threshold * r.y[r.imax], places=3)
        head, rows = _csv(b, data["feld-daten"])
        self.assertEqual(head, ["eps_pct", "sigma_MPa", "kurve"])
        names = {x[2] for x in rows}
        self.assertIn(r.name, names)
        self.assertTrue({"obere Grenze", "untere Grenze"} <= names)
        self.assertIn("Referenz EN AW-5052-H38", names)
        self.assertGreaterEqual(len([n for n in names if re.match(r"\d+ ", n)]), 2)    # numbered material curves
        head, rows = _csv(b, data["kandidaten-daten"])
        self.assertEqual(head, ["nr", "Rp_MPa", "Rm_MPa", "werkstoff", "rolle"])
        self.assertEqual((rows[0][0], rows[0][4]), ("0", "Messung"))
        self.assertAlmostEqual(float(rows[0][2]), r.kv["Rm"], delta=0.01)
        self.assertIn("Referenz", [x[4] for x in rows])

    def test_peak_points(self):
        for case, yc in (("peaks_N", "F_N"), ("peaks_MPa", "sigma_MPa")):
            r = self.cases[case][0]
            pk = r.kv["peaks"]
            self.assertTrue(pk["fit"]["best"], case)
            b = self.built[(case, "en")]
            data = {i["id"]: i for i in b["items"] if i["kind"] == "data"}
            head, rows = _csv(b, data["lastspitzen-daten"])
            self.assertEqual(head[:5], ["nr", "t_s", yc, "t_tal_s", "tal_" + yc], case)
            self.assertIn("huelle_" + yc, head, case)
            self.assertEqual([x[0] for x in rows[:pk["n"]]], [str(e["nr"]) for e in pk["list"]], case)
            self.assertAlmostEqual(float(rows[0][2]), pk["list"][0]["y"], places=3)
            head, rows = _csv(b, data["lastspitzen-ausgleich-daten"])
            self.assertEqual(head[:3], ["nr", "eps_pct", yc], case)
            self.assertEqual(head[-1], "im_ausgleich", case)
            self.assertEqual([x[-1] for x in rows[:pk["n"]]], ["yes"] * pk["n"], case)
            self.assertGreater(len(rows), pk["n"], case)                          # the fitted curves are longer

    def test_series_points(self):
        rs = self.cases["series"]
        b = self.built[("series", "de")]
        data = {i["id"]: i for i in b["items"] if i["kind"] == "data"}
        head, rows = _csv(b, data["verlauf-daten"])
        self.assertEqual(head, ["t_s", "sigma_MPa", "F_N", "messung"])
        self.assertEqual(len(rows), sum(len(r.t) for r in rs))
        self.assertEqual({x[-1] for x in rows}, {r.name for r in rs})
        head, rows = _csv(b, data["dehnung-daten"])
        self.assertEqual({x[-1] for x in rows}, {r.name for r in rs})
        head, rows = _csv(b, data["kennwerte-daten"])
        self.assertEqual(head[-1], "messung")
        self.assertEqual([x[0] for x in rows], ["1", "2"])
        self.assertAlmostEqual(float(rows[1][head.index("max_sigma_MPa")]), float(rs[1].y[rs[1].imax]), delta=0.01)
        self.assertEqual(len([i for i in data if i.startswith("messdaten-")]), len(rs))   # each run's own curve stays

    def test_data_switch_leaves_the_figures(self):
        for k in ("single", "series"):
            b = bundle.build(self.cases[k], {}, {"items": []}, lang="de", include={"data": False})
            self.assertTrue(any(i["kind"] == "figure" for i in b["items"]), k)
            self.assertFalse(any(i["kind"] == "data" for i in b["items"]), k)


if __name__ == "__main__":
    unittest.main()
