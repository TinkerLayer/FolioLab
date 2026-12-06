"""IN-11: every figure of the FTIR report has the points it draws as a data item next to it (CSV export, Diagramme).

Synthetic data only: the synthetic PET spectrum with bands, a band fit, a correlation search and a mixture analysis
against the built-in model library (as in test_golden.py and test_composed.py); the comparison of PET with the
synthetic mixture spectrum.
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

from ftir import bundle as B  # noqa: E402
from ftir import library as LB  # noqa: E402
from ftir import process, samples, search  # noqa: E402
from ftir.readers import load_bytes  # noqa: E402

RAW_TEX = re.compile(r"[°²³µ|]|(?<!\\)%")
OLD = {"spektrum", "peaks"}          # data items from before IN-11 (golden), checked as they are


def _plain(o):
    return json.loads(json.dumps(o, default=lambda v: v.tolist() if hasattr(v, "tolist") else str(v)))


def _state(raw, name):
    sp = load_bytes(raw, name)[0]
    pipe = [{"op": "to_abs"}] if sp.yunit == "T" else []
    s = process.apply(sp, pipe).spectrum
    q = LB.prep(s.x, s.y, s.yunit)
    lib = LB.model_library()
    r = search.search(q, [lib], "corr", exclude=search.DEFAULT_EXCLUDE, n=5)
    hits = [{k: h[k] for k in ("rank", "name", "lib_name", "hqi", "category", "cas")} | ({"y": h["y"].tolist()} if i < 3 else {})
            for i, h in enumerate(r["hits"])]
    m = search.mixture(q, [lib], exclude=search.DEFAULT_EXCLUDE, max_components=3)
    c = m["combos"][0]
    qq = [None if not np.isfinite(v) else float(v) for v in q]
    mix = _plain({"components": c["components"], "fit": c["fit"], "residual": c["residual"], "query": qq, "hqi": c["hqi"]})
    return {"pipeline": pipe, "peaks": {"params": {}}, "groups": True,
            "bands": [{"name": "C=O", "lo": 1650, "hi": 1780}, {"name": "Ring", "lo": 700, "hi": 745}],
            "ratios": [{"name": "C=O/Ring", "num": "C=O", "den": "Ring"}],
            "fits": [{"lo": 1660, "hi": 1780, "shape": "gauss", "baseline": "linear", "centers": [1715]}],
            "search": {"algo": "corr", "hits": hits, "query": qq}, "mixture": mix}


def _data(b):
    return {it["id"]: it for it in b["items"] if it["kind"] == "data"}


class FigureData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw, name = samples.make("pet")
        raw2, name2 = samples.make("mix")
        st = _state(raw, name)
        cls.single_items = [(raw, name, 0, st)]
        cls.cmp_items = [(raw, name, 0, st), (raw2, name2, 0, {"peaks": {"params": {}}})]
        cls.builds = {}
        for lang in ("de", "en"):
            cls.builds[("single", lang)] = B.build(copy.deepcopy(cls.single_items), {"items": []}, lang)
            cls.builds[("vergleich", lang)] = B.build(copy.deepcopy(cls.cmp_items), {"items": []}, lang)

    def test_the_fixtures_draw_every_kind_of_figure(self):
        want = {"single": {"spektrum", "suche", "anpassung1", "mischung"},
                "vergleich": {"vergleich", "spektrump1", "suchep1", "anpassung1p1", "mischungp1", "spektrump2"}}
        for (case, lang), b in self.builds.items():
            with self.subTest(case=case, lang=lang):
                figs = {it["id"] for it in b["items"] if it["kind"] == "figure"}
                self.assertLessEqual(want[case], figs)

    def test_every_figure_has_its_data_item(self):
        for (case, lang), b in self.builds.items():
            data = _data(b)
            for fig in (it["id"] for it in b["items"] if it["kind"] == "figure"):
                with self.subTest(case=case, lang=lang, figure=fig):
                    self.assertTrue({fig, f"{fig}-daten"} & set(data), sorted(data))

    def test_data_ids_are_unique_and_new_ones_clash_with_nothing(self):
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
                with self.subTest(case=case, lang=lang, data=it["id"]):
                    cols = it["columns"]
                    self.assertGreater(it["rows"], 1)
                    self.assertIn(it["plot"].get("x"), cols)
                    self.assertIn(it["plot"].get("y"), cols)
                    self.assertLessEqual(set(it["labels"]), set(cols))
                    if re.sub(r"p\d+$", "", it["id"]) not in OLD:
                        self.assertEqual(set(it["labels"]), set(cols))         # all columns are numbers here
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

    def test_fit_columns_follow_the_table(self):
        b = self.builds[("single", "de")]
        it = _data(b)["anpassung1-daten"]
        self.assertEqual(it["columns"][:3], ["wn_cm1", "data", "fit"])
        self.assertIn("band1", it["columns"])
        self.assertIn("baseline", it["columns"])            # linear baseline: the dotted line that can be switched on
        self.assertEqual(it["columns"][-1], "residual")
        self.assertRegex(it["description"], r"band1 = 17[01]\d,\d~cm")      # the fitted centre, started at 1715

    def test_search_and_mixture_name_their_curves(self):
        b = self.builds[("single", "en")]
        d = _data(b)
        hits = [c for c in d["suche-daten"]["columns"] if c.startswith("hit")]
        self.assertTrue(1 <= len(hits) <= 3)
        for h in hits:
            self.assertIn(h.replace("_", "\\_"), d["suche-daten"]["description"])
        comps = [c for c in d["mischung-daten"]["columns"] if c.startswith("comp")]
        self.assertTrue(comps)
        self.assertEqual(d["mischung-daten"]["columns"][-1], "residual")

    def test_comparison_has_columns_per_sample(self):
        it = _data(self.builds[("vergleich", "de")])["vergleich-daten"]
        self.assertEqual(it["columns"][0], "wn_cm1_1")
        self.assertIn("wn_cm1_2", it["columns"])
        self.assertEqual(it["plot"].get("xdir"), "reverse")

    def test_no_data_without_the_data_switch(self):
        for items in (self.single_items, self.cmp_items):
            b = B.build(copy.deepcopy(items), {"items": []}, "de", include={"data": False})
            self.assertTrue([i for i in b["items"] if i["kind"] == "figure"])
            self.assertFalse([i for i in b["items"] if i["kind"] == "data"])


if __name__ == "__main__":
    unittest.main()
