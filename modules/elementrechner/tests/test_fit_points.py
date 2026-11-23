"""Single measured points left out of the fit of one kinetics figure: the figure refits, the report's numbers stay."""
import base64
import copy
import json
import math
import re
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from elementrechner import bundle as B  # noqa: E402
from elementrechner import server as SV  # noqa: E402
from labcalc import kinetics as KN  # noqa: E402

TS = [300, 320, 340, 360, 380]
TRUE = [1e13 * math.exp(-75000 / (KN.R * T)) for T in TS]
OUTLIER = [k * (3 if i == 2 else 1) for i, k in enumerate(TRUE)]      # no. 3 is three times too fast
ARR = {"kinetics": [{"kind": "arrhenius", "req": {"T": " ".join(map(str, TS)), "k": " ".join(f"{k:.8e}" for k in OUTLIER),
                                                  "unit_k": "s⁻¹"}}]}
EY = {"kinetics": [{"kind": "eyring", "req": {"T": " ".join(map(str, TS)), "k": " ".join(f"{k:.8e}" for k in OUTLIER)}}]}
TT = [0, 100, 200, 300, 400, 500, 600, 700]
CC = [math.exp(-0.004 * t) * (2.5 if i == 2 else 1) for i, t in enumerate(TT)]   # first order; no. 3 makes order 0 win
ORD = {"kinetics": [{"kind": "order", "req": {"t": " ".join(map(str, TT)), "c": " ".join(f"{c:.8f}" for c in CC),
                                              "unit_k": "s⁻¹"}}]}
FID = "kinetik-1"


def build(state, styles=None, lang="de", **extra):
    req = {"state": copy.deepcopy(state), **extra}
    if styles:
        req["styles"] = styles
    return B.build(req, lang)


def figure(d, fid=FID):
    return next(i for i in d["items"] if i.get("kind") == "figure" and i["id"] == fid)


def out(points, **spec):
    return {FID: {"options": {"ohne": points}, **spec}}


def keys_on(*ids):
    return {i: {"hidden": False} for i in ids}


def legend(d, fid=FID):
    return [s["label"] for s in figure(d, fid)["describe"]["series"]]


def value(d, key):
    return next(v for it in d["items"] if it.get("kind") == "values" for v in it["values"] if v["key"] == key)


class Arrhenius(unittest.TestCase):
    def test_the_outlier_left_out_brings_Ea_back(self):
        full = build(ARR, {FID: {"parts": keys_on("k.Ea", "k.r2")}}, describe_figures=True)
        cut = build(ARR, out("3", parts=keys_on("k.Ea", "k.r2")), describe_figures=True)
        self.assertFalse([x for x in legend(full) if "(75,00 " in x])
        self.assertTrue([x for x in legend(cut) if "(75,00 " in x], legend(cut))
        self.assertTrue([x for x in legend(cut) if "R² = 1,0000 (n = 4)" in x], legend(cut))
        self.assertNotEqual(cut["files"][f"fig/{FID}.png"], full["files"][f"fig/{FID}.png"])
        self.assertIn("Nicht im Ausgleich: Nr. 3", figure(cut)["caption"])
        self.assertNotIn("Nicht im Ausgleich", figure(full)["caption"])

    def test_eyring_follows(self):
        expected = KN.eyring([T for i, T in enumerate(TS) if i != 2], [k for i, k in enumerate(OUTLIER) if i != 2])
        cut = build(EY, out("3", parts=keys_on("k.H")), describe_figures=True)
        self.assertTrue([x for x in legend(cut) if B._nv(expected["dH_kJ"], 4, "de") in x], legend(cut))

    def test_eyring_caption_names_the_eyring_plot(self):
        for lang, word in (("de", "Eyring-Auftragung"), ("en", "Eyring plot")):
            cap = figure(build(EY, lang=lang))["caption"]
            self.assertIn(word, cap)
            self.assertNotIn("Arrhenius", cap)
        self.assertIn("Arrhenius-Auftragung", figure(build(ARR))["caption"])

    def test_report_numbers_stay_at_the_full_fit(self):
        full, cut = build(ARR), build(ARR, out("3"))
        self.assertEqual(value(cut, "ea-1"), value(full, "ea-1"))
        for name, data in full["files"].items():
            if name.endswith(".tex"):
                self.assertEqual(cut["files"][name], data, name)

    def test_english_caption(self):
        cap = figure(build(ARR, out("2,3"), "en"))["caption"]
        self.assertIn("Not in the fit: no. 2, 3", cap)

    def test_no_choice_is_the_default(self):
        plain = build(ARR, {FID: {"width_mm": 120}})
        for empty in ("", "99", "1,2,3"):                     # nothing, no such point, too few left
            d = build(ARR, {FID: {"width_mm": 120, "options": {"ohne": empty}}})
            self.assertEqual(d["files"][f"fig/{FID}.png"], plain["files"][f"fig/{FID}.png"], empty)
            self.assertEqual(figure(d)["caption"], figure(plain)["caption"])

    def test_older_style_without_the_option(self):
        d = build(ARR, {FID: {"width_mm": 120, "parts": {"residuen": {"hidden": True}}}})
        self.assertNotIn("{opt", figure(d)["caption"])
        self.assertNotIn("Nicht im Ausgleich", figure(d)["caption"])

    def test_points_are_clickable(self):
        for extra in ({"describe_figures": True}, {"describe_figures": True, "preview": {"item": FID, "svg": True}}):
            pts = figure(build(ARR, **extra))["describe"]["now"]["points"]
            self.assertEqual([p["id"] for p in pts], ["1", "2", "3", "4", "5"], extra)
            self.assertEqual({p["option"] for p in pts}, {"ohne"})

    def test_left_out_point_stays_clickable(self):
        pts = figure(build(ARR, out("3"), describe_figures=True))["describe"]["now"]["points"]
        self.assertIn("3", [p["id"] for p in pts])

    def test_too_few_points_have_no_option(self):
        state = {"kinetics": [{"kind": "arrhenius", "req": {"T": "300 320 340", "k": "1e-3 4e-3 2e-2"}}]}
        it = figure(build(state, describe_figures=True))
        self.assertEqual(it["describe"]["compose"]["options"], [])
        self.assertEqual(it["describe"]["now"]["points"], [])
        self.assertNotIn("{opt", it["caption"])

    def test_hidden_fit_line_has_no_effect(self):
        spec = {FID: {"width_mm": 120, "parts": {"anpassung": {"hidden": True}}}}
        plain = build(ARR, spec, describe_figures=True)
        spec[FID]["options"] = {"ohne": "3"}
        d = build(ARR, spec, describe_figures=True)
        self.assertNotIn("Nicht im Ausgleich", figure(d)["caption"])
        self.assertEqual(figure(d)["describe"]["now"]["points"], [])
        self.assertEqual(d["files"][f"fig/{FID}.png"], plain["files"][f"fig/{FID}.png"])

    def test_remaining_points_without_a_fit(self):
        state = {"kinetics": [{"kind": "arrhenius", "req": {"T": "300 300 300 350", "k": "1e-3 1.1e-3 0.9e-3 2e-2"}}]}
        d = build(state, out("4", parts=keys_on("k.Ea")), describe_figures=True)
        it = figure(d)
        self.assertNotIn("Regressionsgerade", it["caption"])
        self.assertIn("Nicht im Ausgleich: Nr. 4", it["caption"])
        self.assertFalse([x for x in legend(d) if "E_" in x])
        self.assertEqual(len(it["describe"]["now"]["points"]), 4)            # it can be put back


class Order(unittest.TestCase):
    def test_full_fit_is_order_zero(self):
        self.assertEqual(KN.order_fit(TT, CC)["best"], 0)

    def test_leaving_the_point_out_changes_the_order(self):
        full = figure(build(ORD))
        cut = build(ORD, out("3", parts=keys_on("k.k")), describe_figures=True)
        self.assertIn("Gesetz der Ordnung 0", full["caption"])
        cap = figure(cut)["caption"]
        self.assertIn("angepasstem Gesetz der Ordnung 1", cap)
        self.assertNotIn("Ordnung 0", cap)
        self.assertIn("Nicht im Ausgleich: Nr. 3", cap)
        row = next(x for x in legend(cut) if x.startswith("$k$"))
        self.assertIn(B._nv(0.004, 4, "de"), row)
        self.assertNotIn("s⁻¹", row)                                  # typed for order 0: not the unit of a first-order k

    def test_dataset_unit_follows_the_order(self):
        r = {"t": TT, "c": CC, "best": 0, "kind": "c", "dataset": {"id": "x"}, "unit_k": "mol L⁻¹ s⁻¹"}
        self.assertEqual(B._order_refit(r, {3})["unit_k"], "s⁻¹")

    def test_comparison_shows_the_former_best(self):
        full = build(ORD)
        part = next(p["id"] for p in figure(full)["parts"] if p["id"] == "ord.1")
        cut = build(ORD, out("3", parts=keys_on(part)), describe_figures=True)
        self.assertIn("gestricheltem Gesetz der Ordnung 0", figure(cut)["caption"])
        self.assertTrue([x for x in legend(cut) if x.startswith("Ordnung 1 (beste)")], legend(cut))
        self.assertTrue([x for x in legend(cut) if x.startswith("Ordnung 0 (Restabw.")], legend(cut))
        names = {p["id"]: p["label"] for p in figure(cut)["describe"]["compose"]["parts"]}
        self.assertEqual(names["ord.1"], "Ordnung 0")

    def test_values_stay_at_the_full_fit(self):
        full, cut = build(ORD), build(ORD, out("3"))
        self.assertIn("0", value(cut, "ordnung-1")["latex"])
        self.assertEqual(value(cut, "k-1"), value(full, "k-1"))

    def test_second_panel_follows(self):
        spec = {FID: {"options": {"ohne": "3"},
                      "combine": {"figure": f"{FID}-rms", "layout": "side", "options": {"ohne": "3"}}}}
        same = {FID: {"options": {"ohne": "3"}, "combine": {"figure": f"{FID}-rms", "layout": "side"}}}
        a, b = figure(build(ORD, spec)), figure(build(ORD, same))
        self.assertEqual(a["caption"].count("Nicht im Ausgleich: Nr. 3"), 2, a["caption"])
        self.assertEqual(b["caption"].count("Nicht im Ausgleich: Nr. 3"), 1, b["caption"])

    def test_no_order_fits_the_rest(self):
        state = {"kinetics": [{"kind": "order", "req": {"t": "0 10 20 30", "c": "0.5 0.6 0.7 0.1"}}]}
        d = build(state, out("4"), describe_figures=True)
        it = figure(d)
        self.assertNotIn("Gesetz der Ordnung", it["caption"])
        self.assertIn("Nicht im Ausgleich: Nr. 4", it["caption"])

    def test_points_are_clickable(self):
        pts = figure(build(ORD, describe_figures=True))["describe"]["now"]["points"]
        self.assertEqual([p["id"] for p in pts], [str(i) for i in range(1, 9)])

    def test_too_few_points_have_no_option(self):
        state = {"kinetics": [{"kind": "order", "req": {"t": "0 10 20", "c": "0.4 0.3 0.24"}}]}
        it = figure(build(state, describe_figures=True))
        self.assertEqual(it["describe"]["compose"]["options"], [])
        self.assertEqual(it["describe"]["now"]["points"], [])


class ModuleView(unittest.TestCase):
    """The module's own plot shows the customised figure: /api/bundle with ``preview`` draws that figure alone."""
    STATE = {"kinetics": [ARR["kinetics"][0], ORD["kinetics"][0],
                          {"kind": "sim", "req": {"model": "1", "params": {"k": "0.1", "a0": "1"}}}]}

    @classmethod
    def setUpClass(cls):
        cls.tmp = TemporaryDirectory()
        cls.before = getattr(SV, "STATE", None)
        SV.STATE = SV.State(Path(cls.tmp.name))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), SV.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        SV.STATE = cls.before
        cls.tmp.cleanup()

    def post(self, **body):
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/bundle",
                                     data=json.dumps({"state": self.STATE, "lang": "de", **body}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)
            return json.loads(r.read())

    def test_preview_draws_that_figure_with_its_style(self):
        view = {"item": "kinetik-2", "svg": False}
        plain = self.post(preview=view)
        styled = self.post(preview=view, styles={"kinetik-2": {"options": {"ohne": "3"}}})
        for d in (plain, styled):
            self.assertEqual([k for k in d["files"] if k.startswith("fig/")], ["fig/kinetik-2.png"])
            self.assertTrue(base64.b64decode(d["files"]["fig/kinetik-2.png"]).startswith(b"\x89PNG"))
        self.assertNotEqual(styled["files"]["fig/kinetik-2.png"], plain["files"]["fig/kinetik-2.png"])
        it = figure(styled, "kinetik-2")
        self.assertIn("Nicht im Ausgleich: Nr. 3", it["caption"])
        self.assertIn("Gesetz der Ordnung 1", it["caption"])

    def test_style_of_another_figure_is_not_drawn(self):
        view = {"item": "kinetik-2", "svg": False}
        plain = self.post(preview=view)
        other = self.post(preview=view, styles={"kinetik-1": {"options": {"ohne": "3"}}})
        self.assertEqual(other["files"]["fig/kinetik-2.png"], plain["files"]["fig/kinetik-2.png"])

    def test_a_failed_calculation_takes_no_number(self):
        """The page numbers its plots by the calculations that succeed (kinFigure in index.html)."""
        state = copy.deepcopy(self.STATE)
        state["kinetics"][0]["req"]["T"] = "300 320"                  # two temperatures for five k: an error
        d = build(state)
        ids = [i["id"] for i in d["items"] if i.get("kind") == "figure" and i["id"].startswith("kinetik-")]
        self.assertEqual(ids, ["kinetik-1", "kinetik-2"])
        self.assertTrue(figure(d, "kinetik-1")["caption"].startswith("Konzentration gegen Zeit"))
        self.assertTrue(figure(d, "kinetik-2")["caption"].startswith("Simulierter"))

    def test_page_keeps_the_view_hosts(self):
        page = (ROOT / "elementrechner" / "static" / "index.html").read_text(encoding="utf-8")
        for fold in ("kf", "ko", "ks"):
            self.assertRegex(page, rf'<div id="{fold}Plot"[^>]*><div id="{fold}Svg"></div></div>')
            self.assertIsNone(re.search(rf'#{fold}Plot["`]\)\.innerHTML', page))    # a redraw must not remove the overlay
        self.assertIn("...view }", page)
        self.assertIn("report: () => quietly(sendToReport)", page)    # painting leaves the page's state alone
        self.assertIn("view ? quietly(reportState) : reportState()", page)


if __name__ == "__main__":
    unittest.main()
