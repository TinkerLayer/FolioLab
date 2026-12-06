"""IN-11: every figure of the Elementrechner report has the points it draws as a data item next to it (CSV export,
Diagramme), as "<figure id>-daten".

Synthetic states only, taken from the fixtures of the other tests: ΔrG(T) with Cp(T) and the calculated titration
(test_disclosure), an unknown sample from key values, replicate runs, comparison curves and measured runs
(test_titration_runs), a known substance with a measured series and with indicator end points (test_titration_unknown),
the Sr-90 decay chain (test_nuclear), Arrhenius, Eyring, reaction order and simulation (test_disclosure). The speciation
figure needs the optional NIST SRD 46 constants, so it is checked with a synthetic distribution. The structure drawing of
the molecule designer (struktur) plots no data and has no data item.
"""
import base64
import copy
import csv
import io
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT.parents[1] / "sdk" / "python"), str(ROOT), str(Path(__file__).resolve().parent)]

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from labbundle import Bundle  # noqa: E402
from labcalc import titration_known as TK  # noqa: E402

from elementrechner import bundle as B  # noqa: E402
from test_disclosure import STATES  # noqa: E402
from test_nuclear import NUC  # noqa: E402
from test_titration_runs import runs  # noqa: E402

RAW_TEX = re.compile(r"[°²³µ|]|(?<!\\)%")
NO_DATA = {"struktur"}                   # the molecule drawing: no plotted points
PK = "2.15; 7.20; 12.35"


def _known_series():
    m, *_ = TK._setup("H3PO4", "NaOH", 0.1, 20, PK, 25, "en")
    at = m.pH_at(0.05)
    return [[0.5 * i, round(at(0.5 * i), 3)] for i in range(56)]


def _states():
    a, b, c = runs(1.0, 1.04, 0.96)
    known = {"mode": "known", "sample": "H3PO4", "pka": PK, "titrant": "NaOH", "c": 0.1, "V0": 20}
    return {
        "equation": STATES["equation"],
        "kinetics": STATES["kinetics"],
        "nuclear": {"nuclear": NUC},
        "unknown": STATES["unknown"],
        "rep": {"titration": {"mode": "unknown", "known": "NaOH", "c": 0.1, "V0": 25, "points": a, "series_name": "L1",
                              "runs": [{"name": "L2", "points": b}, {"name": "L3", "points": c}]}},
        "measured": {"titration": {"analyte": "0,1 M CH3COOH", "V0": 25, "titrant": "NaOH", "c": 0.1, "Vmax": 50,
                                   "compare": [{"analyte": "0,1 M HCl", "titrant": "NaOH", "label": "HCl $1"}],
                                   "measured": [{"name": "M1", "points": a}, {"name": "M2", "points": b}]}},
        "series": {"titration": {**known, "Va": 10, "points": _known_series(), "series_name": "1J"}},
        "ends": {"titration": {**known, "ends": "19.1; 19.3; 19.0", "indicator": "phenolphthalein"}},
        "design": STATES["other"],
    }


def _speciation_bundle(lang):
    """A synthetic Cu2+/NH3 distribution (lg β1 = 4, lg β2 = 7.5) through the report section itself."""
    pts = []
    for i in range(41):
        pH = 4 + 0.2 * i
        L = 0.1 * 10 ** (pH - 9.25) / (1 + 10 ** (pH - 9.25))
        w = [1.0, 10 ** 4.0 * L, 10 ** 7.5 * L * L]
        pts.append({"pH": pH, "rows": [{"n": n, "frac": x / sum(w)} for n, x in enumerate(w)]})
    r = {"refs": [], "metal": "Cu2+", "ligand": "NH3", "betas": {1: 4.0, 2: 7.5}, "c_M": 1e-3, "c_L": 0.1,
         "max_residual": 1e-12, "points": pts, "lig_steps": {1: 9.25}, "K_MHL": None}
    b = Bundle(module="elementrechner", module_name="Elementrechner", title="Speziation", lang=lang)
    B._speciation_section(b, lang, r, lambda k: k, [], B._Used())
    return b.to_dict()


def _rows(b, it):
    return list(csv.reader(io.StringIO(base64.b64decode(b["files"][it["file"]]).decode("utf-8"))))


def _num(s):
    try:
        return math.isfinite(float(s))
    except ValueError:
        return False


class FigureData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.states = _states()
        cls.builds = {(n, lang): B.build({"state": copy.deepcopy(st)}, lang) for n, st in cls.states.items()
                      for lang in ("de", "en")}
        for lang in ("de", "en"):
            cls.builds[("speciation", lang)] = _speciation_bundle(lang)

    @staticmethod
    def kind(b, k):
        return [i for i in b["items"] if i["kind"] == k]

    def data(self, case, did, lang="de"):
        return next(i for i in self.kind(self.builds[(case, lang)], "data") if i["id"] == did)

    def test_the_fixtures_draw_every_kind_of_figure(self):
        want = {"equation": {"dg-t", "titration"}, "kinetics": {"kinetik-1", "kinetik-2", "kinetik-3", "kinetik-4"},
                "nuclear": {"kette-3"}, "unknown": {"titration"}, "rep": {"titration"},
                "measured": {"titration", "titration-abweichung"}, "series": {"titration"}, "ends": {"titration"},
                "design": {"struktur"}, "speciation": {"speziation"}}
        for (case, lang), b in self.builds.items():
            with self.subTest(case=case, lang=lang):
                self.assertLessEqual(want[case], {i["id"] for i in self.kind(b, "figure")})

    def test_every_figure_has_its_data_item(self):
        for (case, lang), b in self.builds.items():
            data = [i["id"] for i in self.kind(b, "data")]
            others = {i["id"] for i in b["items"] if i["kind"] in ("figure", "table")}
            with self.subTest(case=case, lang=lang):
                self.assertEqual(len(data), len(set(data)))
                self.assertFalse(set(data) & others)
            for fig in (i["id"] for i in self.kind(b, "figure")):
                with self.subTest(case=case, lang=lang, figure=fig):
                    if fig in NO_DATA:
                        self.assertNotIn(f"{fig}-daten", data)
                    else:
                        self.assertIn(f"{fig}-daten", data)

    def test_data_items_are_complete_and_latex_clean(self):
        for (case, lang), b in self.builds.items():
            for it in self.kind(b, "data"):
                with self.subTest(case=case, lang=lang, data=it["id"]):
                    cols = it["columns"]
                    self.assertGreater(it["rows"], 1)
                    self.assertIn(it["plot"].get("x"), cols)
                    self.assertIn(it["plot"].get("y"), cols)
                    self.assertLessEqual(set(it["labels"]), set(cols))
                    for k, lab in it["labels"].items():
                        self.assertIsNone(RAW_TEX.search(lab), f"{k}: {lab}")
                    self.assertIsNone(RAW_TEX.search(it["description"]), it["description"])
                    rows = _rows(b, it)
                    self.assertEqual(rows[0], cols)
                    self.assertEqual(len(rows) - 1, it["rows"])
                    self.assertTrue(all(len(r) == len(cols) for r in rows[1:]))
                    text = [j for j in range(len(cols)) if not all(_num(r[j]) for r in rows[1:] if r[j])]
                    self.assertEqual(text, list(range(len(cols) - len(text), len(cols))), "text columns go last")
                    self.assertFalse({cols[j] for j in text} & set(it["labels"]), "text columns have no label")
                    x, y = cols.index(it["plot"]["x"]), cols.index(it["plot"]["y"])
                    self.assertNotIn(x, text)
                    self.assertNotIn(y, text)
                    self.assertGreater(len([r for r in rows[1:] if r[x] and r[y]]), 1)

    def test_long_format_names_every_curve(self):
        for lang in ("de", "en"):
            b = self.builds[("measured", lang)]
            it = self.data("measured", "titration-daten", lang)
            self.assertEqual(it["columns"], ["V_mL", "pH", "curve"])
            self.assertEqual(it["plot"].get("style"), "marks")
            names = {r[2] for r in _rows(b, it)[1:]}
            self.assertLessEqual({"HCl $1", "M1", "M2"}, names)
            self.assertIn("Äquivalenzpunkte" if lang == "de" else "equivalence points", names)
            dev = self.data("measured", "titration-abweichung-daten", lang)
            self.assertEqual({r[2] for r in _rows(b, dev)[1:]}, {"M1", "M2"})
        rep = {r[2] for r in _rows(self.builds[("rep", "de")], self.data("rep", "titration-daten"))[1:]}
        self.assertLessEqual({"L1", "L2", "L3"}, rep)
        ser = {r[2] for r in _rows(self.builds[("series", "de")], self.data("series", "titration-daten"))[1:]}
        self.assertIn("1J", ser)
        order = {r[3] for r in _rows(self.builds[("kinetics", "en")], self.data("kinetics", "kinetik-3-daten", "en"))[1:]}
        self.assertIn("measured", order)
        self.assertTrue(any(n.startswith("fit, order") for n in order))

    def test_columns_follow_the_figure(self):
        b = self.builds[("nuclear", "de")]
        it = self.data("nuclear", "kette-3-daten")
        self.assertEqual(it["columns"], ["t_d", "N_90Sr", "N_90Y", "N_90Zr"])
        rows = _rows(b, it)
        self.assertAlmostEqual(float(rows[1][1]), 1e6)                       # N0 of the parent at t = 0
        arr = self.data("kinetics", "kinetik-1-daten")
        self.assertEqual(arr["labels"]["k"], "$k$ [s$^{-1}$]")
        sp = self.data("speciation", "speziation-daten")
        self.assertEqual(sp["columns"], ["pH", "x_M", "x_ML", "x_ML2"])
        for r in _rows(self.builds[("speciation", "de")], sp)[1:]:
            self.assertAlmostEqual(sum(float(v) for v in r[1:]), 1.0, places=4)
        dg = self.data("equation", "dg-t-daten")
        self.assertEqual(dg["columns"][:2], ["T_K", "dG_kJ_mol"])

    def test_no_data_without_the_data_switch(self):
        for case in ("measured", "rep", "kinetics"):
            with self.subTest(case=case):
                b = B.build({"state": copy.deepcopy(self.states[case]), "include": {"data": False}}, "de")
                self.assertTrue(self.kind(b, "figure"))
                self.assertFalse(self.kind(b, "data"))
                self.assertFalse([f for f in b["files"] if f.startswith("data/")])


if __name__ == "__main__":
    unittest.main()
