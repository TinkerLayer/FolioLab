"""IN-11: every figure with plotted data has a data item with its points (CSV export, Diagramme can re-plot them).

Synthetic data only (the cases of test_werkstoffe.all_cases). Drawings without plotted data (crystal structure, lattice
model, micro-structure sketch, schematic phase diagram from region polygons) need none; the korrosion and elektrochemie
sections have their own tests (IN-9) and are only checked for well-formed data here."""
import base64
import csv
import io
import math
import os
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
for p in (HERE, ROOT, ROOT.parents[1] / "sdk" / "python"):
    sys.path.insert(0, str(p))
os.environ.setdefault("FOLIO_STRICT_IDS", "1")

from test_fit_points import CREEP  # noqa: E402
from test_werkstoffe import all_cases  # noqa: E402
from werk import bundle as B, infoboard as IB, tools as T  # noqa: E402

# figure id -> the data items that hold what it draws (several figures may share one item)
EXPECTED = {
    "auswahl-diagramm": ["auswahl-punkte"],
    "kristall-linien": ["kristall-linien-daten"],
    "xrd-diagramm": ["xrd-kurve", "xrd-reflexe-daten", "xrd-diagramm-linien"],
    "xrd-wh": ["xrd-wh-daten"],
    "xrd-nr": ["xrd-nr-daten"],
    "phasen2-diagramm": ["phasen2-diagramm-daten"],
    "stahl-aufkohlung": ["stahl-profil"],
    "laminat-spannungen": ["laminat-spannungen-daten"],
    "ermuedung-woehler": ["ermuedung-woehler"],
    "ermuedung-haigh": ["ermuedung-haigh-daten"],
    "ermuedung-rainflow": ["ermuedung-rainflow-daten"],
    "weibull-diagramm": ["weibull-werte"],
    "bruch-risslaenge": ["bruch-risslaenge-daten"],
    "haerte-hallpetch": ["haerte-hallpetch-daten"],
    "kriechen-lmp": ["kriechen-lmp-daten"],
    "kriechen-norton": ["kriechen-norton-daten"],
    "struktur2-weg": ["struktur2-weg-daten"],
}
# second images (labcompose panels): not report items of their own, their data is there all the same
PANEL_DATA = {"xrd-reflexwerte": "xrd-reflexe-daten", "phasen-abkuehlung": "phasen-abkuehlung-daten",
              "ermuedung-schaedigung": "ermuedung-schaedigung-daten"}
# drawings without plotted data
DRAWINGS = re.compile(r"^(kristall-zelle|gitter\d*-(gitter|zelle|schnitt)|phasen-diagramm|phasen-gefuege-punkt"
                      r"|struktur\d*-(a-.+|bilder|mech|atlas))$")
OWN_TESTS = re.compile(r"^(korrosion|elektrochemie)\d*-")       # figures checked by their own tests (IN-9)
FORBIDDEN = ("°", "²", "³", "µ", "μ")
# older items whose data id equals their figure id (kept: reports may refer to them); new ids must not do this
SHARED_IDS = {"ermuedung-woehler"}


def cases():
    ctx, secs = all_cases()
    return ctx, [(t, {**r, "rows": CREEP}) if t == "kriechen" else (t, r) for t, r in secs]    # with creep rates: Norton too


def build(lang="de", include=None):
    ctx, secs = cases()
    return B.build({"sections": [{"tool": n, "req": r} for n, r in secs], "lang": lang, "preview": {"item": ""},
                    "include": include or {}}, ctx, {})


def csv_rows(b, it):
    text = base64.b64decode(b["files"][it["file"]]).decode("utf-8")
    return list(csv.reader(io.StringIO(text)))


def number(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def outside_math(label: str) -> str:
    return "".join(re.split(r"(?<!\\)\$", label)[0::2])


class FigureDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = {"de": build("de"), "en": build("en", {"figures": False})}

    def items(self, lang, kind):
        return {it["id"]: it for it in self.b[lang]["items"] if it.get("kind") == kind}

    def test_every_plotted_figure_has_its_data(self):
        figs, data = self.items("de", "figure"), self.items("de", "data")
        self.assertTrue(set(EXPECTED) <= set(figs), sorted(set(EXPECTED) - set(figs)))
        for fid in figs:
            with self.subTest(figure=fid):
                if OWN_TESTS.match(fid) or DRAWINGS.match(fid):
                    continue
                self.assertIn(fid, EXPECTED, "a new figure: give it a data item, or list it as a drawing")
                for did in EXPECTED[fid]:
                    self.assertIn(did, data)
                    self.assertGreater(data[did]["rows"], 0)
        for panel, did in PANEL_DATA.items():
            with self.subTest(panel=panel):
                self.assertIn(did, data)

    def test_data_does_not_depend_on_the_figures(self):
        self.assertEqual(set(self.items("de", "data")), set(self.items("en", "data")))

    def test_ids_do_not_clash(self):
        for lang in self.b:
            data = set(self.items(lang, "data"))
            other = set(self.items(lang, "figure")) | set(self.items(lang, "table"))
            self.assertEqual(data & other - SHARED_IDS, set())
            self.assertEqual(len(data), len([it for it in self.b[lang]["items"] if it.get("kind") == "data"]))

    def test_csv_matches_the_item(self):
        for lang in self.b:
            for did, it in self.items(lang, "data").items():
                with self.subTest(lang=lang, data=did):
                    rows = csv_rows(self.b[lang], it)
                    self.assertEqual(rows[0], [str(c) for c in it["columns"]])
                    self.assertEqual(len(rows) - 1, it["rows"])
                    self.assertTrue(all(len(r) == len(rows[0]) for r in rows[1:]))
                    plot = it.get("plot") or {}
                    for ax in ("x", "y"):
                        if ax in plot:
                            self.assertIn(plot[ax], it["columns"])
                            k = it["columns"].index(plot[ax])
                            bad = [r[k] for r in rows[1:] if number(r[k]) is None]
                            self.assertEqual(bad, [], f"{ax} column {plot[ax]} is not numeric")
                    text = [k for k, c in enumerate(it["columns"]) if any(r[k] and number(r[k]) is None for r in rows[1:])]
                    if text:                                       # text columns last, without a label
                        self.assertEqual(text, list(range(min(text), len(it["columns"]))), it["columns"])
                        self.assertFalse({it["columns"][k] for k in text} & set(it.get("labels") or {}))

    def test_labels_are_latex(self):
        for lang in self.b:
            for did, it in self.items(lang, "data").items():
                for col, lab in (it.get("labels") or {}).items():
                    with self.subTest(lang=lang, data=did, column=col):
                        self.assertIn(col, it["columns"])
                        for ch in FORBIDDEN:
                            self.assertNotIn(ch, lab)
                        self.assertNotIn("|", outside_math(lab))   # Ag|AgCl: tex_escape writes \textbar{}
                        self.assertIsNone(re.search(r"(?<!\\)%", lab), lab)

    def test_new_items_say_what_they_hold(self):
        new = {d for ds in EXPECTED.values() for d in ds} | set(PANEL_DATA.values())
        for lang in self.b:
            data = self.items(lang, "data")
            for did in new:
                with self.subTest(lang=lang, data=did):
                    self.assertTrue(data[did]["description"].strip())
                    self.assertTrue(data[did]["plot"].get("x") and data[did]["plot"].get("y"))
        de, en = self.items("de", "data"), self.items("en", "data")
        self.assertNotEqual(de["kriechen-lmp-daten"]["description"], en["kriechen-lmp-daten"]["description"])

    def test_long_form_names_each_curve(self):
        data = self.items("de", "data")
        for did, col, want in (("kristall-linien-daten", "kurve", {"Linie", "Profil"}),
                               ("phasen2-diagramm-daten", "linie", {"Liquidus", "Solidus"}),
                               ("kriechen-lmp-daten", "kurve", {"Versuch", "Ausgleich"}),
                               ("ermuedung-haigh-daten", "kurve", {"Goodman", "Gerber"})):
            with self.subTest(data=did):
                it = data[did]
                k = it["columns"].index(col)
                self.assertTrue(want <= {r[k] for r in csv_rows(self.b["de"], it)[1:]})
                self.assertEqual(it["plot"].get("style"), "marks")

    def test_points_are_the_ones_drawn(self):
        ctx, secs = cases()
        r = T.run("haerte", dict(next(q for t, q in secs if t == "haerte")), ctx)
        it = self.items("de", "data")["haerte-hallpetch-daten"]
        got = [[float(v) for v in row] for row in csv_rows(self.b["de"], it)[1:]]
        self.assertEqual(len(got), len(r["hp"]["x"]))
        for row, x, y in zip(got, r["hp"]["x"], r["hp"]["y"]):
            self.assertAlmostEqual(row[0] / x, 1, places=5)
            self.assertAlmostEqual(row[1] / y, 1, places=5)
        lam = self.items("de", "data")["laminat-spannungen-daten"]
        rl = T.run("laminat", dict(next(q for t, q in secs if t == "laminat")), ctx)
        self.assertEqual(lam["rows"], sum(len(p["points"]) for p in rl["plies"]))

    def test_without_data_nothing_is_added(self):
        ctx, secs = cases()
        b = B.build({"sections": [{"tool": n, "req": r} for n, r in secs if n in ("xrd", "laminat", "kriechen")], "lang": "de",
                     "preview": {"item": ""}, "include": {"data": False}}, ctx, {})
        self.assertFalse(any(it.get("kind") == "data" for it in b["items"]))


class InfoboardChartDataTest(unittest.TestCase):
    """A pinned property chart on the info board carries the materials it shows; sketches carry nothing."""

    @staticmethod
    def board(*pins):
        return {"id": "b", "name": "Tafel", "frames": [{"id": "f1", "name": "Rahmen", "x": 0, "y": 0, "w": 800, "h": 600}],
                "cards": [{**p, "x": 0, "y": 300 * k, "w": 260, "h": 80, "frame": "f1"} for k, p in enumerate(pins)]}

    @staticmethod
    def build(board, include=None):
        return B.build({"sections": [{"tool": "infotafel", "req": {"board": board, "frame": None, "leave_out": []}}], "lang": "de",
                        "include": include or {}, "title": None}, T.Ctx(), {})

    def test_chart_pin_has_its_points(self):
        full = IB.make_pin({"kind": "figure", "fig": "chart", "req": {"x": "rho", "y": "E"}, "view": {}, "limits": None}, thumb=False)
        zoom = IB.make_pin({"kind": "figure", "fig": "chart", "req": {"x": "rho", "y": "E"}, "view": {}, "limits": [2, 3, 60, 90]}, thumb=False)
        sketch = IB.make_pin({"kind": "figure", "fig": "atlas", "gef": "perlit"}, thumb=False)
        b = self.build(self.board(full, zoom, sketch))
        data = {it["id"]: it for it in b["items"] if it.get("kind") == "data"}
        figs = [it["id"] for it in b["items"] if it.get("kind") == "figure"]
        self.assertEqual(sorted(data), ["r1-abb1-daten", "r1-abb2-daten"])
        self.assertEqual(len(figs), 3)
        self.assertGreater(data["r1-abb1-daten"]["rows"], data["r1-abb2-daten"]["rows"])
        self.assertGreater(data["r1-abb2-daten"]["rows"], 0)
        for row in csv_rows(b, data["r1-abb2-daten"])[1:]:
            self.assertTrue(2 <= float(row[0]) <= 3 and 60 <= float(row[1]) <= 90, row)
        for it in data.values():
            self.assertEqual(it["columns"], ["x", "y", "name", "klasse"])
            self.assertEqual(it["plot"], {"x": "x", "y": "y", "style": "marks"})
            for lab in it["labels"].values():
                for ch in FORBIDDEN:
                    self.assertNotIn(ch, lab)
        self.assertFalse(any(it.get("kind") == "data" for it in self.build(self.board(full), {"data": False})["items"]))


if __name__ == "__main__":
    unittest.main()
