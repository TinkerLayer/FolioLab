"""Eine im Grafikfenster angepasste Abbildung im Diagramm der Seite (Lab.figureView): /api/bundle mit preview und styles."""
import base64
import json
import re
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(ROOT / "tests"))

from test_fit_points import CREEP  # noqa: E402
from test_werkstoffe import all_cases  # noqa: E402
from werk import bundle as B  # noqa: E402

FATIGUE = {"tool": "ermuedung",
           "req": {"rows": [{"sa": 400, "N": 1e4}, {"sa": 350, "N": 5e4}, {"sa": 300, "N": 2e5}, {"sa": 260, "N": 1e6},
                            {"sa": 240, "N": 1e7, "runout": True}], "mat": {"Rm": 800, "Re": 600}, "model": "goodman",
                   "marin": {"Rm": 800, "d": 10}, "series": [-2, 1, -3, 5, -1, 3, -4, 4, -2]}}
ITEM = "ermuedung-woehler"
PNG = b"\x89PNG\r\n\x1a\n"


def figure_files(bundle):
    return sorted(k for k in bundle["files"] if k.startswith("fig/"))


def page_figures():
    """Abbildungen, die die Seite je Werkzeug nennt: die Rückgabewerte in REPORT_FIG, ohne die verglichenen Ansichten."""
    page = (ROOT / "werk" / "static" / "index.html").read_text(encoding="utf-8")
    block = page.split("const REPORT_FIG = {", 1)[1].split("\n};", 1)[0]
    out, tool = {}, None
    for line in block.splitlines():
        head = re.match(r"  (\w+): \(", line)
        if head:
            tool = head.group(1)
        if tool:
            out.setdefault(tool, set()).update(re.findall(r'(?<!=== )"([a-z]+)"', line.split("//")[0]))
    return out


class BundleRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werk import server as S
        cls.tmp = TemporaryDirectory()
        cls.old_state = getattr(S, "STATE", None)
        cls.S = S
        S.STATE = S.State(Path(cls.tmp.name))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.S.STATE = cls.old_state
        cls.tmp.cleanup()

    def bundle(self, **extra):
        data = json.dumps({"sections": [FATIGUE], "lang": "de", **extra}).encode()
        req = urllib.request.Request(self.base + "/api/bundle", data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out = json.loads(r.read())
        except urllib.error.HTTPError as e:
            self.fail(e.read())
        self.assertNotIn("error", out)
        return out

    @staticmethod
    def item(bundle, fid):
        return next(i for i in bundle["items"] if i.get("id") == fid)

    def test_preview_draws_that_figure_with_the_style(self):
        view = {"item": ITEM, "svg": False}
        plain = self.bundle(preview=view)
        styled = self.bundle(preview=view, styles={ITEM: {"options": {"ohne": "2"}}})
        for out in (plain, styled):
            self.assertEqual(figure_files(out), [f"fig/{ITEM}.png"])         # keine andere Abbildung, kein PDF
        png = base64.b64decode(styled["files"][f"fig/{ITEM}.png"])
        self.assertTrue(png.startswith(PNG))
        self.assertNotEqual(png, base64.b64decode(plain["files"][f"fig/{ITEM}.png"]))
        it = self.item(styled, ITEM)
        self.assertIn("style", it)
        self.assertIn("nicht im Ausgleich: Nr. 2", it["caption"])
        self.assertNotIn("nicht im Ausgleich", self.item(plain, ITEM)["caption"])

    def test_style_of_another_figure_is_not_drawn(self):
        out = self.bundle(preview={"item": "ermuedung-haigh", "svg": False}, styles={ITEM: {"options": {"ohne": "2"}}})
        self.assertEqual(figure_files(out), ["fig/ermuedung-haigh.png"])
        self.assertNotIn("style", self.item(out, ITEM))

    def test_without_a_view_nothing_changes(self):
        out = self.bundle()
        ids = ("ermuedung-woehler", "ermuedung-haigh", "ermuedung-rainflow")
        self.assertTrue({f"fig/{i}.{e}" for i in ids for e in ("png", "pdf")} <= set(out["files"]))
        self.assertFalse({"preview", "styles"} & set(out["source"]["request"]))


class PageMapping(unittest.TestCase):
    def test_every_figure_the_page_names_exists(self):
        ctx, secs = all_cases()
        secs = [(t, {**r, "rows": CREEP}) if t == "kriechen" else (t, r) for t, r in secs]   # mit Kriechraten: auch Norton
        made = set()
        for tool, req in secs:
            d = B.build({"sections": [{"tool": tool, "req": req}], "lang": "de", "preview": {"item": ""}}, ctx, {})
            made |= {i["id"] for i in d["items"] if i.get("kind") == "figure"}
        named = page_figures()
        self.assertEqual(set(named), {"auswahl", "kristall", "struktur", "gitter", "xrd", "phasen", "stahl", "ermuedung",
                                      "weibull", "bruch", "haerte", "korrosion", "kriechen", "elektrochemie"})
        for tool, ids in named.items():
            for fid in ids:
                self.assertIn(f"{tool}-{fid}", made)
        self.assertTrue(any(i.startswith("struktur-a-") for i in made))      # je Ansicht der Struktur eine Abbildung


if __name__ == "__main__":
    unittest.main()
