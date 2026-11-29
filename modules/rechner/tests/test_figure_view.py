"""Eine angepasste Abbildung in der Grafik des Moduls (Lab.figureView): /api/bundle zeichnet nur diese eine."""
import base64
import copy
import json
import struct
import sys
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from matplotlib.figure import Figure  # noqa: E402

VIEW = {"xmin": -1, "xmax": 7, "ymin": -5, "ymax": 40}
ROWS = [{"id": "t", "kind": "table", "table": {"cols": [{"name": "x1", "values": ["1", "2", "3", "4", "5", "6"]},
                                                        {"name": "y1", "values": ["2", "4", "30", "8", "10", "12"]}]}},
        {"id": "r", "src": "y1 ~ m x1"}]
REQ = {"values": [], "angle": "rad", "lang": "de",
       "envs": [{"id": "e1", "name": "Blatt", "items": [{"id": "l", "type": "calc", "src": "t = 0..4 step 1", "report": True},
                                                        {"id": "z", "type": "calc", "src": "z = t^2", "report": True}]}],
       "plots": [{"title": "Erste", "view": VIEW, "env": "", "rows": [{"id": "1", "src": "y = x"}]},
                 {"title": "Zweite", "view": VIEW, "env": "", "rows": ROWS}]}


def width(png: bytes) -> int:
    return struct.unpack(">I", png[16:20])[0]


class FigureView(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from rechner import server
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def bundle(self, **extra):
        body = json.dumps({**copy.deepcopy(REQ), **extra}).encode()
        url = f"http://127.0.0.1:{self.srv.server_address[1]}/api/bundle"
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            self.assertEqual(r.status, 200)
            return json.loads(r.read())

    @staticmethod
    def figures(b):
        return {i["id"]: i for i in b["items"] if i.get("kind") == "figure"}

    def test_full_build_has_every_figure(self):
        b = self.bundle()
        self.assertEqual(set(self.figures(b)), {"diagramm1", "diagramm2", "zeile1"})
        for fid in self.figures(b):
            self.assertIn(f"fig/{fid}.png", b["files"])
            self.assertIn(f"fig/{fid}.pdf", b["files"])

    def test_preview_draws_only_that_figure_with_its_style(self):
        style = {"options": {"ohne-r": "3"}}
        real = Figure.savefig
        saved = []

        def counted(fig, *a, **k):
            saved.append(k.get("format"))
            return real(fig, *a, **k)
        with mock.patch.object(Figure, "savefig", counted):
            b = self.bundle(preview={"item": "diagramm2", "svg": False}, styles={"diagramm2": style})
        self.assertEqual(saved, ["png"])                     # ein Bild, kein PDF, keine andere Abbildung
        self.assertEqual([k for k in b["files"] if k.startswith("fig/")], ["fig/diagramm2.png"])
        request = b["source"]["request"]
        self.assertEqual(request["preview"], {"item": "diagramm2", "svg": False})
        self.assertEqual(request["styles"], {"diagramm2": style})
        self.assertEqual(self.figures(b)["diagramm2"]["caption"], "Zweite. Nicht im Ausgleich: Nr. 3.")

        plain = self.bundle(preview={"item": "diagramm2", "svg": False})
        self.assertEqual([k for k in plain["files"] if k.startswith("fig/")], ["fig/diagramm2.png"])
        self.assertNotEqual(plain["files"]["fig/diagramm2.png"], b["files"]["fig/diagramm2.png"])

    def test_sharper_image_for_the_view(self):
        png = lambda b: base64.b64decode(b["files"]["fig/diagramm2.png"])       # noqa: E731
        normal = png(self.bundle(preview={"item": "diagramm2", "svg": False}))
        sharp = png(self.bundle(preview={"item": "diagramm2", "svg": False, "dpi": 200}))
        self.assertGreater(width(sharp), width(normal) * 1.3)

    def test_page_registers_the_view(self):
        html = (ROOT / "rechner" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn('build: ({ lang, include, title, view }) => api("api/bundle", { ...reportBody(), lang, include, title, ...view }, !!view)', html)
        self.assertIn('Lab.figureView({ host: "#stage", report: sendToReport, state: figureState, figure: plotFigure, live: {', html)


if __name__ == "__main__":
    unittest.main()
