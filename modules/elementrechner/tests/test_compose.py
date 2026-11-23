"""Composed report figures: a default-off part is drawn and named only while chosen, and two figures join as vectors."""
import base64
import copy
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from elementrechner import bundle as B  # noqa: E402
from laboptional import skip_unless  # noqa: E402

TS = [300, 320, 340, 360, 380]
KIN = {"kinetics": [
    {"kind": "arrhenius", "req": {"T": " ".join(map(str, TS)),
                                  "k": " ".join(f"{1e13 * math.exp(-75000 / (8.314462618 * T)):.6e}" for T in TS),
                                  "unit_k": "s⁻¹"}},
    {"kind": "order", "req": {"t": "0 60 120 240 480 960",
                              "c": " ".join(str(0.1 * math.exp(-2e-3 * x) * (1 + 0.01 * (-1) ** i))
                                            for i, x in enumerate((0, 60, 120, 240, 480, 960)))}},
    {"kind": "sim", "req": {"model": "consec", "params": {"k1": 0.3, "k2": 0.1, "a0": 1}}}]}
TITRATION = {"titration": {"analyte": "0,1 M CH3COOH", "V0": 25, "titrant": "NaOH", "c": 0.1, "Vmax": 50}}


def figure(d, fid):
    return next(i for i in d["items"] if i.get("kind") == "figure" and i["id"] == fid)


def build(state, styles=None, lang="de"):
    req = {"state": copy.deepcopy(state)}
    if styles:
        req["styles"] = styles
    return B.build(req, lang)


class Parts(unittest.TestCase):
    def test_order_layer_only_while_chosen(self):
        off = build(KIN)
        it = figure(off, "kinetik-2")
        part = next(p for p in it["parts"] if p["id"].startswith("ord."))
        self.assertTrue(part["off"])
        self.assertNotIn("Gesetz der Ordnung " + part["id"][-1], it["caption"])
        on = build(KIN, {"kinetik-2": {"parts": {part["id"]: {"hidden": False}}}})
        self.assertIn("gestricheltem Gesetz der Ordnung " + part["id"][-1], figure(on, "kinetik-2")["caption"])
        self.assertNotEqual(on["files"]["fig/kinetik-2.png"], off["files"]["fig/kinetik-2.png"])

    @skip_unless("pka")
    def test_indicator_note_only_while_chosen(self):
        off = figure(build(TITRATION), "titration")
        self.assertNotIn("Umschlagbereich", off["caption"])
        self.assertTrue(next(p for p in off["parts"] if p["id"] == "indikator")["off"])
        spec = {"titration": {"parts": {"indikator": {"hidden": False}, "indikator.fehler": {"hidden": False}}}}
        on = figure(build(TITRATION, spec), "titration")
        self.assertIn("Umschlagbereich", on["caption"])
        self.assertEqual(on["caption"].replace(" Farbig hinterlegt: Umschlagbereich des am besten geeigneten Indikators.", ""),
                         off["caption"])

    def test_default_on_curve_can_be_hidden(self):
        d = build(KIN, {"kinetik-3": {"parts": {"sp.B": {"hidden": True}}}})
        it = figure(d, "kinetik-3")
        self.assertIs(next(p for p in it["parts"] if p["id"] == "sp.B")["shown"], False)
        self.assertNotEqual(d["files"]["fig/kinetik-3.png"], build(KIN)["files"]["fig/kinetik-3.png"])

    def test_child_needs_parent(self):
        import labcompose
        parts = [{"id": "a", "off": True}, {"id": "a.b", "parent": "a", "off": True}]
        self.assertEqual(labcompose.active(parts, {"parts": {"a.b": {"hidden": False}}}), set())

    def test_rate_panel_is_offered_but_not_a_figure(self):
        d = build(KIN)
        self.assertFalse([i for i in d["items"] if i.get("id") == "kinetik-2-rms"])
        self.assertNotIn("fig/kinetik-2-rms.pdf", d["files"])


class Combined(unittest.TestCase):
    def test_two_figures_join_as_vectors(self):
        spec = {"kinetik-1": {"parts": {"k.Ea": {"hidden": False}},
                              "combine": {"figure": "kinetik-2-rms", "layout": "side", "letters": True}},
                "kinetik-3": {"parts": {"thalb": {"hidden": False}, "tbmax": {"hidden": False}},
                              "combine": {"figure": "kinetik-2", "layout": "stack",
                                          "parts": {"thalb": {"hidden": False}}}}}
        d = build(KIN, spec)
        for fid in ("kinetik-1", "kinetik-3"):
            it = figure(d, fid)
            self.assertTrue(it["caption"].startswith("(a) "), it["caption"])
            self.assertIn(" (b) ", it["caption"])
            pdf = base64.b64decode(d["files"][f"fig/{fid}.pdf"])
            self.assertTrue(pdf.startswith(b"%PDF"))
            self.assertNotIn(b"/Subtype /Image", pdf)        # stays vector graphics
            self.assertNotIn("notes", it.get("style") or {})


if __name__ == "__main__":
    unittest.main()
