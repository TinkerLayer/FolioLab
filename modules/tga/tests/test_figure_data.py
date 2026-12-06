"""IN-9: every figure of the TGA report has the points it draws as a data item next to it (CSV export, Diagramme).

Synthetic data only: the calcium oxalate run with library search, mixture, composition and DTG separation; a
synthetic STA run with heat flow; the three synthetic heating rates for the comparison and the kinetics.
"""
import base64
import copy
import csv
import io
import json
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

from tga import bundle as B  # noqa: E402
from tga import library as LB  # noqa: E402
from tga import readers as RD  # noqa: E402
from tga import search as SR  # noqa: E402
from tga import synth as SY  # noqa: E402
from tga.analysis import run as analyse  # noqa: E402

RAW_TEX = re.compile(r"[°²³µ|]|(?<!\\)%")


def _plain(o):
    return json.loads(json.dumps(o, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)))


def _single_state(raw, name):
    a = analyse(RD.load_bytes(raw, name)[0], {})
    Q = SR.query(a.run, a.steps, a.st["residue"]["end"])
    lib = LB.model_library()
    hits = SR.search(Q, [lib], n=5)
    mix = SR.mixture(Q, [lib], 2)
    return _plain({"search": {"hits": hits["hits"], "query": hits["query"]},
                   "mixture": dict(mix["combos"][0], query=mix["query"]),
                   "composition": {"preset": "free", "params": {"bounds": [300.0, 600.0]}},
                   "deconv": {"lo": 120, "hi": 260, "peaks": [{"name": "A", "x0": 180, "hwl": 20, "hwr": 15}]}})


def _sta_csv():
    """A synthetic STA run (as in test_dsc): one endothermic peak at 160 °C and a glass transition at 100 °C."""
    beta, m0 = 10.0, 10.0
    T = np.arange(30.0, 300.0, 0.05)
    t = (T - T[0]) / beta
    g = np.exp(-0.5 * ((T - 160.0) / 3.0) ** 2)
    area_s = float(np.sum((g[1:] + g[:-1]) / 2 * np.diff(t * 60.0)))
    hf = 0.2 + 0.002 * (T - 30) - 50.0 / area_s * g - 0.075 * (1 + np.tanh((T - 100.0) / 2.0))
    m = np.linspace(m0, m0 * 0.99, len(T))
    lines = ["# Probe: STA-Test", f"# Einwaage: {m0} mg", f"# Heizrate: {beta} K/min", "Zeit/min;Temperatur/°C;Masse/mg;Wärmestrom/mW"]
    lines += [f"{a:.5f};{b:.3f};{c:.6f};{d:.6f}" for a, b, c, d in zip(t, T, m, hf)]
    return ("\n".join(lines) + "\n").encode("utf-8")


class FigureData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, name = SY.make("oxalat")[0]
        cls.single_items = [(raw, name, None, _single_state(raw, name))]
        cls.single_req = {"items": [{"name": name}]}
        cls.sta_items = [(_sta_csv(), "sta.csv", None, {"dsc": {"peaks": [{"lo": 135, "hi": 185}], "tg": [{"lo": 70, "hi": 130}]}})]
        kin = [(d, n, None, {}) for d, n in SY.make("kinetik")]
        cls.kin_items = kin
        cls.kin_req = {"items": [{"name": n} for _, n, _, _ in kin], "kinetics": {"T_lo": 300, "T_hi": 600}}
        cls.builds = {}
        for lang in ("de", "en"):
            cls.builds[("single", lang)] = B.build(copy.deepcopy(cls.single_items), cls.single_req, lang=lang)
            cls.builds[("dsc", lang)] = B.build(copy.deepcopy(cls.sta_items), {"items": [{"name": "sta.csv"}]}, lang=lang)
            cls.builds[("kinetik", lang)] = B.build(copy.deepcopy(cls.kin_items), cls.kin_req, lang=lang)

    def test_the_fixtures_draw_every_kind_of_figure(self):
        want = {"single": {"tg", "suche", "mischung", "zusammensetzung", "trennung"}, "dsc": {"tg", "dsc"},
                "kinetik": {"vergleich", "kinetik", "tgp1", "tgp2", "tgp3"}}
        for (case, lang), b in self.builds.items():
            with self.subTest(case=case, lang=lang):
                figs = {it["id"] for it in b["items"] if it["kind"] == "figure"}
                self.assertLessEqual(want[case], figs)

    def test_every_figure_has_its_data_item(self):
        for (case, lang), b in self.builds.items():
            data = {it["id"] for it in b["items"] if it["kind"] == "data"}
            for fig in (it["id"] for it in b["items"] if it["kind"] == "figure"):
                with self.subTest(case=case, lang=lang, figure=fig):
                    self.assertTrue({fig, f"{fig}-daten"} & data, sorted(data))
            if case == "kinetik":
                self.assertIn("kinetik-umsatz", data)              # the left panel: conversion per heating rate

    def test_data_items_are_complete_and_latex_clean(self):
        for (case, lang), b in self.builds.items():
            for it in (i for i in b["items"] if i["kind"] == "data"):
                with self.subTest(case=case, lang=lang, data=it["id"]):
                    cols = it["columns"]
                    self.assertGreater(it["rows"], 1)
                    self.assertIn(it["plot"].get("x"), cols)
                    self.assertIn(it["plot"].get("y"), cols)
                    self.assertLessEqual(set(it["labels"]), set(cols))
                    for k, lab in it["labels"].items():
                        self.assertIsNone(RAW_TEX.search(lab), f"{k}: {lab}")
                    self.assertIsNone(RAW_TEX.search(it["description"]), it["description"])
                    text = base64.b64decode(b["files"][it["file"]]).decode("utf-8")
                    rows = list(csv.reader(io.StringIO(text)))
                    self.assertEqual(rows[0], cols)
                    self.assertEqual(len(rows) - 1, it["rows"])
                    x = cols.index(it["plot"]["x"])
                    y = cols.index(it["plot"]["y"])
                    pts = [(r[x], r[y]) for r in rows[1:] if r[x] and r[y]]
                    self.assertGreater(len(pts), 1)
                    float(pts[0][0]), float(pts[0][1])

    def test_latex_files_have_no_raw_unicode(self):
        """IN-10: degree, superscripts and micro go into LaTeX as commands, not as raw characters (tables, values,
        texts; comments are left out, they hold the plain labels)."""
        raw = re.compile(r"[°²³µ]")
        for (case, lang), b in self.builds.items():
            tex = [f for f in b["files"] if f.endswith(".tex")]
            self.assertIn("values.tex", tex)
            for f in tex:
                with self.subTest(case=case, lang=lang, file=f):
                    lines = base64.b64decode(b["files"][f]).decode("utf-8").splitlines()
                    bad = [ln for ln in (re.sub(r"(?<!\\)%.*", "", x) for x in lines) if raw.search(ln)]
                    self.assertEqual(bad, [])

    def test_composition_is_one_row_per_bar_with_its_name_last(self):
        b = self.builds[("single", "en")]
        it = next(i for i in b["items"] if i["kind"] == "data" and i["id"] == "zusammensetzung-daten")
        self.assertEqual(it["columns"][0], "no")
        self.assertEqual(it["columns"][-1], "name")
        self.assertNotIn("name", it["labels"])
        self.assertEqual(it["plot"].get("style"), "marks")

    def test_no_data_without_the_data_switch(self):
        b = B.build(copy.deepcopy(self.single_items), self.single_req, lang="de", include={"data": False})
        self.assertTrue([i for i in b["items"] if i["kind"] == "figure"])
        self.assertFalse([i for i in b["items"] if i["kind"] == "data"])


if __name__ == "__main__":
    unittest.main()
