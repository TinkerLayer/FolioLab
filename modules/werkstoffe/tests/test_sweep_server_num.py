"""Shared-code migration: XRD smoothing on labnum, the server on labserve (same routes, same answers)."""
from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from werk import xrd as XR  # noqa: E402


def old_savgol(y, window, order=2):
    """The smoothing as it was before the move to labnum (independent reference)."""
    n = len(y)
    window = int(window) | 1
    if window < order + 2 or n < window:
        return y.copy()
    h = window // 2
    k = np.arange(-h, h + 1)
    A = np.vander(k, order + 1, increasing=True)
    coef = np.linalg.pinv(A)[0]
    out = np.convolve(y, coef[::-1], mode="same")
    for i in list(range(h)) + list(range(n - h, n)):
        lo, hi = max(0, i - h), min(n, i + h + 1)
        kk = np.arange(lo, hi) - i
        Ai = np.vander(kk, min(order + 1, len(kk)), increasing=True)
        out[i] = (np.linalg.pinv(Ai)[0] @ y[lo:hi])
    return out


class SavgolTest(unittest.TestCase):
    def test_same_numbers_as_before_for_all_lengths_and_windows(self):
        rng = np.random.default_rng(7)
        for n in (0, 1, 2, 3, 5, 9, 31, 400):
            y = rng.normal(size=n).cumsum()
            for w in (3, 5, 6, 11, 21, 51):
                for order in (2, 3):
                    a, b = XR.savgol(y, w, order), old_savgol(y, w, order)
                    self.assertEqual(a.shape, b.shape)
                    np.testing.assert_allclose(a, b, rtol=0, atol=1e-9, err_msg=f"n={n} w={w} order={order}")


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werk import server as S
        cls.S = S
        cls.tmp = TemporaryDirectory()
        S.STATE = S.State(Path(cls.tmp.name))
        S.Handler.out_root = S.STATE.out_root
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.S.Handler.out_root = None
        cls.tmp.cleanup()

    def call(self, path, body=None, raw=None, method=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method or ("POST" if data is not None else "GET"))
        for k, v in (headers or {}).items():
            req.add_header(k, v)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def test_static_routes_and_shared_scripts(self):
        for p, ctype in (("/", "text/html"), ("/infoboard.js", "text/javascript"), ("/labcore.js", "text/javascript"),
                         ("/labdialog.js", "text/javascript"), ("/labplot.js", "text/javascript")):
            code, body, h = self.call(p)
            self.assertEqual(code, 200, p)
            self.assertTrue(h["Content-Type"].startswith(ctype), p)
        page = self.call("/")[1].decode("utf-8")
        for s in ("labcore.js", "labdialog.js", "labtabs.js", "labtable.js", "labfile.js", "labplot.js"):
            self.assertIn(f'<script src="{s}">', page)
        self.assertEqual(self.call("/nope")[0], 404)
        self.assertEqual(self.call("/static/../server.py")[0], 404)

    def test_meta_reports_library_and_restore_state(self):
        code, body, _ = self.call("/api/meta")
        m = json.loads(body)
        self.assertEqual(code, 200)
        self.assertIn("library_error", m)
        self.assertEqual(m["restore_errors"], [])

    def test_errors_keep_their_status(self):
        self.assertEqual(self.call("/api/tool/weibull", {"values": [1, 2]})[0], 400)      # ToolError
        self.assertEqual(self.call("/api/tool/gibtsnicht", {})[0], 404)          # LookupError, as before
        self.assertEqual(self.call("/api/load?name=x.bin&kind=exe", raw=b"0")[0], 400)
        self.assertEqual(self.call("/api/nirgends", {})[0], 404)
        code, body, _ = self.call("/api/dataset/columns", {"id": "unbekannt"})
        self.assertIn(code, (400, 404))
        self.assertTrue(json.loads(body)["error"])
        # a body that is not a JSON object is a 400 answer, no crash
        self.assertEqual(self.call("/api/remove", raw=b"[1]")[0], 400)

    def test_dataset_columns_and_table(self):
        """A real dataset through /api/dataset (the columns are dicts; reading them as attributes was a 500)."""
        import labdataset as DSET
        from labshare import Sharebox
        e = self.S.STATE.envs
        e.ensure()
        ds = DSET.from_columns("Weibull", [{"key": "s", "name": "Festigkeit", "unit": "MPa", "values": [310.0, 325.0, 298.0]}])
        sid = Sharebox(e.suite, e.project).publish_dataset({"module": "datenaufbereitung", "env": "e1", "env_name": "P", "item_name": "T"},
                                                          "Weibull", ds, ["werkstoffe"])["id"]
        code, body, _ = self.call("/api/dataset/columns", {"id": sid})
        self.assertEqual(code, 200, body)
        self.assertEqual([(c["key"], c["unit"]) for c in json.loads(body)["columns"]], [("s", "MPa")])
        code, body, _ = self.call("/api/dataset/table", {"id": sid, "keys": ["s"]})
        self.assertEqual((code, json.loads(body)["values"]["s"]), (200, [310.0, 325.0, 298.0]))

    def test_foreign_origin_and_host_are_refused(self):
        code, body, _ = self.call("/api/items", {}, headers={"Origin": "https://example.com"})
        self.assertEqual(code, 403)
        code, body, _ = self.call("/api/meta", headers={"Host": "evil.example"})
        self.assertEqual(code, 403)

    def test_name_with_percent_is_loaded_unchanged(self):
        raw = "\n".join(f"{a:.3f} {b:.2f}" for a, b in zip(np.linspace(20, 80, 200), np.linspace(5, 50, 200))).encode()
        code, body, _ = self.call("/api/load?name=" + urllib.request.quote("100% Probe.xy"), raw=raw)
        self.assertEqual(code, 200, body)
        self.assertEqual(json.loads(body)["name"], "100% Probe.xy")

    def test_open_folder_route_does_not_pretend(self):
        code, body, _ = self.call("/api/open", {"folder": str(Path(self.tmp.name).parent / "ausserhalb")})
        self.assertEqual(code, 200)
        self.assertFalse(json.loads(body)["ok"])


class PageTest(unittest.TestCase):
    def test_page_uses_the_shared_helpers(self):
        page = (ROOT / "werk" / "static" / "index.html").read_text("utf-8")
        self.assertNotIn("\ufeff", page)                       # no byte-order mark written into SVG or JSON downloads
        self.assertNotRegex(page, r"(?<![\w.])(confirm|alert|prompt)\(")
        self.assertNotIn('<dialog id="dlg">', page)
        self.assertNotIn("navigator.clipboard.writeText", page)
        for needle in ("LabDialog.confirm", "LabMenu.bar", "LabKeys.bind", "LabFile.drop", "LabPlot.exportSvg", "LabCore.copy"):
            self.assertIn(needle, page)

class SharedRecordsTest(unittest.TestCase):
    def test_version_in_one_place(self):
        import werk
        meta = json.loads((ROOT / "module.json").read_text("utf-8"))
        self.assertEqual(werk.__version__, meta["version"])

    def test_savitzky_comes_from_the_shared_record(self):
        import labcite
        from werk import refs as RF
        self.assertNotIn("savitzky1964", RF.REFS)
        self.assertTrue(RF.known("savitzky1964"))
        self.assertEqual(RF.rec("savitzky1964")["doi"], labcite.SHARED["savitzky1964"]["doi"])
        self.assertEqual(RF.rec("savitzky1964")["authors"], labcite.SHARED["savitzky1964"]["authors"])

if __name__ == "__main__":
    unittest.main()
