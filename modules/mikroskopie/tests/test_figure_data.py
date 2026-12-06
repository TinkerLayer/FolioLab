"""IN-11: every chart of the Mikroskopie report has the points it draws as a data item next to it (CSV export, Diagramme).

Synthetic data only: imageio.sample_image() with the pipeline, particles, scale bar and ROIs of test_golden.py plus a
synthetic comparison dataset (as in test_compare.py); the comparison of two images (as in test_value_catalogue.py).
Pictures of the image (the micrograph, the particle outlines drawn on it, the images of a comparison) plot no data and
have none; the shape figure draws two columns of the particle table and shares that item.
"""
import base64
import copy
import csv
import io
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labdataset as DSET  # noqa: E402

from mikro import bundle as B  # noqa: E402
from mikro import compare as CMP  # noqa: E402
from mikro.imageio import load_bytes, sample_image  # noqa: E402

RAW_TEX = re.compile(r"[°²³µ|]|(?<!\\)%")
PIPE = [{"op": "background", "radius": 30}, {"op": "gauss", "sigma": 1.5},
        {"op": "threshold", "method": "otsu", "dark": True}, {"op": "fill"}]
STATE = {"pipeline": PIPE, "particles": {"size_min": 2}, "scalebar": {"pos": "bl", "len": 20, "box": True},
         "rois": [{"type": "rect", "x": 50, "y": 60, "w": 200, "h": 150, "name": "Feld A"},
                  {"type": "line", "x1": 100, "y1": 300, "x2": 600, "y2": 320, "name": "L1"}]}
IMAGES = re.compile(r"bild\d*|partikel")              # pictures of the image: no plotted data
SHARED = {"form": "partikel"}                          # ECD against a shape column of the particle table
OLD = re.compile(r"partikel(-.+)?|profil\d+|vergleichsverteilung")   # data items from before IN-11


def _record():
    sizes = np.random.default_rng(7).lognormal(np.log(3.0), 0.4, 300)
    ds = DSET.from_columns("Laserbeugung", [{"key": "d", "name": "Durchmesser", "unit": "µm", "values": sizes}])
    env = {"version": 1, "title": "Laserbeugung", "created": "2026-11-18T09:00:00",
           "producer": {"module": "datenaufbereitung", "env_name": "Prüfung", "item_name": "LD-1"}}
    return CMP.record(ds, env, "s-0000abcd", "pin", "d")


def _data(b):
    return {it["id"]: it for it in b["items"] if it["kind"] == "data"}


class FigureData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = sample_image()
        cls.st = load_bytes(cls.raw, cls.name)
        cls.state = {**copy.deepcopy(STATE), "compare": _record()}
        cls.builds = {}
        for lang in ("de", "en"):
            cls.builds[("single", lang)] = B.build([(cls.st, cls.raw, copy.deepcopy(cls.state))], {"items": []}, lang)
            st2 = load_bytes(cls.raw, "zweites.tif")
            two = [(cls.st, cls.raw, copy.deepcopy(STATE)), (st2, cls.raw, {**copy.deepcopy(STATE), "particles": {"size_min": 6}})]
            cls.builds[("vergleich", lang)] = B.build(two, {"items": []}, lang)

    def test_the_fixtures_draw_every_kind_of_figure(self):
        want = {"single": {"bild", "partikel", "histogramm", "groessen", "form", "vergleichsverteilung", "profil1"},
                "vergleich": {"vergleich", "bild1", "bild2"}}
        for (case, lang), b in self.builds.items():
            with self.subTest(case=case, lang=lang):
                figs = {it["id"] for it in b["items"] if it["kind"] == "figure"}
                self.assertLessEqual(want[case], figs)

    def test_every_chart_has_its_data_item(self):
        for (case, lang), b in self.builds.items():
            data = _data(b)
            for fig in (it["id"] for it in b["items"] if it["kind"] == "figure"):
                if IMAGES.fullmatch(fig):
                    continue
                with self.subTest(case=case, lang=lang, figure=fig):
                    want = {SHARED[fig]} if fig in SHARED else {fig, f"{fig}-daten"}
                    self.assertTrue(want & set(data), sorted(data))

    def test_shared_item_holds_what_the_shape_figure_draws(self):
        it = _data(self.builds[("single", "de")])["partikel"]
        self.assertEqual(it["plot"], {"x": "ECD", "y": "Circ", "style": "marks"})
        self.assertTrue({"AR", "Solidity"} <= set(it["columns"]))        # the other choices of the figure

    def test_new_data_ids_clash_with_nothing(self):
        for (case, lang), b in self.builds.items():
            ids = [it["id"] for it in b["items"] if it["kind"] == "data"]
            self.assertEqual(len(ids), len(set(ids)))
            other = {it.get("id") for it in b["items"] if it["kind"] in ("figure", "table")}
            for i in ids:
                if i.endswith("-daten"):
                    self.assertNotIn(i, other)

    def test_data_items_are_complete_and_latex_clean(self):
        for (case, lang), b in self.builds.items():
            for it in _data(b).values():
                if OLD.fullmatch(it["id"]):
                    continue
                with self.subTest(case=case, lang=lang, data=it["id"]):
                    cols = it["columns"]
                    self.assertGreater(it["rows"], 1)
                    self.assertIn(it["plot"].get("x"), cols)
                    self.assertIn(it["plot"].get("y"), cols)
                    self.assertEqual(set(it["labels"]), set(cols))             # all columns are numbers here
                    for k, lab in it["labels"].items():
                        self.assertIsNone(RAW_TEX.search(lab), f"{k}: {lab}")
                    self.assertIsNone(RAW_TEX.search(it["description"]), it["description"])
                    text = base64.b64decode(b["files"][it["file"]]).decode("utf-8")
                    rows = list(csv.reader(io.StringIO(text)))
                    self.assertEqual(rows[0], cols)
                    self.assertEqual(len(rows) - 1, it["rows"])
                    x = cols.index(it["plot"]["x"])
                    y = cols.index(it["plot"]["y"])
                    pts = [(float(r[x]), float(r[y])) for r in rows[1:] if r[x] and r[y]]
                    self.assertGreater(len(pts), 1)

    def test_bars_add_up(self):
        b = self.builds[("single", "en")]
        d = _data(b)
        sizes = list(csv.DictReader(io.StringIO(base64.b64decode(b["files"][d["groessen-daten"]["file"]]).decode("utf-8"))))
        parts = list(csv.DictReader(io.StringIO(base64.b64decode(b["files"][d["partikel"]["file"]]).decode("utf-8"))))
        n = sum(float(r["count"]) for r in sizes if r["count"])
        want = sum(float(r.get("Weight") or 1.0) for r in parts)                    # each particle with its edge weight
        self.assertAlmostEqual(n, want, places=2)
        self.assertAlmostEqual(float([r["Q0_pct"] for r in sizes if r["Q0_pct"]][-1]), 100.0, places=3)
        hist = list(csv.DictReader(io.StringIO(base64.b64decode(b["files"][d["histogramm-daten"]["file"]]).decode("utf-8"))))
        self.assertEqual(len(hist), 256)
        ovl = list(csv.DictReader(io.StringIO(base64.b64decode(b["files"][d["vergleichsverteilung-daten"]["file"]]).decode("utf-8"))))
        for col in ("particles_pct", "comparison_pct"):
            self.assertAlmostEqual(sum(float(r[col]) for r in ovl if r[col]), 100.0, places=2)

    def test_comparison_has_columns_per_image(self):
        it = _data(self.builds[("vergleich", "de")])["vergleich-daten"]
        self.assertEqual(it["columns"], ["d_1", "Q0_pct_1", "d_2", "Q0_pct_2"])

    def test_no_data_without_the_data_switch(self):
        b = B.build([(self.st, self.raw, copy.deepcopy(self.state))], {"items": []}, "de", include={"data": False})
        self.assertTrue([i for i in b["items"] if i["kind"] == "figure"])
        self.assertFalse([i for i in b["items"] if i["kind"] == "data"])


if __name__ == "__main__":
    unittest.main()
