"""Baseline on T/R, per-spectrum report text, reader notes in the report, UTF-16 files, nu-tilde in report text."""
import base64
import copy
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from ftir import bundle, process, samples  # noqa: E402
from ftir.readers import Spectrum, load_bytes, to_csv, to_jcamp  # noqa: E402

X = np.arange(800.0, 2000.0 + 1e-9, 1.0)


def sloped_band(amp=0.6):
    """Absorbance: a Gaussian band (height amp) on a linear baseline 0.05 .. 0.12 (the two are known exactly)."""
    base = 0.05 + 0.07 * (X - X[0]) / (X[-1] - X[0])
    return base + amp * np.exp(-0.5 * ((X - 1400.0) / 20.0) ** 2), base


PTS = {"op": "baseline", "method": "points", "pts": [800, 1100, 1700, 2000], "interp": "linear"}


class BaselineTR(unittest.TestCase):
    def test_band_height_survives_in_T_and_R(self):
        a, _ = sloped_band()
        for unit in ("T", "R"):
            sp = Spectrum("t", X, 100 * 10 ** (-a), unit)
            out = process.apply(sp, [PTS]).spectrum
            self.assertEqual(out.yunit, unit)
            h = float(np.max(process.to_absorbance(out.y, unit)))
            # reference: the band height 0.600 that the same baseline gives in absorbance; the old additive %T
            # correction gave 0.446
            self.assertAlmostEqual(h, 0.600, delta=0.004)

    def test_equals_absorbance_correction_for_every_method(self):
        a, _ = sloped_band()
        t = Spectrum("t", X, 100 * 10 ** (-a), "T")
        for st in (PTS, {"op": "baseline", "method": "rubber"}, {"op": "baseline", "method": "als", "lam": 6, "p": 0.01},
                   {"op": "baseline", "method": "poly", "deg": 2}):
            via_t = process.to_absorbance(process.apply(t, [st]).spectrum.y, "T")
            via_a = process.apply(Spectrum("a", X, a, "A"), [st]).spectrum.y
            np.testing.assert_allclose(via_t, via_a, atol=1e-9, err_msg=st["method"])

    def test_baseline_curve_is_in_T_and_corrected_baseline_is_100(self):
        a, base = sloped_band(0.0)
        p = process.apply(Spectrum("t", X, 100 * 10 ** (-a), "T"), [PTS])
        np.testing.assert_allclose(p.baseline, 100 * 10 ** (-base), rtol=2e-3)
        np.testing.assert_allclose(p.spectrum.y, 100.0, atol=0.3)


class Utf16(unittest.TestCase):
    def setUp(self):
        a, _ = sloped_band()
        self.sp = Spectrum("u16", X, a, "A")

    def _same(self, got):
        self.assertEqual(len(got), 1)
        np.testing.assert_allclose(got[0].x, self.sp.x, atol=1e-6)
        np.testing.assert_allclose(got[0].y, self.sp.y, atol=1e-5)

    def test_csv_and_jcamp_in_utf16(self):
        for name, txt in (("a.csv", to_csv(self.sp)), ("a.jdx", to_jcamp(self.sp))):
            for codec in ("utf-16", "utf-16-le", "utf-16-be"):
                data = txt.encode(codec)
                if codec != "utf-16" and not data.startswith((b"\xff\xfe", b"\xfe\xff")) and codec == "utf-16-be":
                    data = b"\xfe\xff" + data           # big-endian text normally carries a BOM
                self._same(load_bytes(data, name))


class Replicates(unittest.TestCase):
    """Mean +/- U of band areas over replicate spectra: type A, s/sqrt(n), n-1 degrees of freedom."""
    STATE = {"bands": [{"name": "Band", "lo": 1300, "hi": 1500}]}

    def spectra(self, scales):
        a, _ = sloped_band(0.5)
        base = 0.05 + 0.07 * (X - X[0]) / (X[-1] - X[0])
        return [Spectrum(f"r{i}", X, base + (a - base) * s, "A") for i, s in enumerate(scales)]

    def test_mean_and_expanded_uncertainty(self):
        from ftir import uncert as UC
        from ftir.analysis import run
        ans = [run(sp, self.STATE) for sp in self.spectra([1.0, 1.04, 0.97, 1.02])]
        areas = np.array([a.bands[0]["area"] for a in ans])
        out = UC.replicates(ans, {}, "de")
        r = next(x for x in out["results"] if x["id"] == "rep-band1-area")
        s = float(np.std(areas, ddof=1))
        self.assertAlmostEqual(r["value"], float(np.mean(areas)), places=9)
        self.assertAlmostEqual(r["u"], s / 2.0, places=9)                       # s / sqrt(4)
        self.assertAlmostEqual(r["res"]["U"], 3.182446305 * s / 2.0, delta=1e-6)   # t(0.975; 3) = 3.1824
        self.assertEqual(r["n"], 4)

    def test_report_carries_the_replicate_table_only_when_asked(self):
        raw, name = samples.make("pet")
        raw2, name2 = samples.make("mix")
        st = {"peaks": {"params": {}}, "bands": [{"name": "Band", "lo": 1500, "hi": 1800}]}
        d = bundle.build([(raw, name, 0, st), (raw2, name2, 0, st)], {"items": [], "unc_replicates": True}, "de")
        ids = [it.get("id") for it in d["items"]]
        self.assertIn("unsicherheit-wiederholungen", ids)
        d = bundle.build([(raw, name, 0, st), (raw2, name2, 0, st)], {"items": []}, "de")
        self.assertNotIn("unsicherheit-wiederholungen", [it.get("id") for it in d["items"]])


class Numerics(unittest.TestCase):
    def test_savgol_on_one_and_two_points(self):
        for y in ([2.5], [1.0, 3.0]):
            out = process.savgol(np.array(y), 9, 2)
            np.testing.assert_allclose(out, y)                    # returned unchanged (the old copy gave 3 values)
        self.assertEqual(len(process.savgol(np.array([1.0]), 9, 2, deriv=1)), 1)

    def test_module_version_matches_module_json(self):
        import json
        import ftir
        meta = json.loads((ROOT / "module.json").read_text(encoding="utf-8"))
        self.assertEqual(ftir.__version__, meta["version"])


class ServerRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import json
        import threading
        import urllib.request
        from http.server import ThreadingHTTPServer
        from tempfile import TemporaryDirectory

        from ftir import server as S
        cls.S, cls.json, cls.rq = S, json, urllib.request
        cls.tmp = TemporaryDirectory()
        S.STATE = S.State(Path(cls.tmp.name))
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def post(self, path, body=None, raw=None):
        import urllib.error
        data = raw if raw is not None else self.json.dumps(body if body is not None else {}).encode()
        req = self.rq.Request(self.base + path, data=data, method="POST")
        try:
            with self.rq.urlopen(req, timeout=60) as r:
                return r.status, self.json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, self.json.loads(e.read())

    def test_replicates_route_and_errors(self):
        ids = []
        for which in ("pet", "mix"):
            code, j = self.post("/api/sample", {"which": which})
            ids.append(j["spectra"][0]["id"])
        st = {"bands": [{"name": "CO", "lo": 1650, "hi": 1780}], "pipeline": []}
        code, j = self.post("/api/uncert/replicates", {"items": [{"id": i, "state": st} for i in ids]})
        self.assertEqual(code, 200, j)
        self.assertEqual(j["n"], 2)
        self.assertTrue(any(r["id"] == "rep-band1-area" for r in j["results"]))
        code, j = self.post("/api/uncert/replicates", {"items": [{"id": ids[0], "state": st}]})
        self.assertEqual(code, 400)                                # one spectrum is not a replicate set
        code, j = self.post("/api/uncert/replicates", [1, 2])
        self.assertEqual(code, 400)                                # a body that is not an object is refused, not a crash

    def test_derive_keeps_log_reflectance_unit(self):
        x = np.arange(800.0, 2000.0, 2.0)
        sps = []
        for k, s in enumerate((0.6, 0.5)):
            r = 100 * 10 ** (-(0.05 + s * np.exp(-0.5 * ((x - 1400) / 20) ** 2)))
            raw = to_jcamp(Spectrum(f"R{k}", x, r, "R"), f"R{k}").encode()
            code, j = self.post(f"/api/load?name=R{k}.jdx", raw=raw)
            self.assertEqual(code, 200, j)
            sps.append(j["spectra"][0]["id"])
        code, j = self.post("/api/derive", {"op": "avg", "ids": sps})
        self.assertEqual(code, 200, j)
        self.assertEqual(j["spectra"][0]["yunit"], "LR")           # was "A" for reflectance


class ReportText(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = samples.make("pet")
        cls.raw2, cls.name2 = samples.make("mix")

    @staticmethod
    def methods(d):
        return base64.b64decode(d["files"]["text-methodik.tex"]).decode("utf-8")      # files are stored as base64

    def build(self, st1, st2, lang="de"):
        return bundle.build([(self.raw, self.name, 0, copy.deepcopy(st1)), (self.raw2, self.name2, 0, copy.deepcopy(st2))],
                            {"items": []}, lang)

    def test_comparison_describes_each_spectrum(self):
        s1 = {"pipeline": [{"op": "to_abs"}, {"op": "smooth", "method": "sg", "points": 9, "order": 2}]}
        s2 = {"pipeline": [{"op": "baseline", "method": "rubber"}, {"op": "normalize", "mode": "max"}]}
        de = self.methods(self.build(s1, s2))
        self.assertIn("Bearbeitung von", de)            # the second spectrum has its own processing sentence
        self.assertIn("Gummiband", de)
        self.assertNotIn("wie Probe_Folie", de)
        en = self.methods(self.build(s1, s2, "en"))
        self.assertIn("Processing of", en)

    def test_comparison_same_processing_is_stated_once(self):
        s = {"pipeline": [{"op": "cut", "lo": 700, "hi": 3800}]}
        de = self.methods(self.build(s, s))
        self.assertIn("wurden wie", de)
        self.assertNotIn("Bearbeitung von", de)

    def test_guessed_units_reach_the_report(self):
        x = np.arange(4000.0, 650.0, -2.0)
        y = 0.5 * np.exp(-0.5 * ((x - 1700.0) / 30.0) ** 2) + 0.05
        csv = "\n".join(f"{a:.1f};{b:.5f}" for a, b in zip(x, y)).encode("utf-8")
        sp = load_bytes(csv, "bare.csv")[0]
        kinds = [w["kind"] for w in sp.meta.get("warnings", [])]
        self.assertIn("guess_y", kinds)
        for lang, word in (("de", "geraten"), ("en", "guessed")):
            d = bundle.build([(csv, "bare.csv", 0, {"peaks": {"params": {}}})], {"items": []}, lang)
            t = self.methods(d)
            self.assertIn(word, t)
            self.assertNotIn("Falls falsch", t)
            self.assertNotIn("If wrong", t)
        d = bundle.build([(csv, "bare.csv", 0, {"_read": {"yunit": "A"}})], {"items": []}, "de")
        self.assertIn("gewählt", self.methods(d))

    def test_tx_keeps_nu_tilde(self):
        self.assertIn(r"\tilde{\nu}", bundle.tx("ν̃ = 1/λ"))


if __name__ == "__main__":
    unittest.main()
