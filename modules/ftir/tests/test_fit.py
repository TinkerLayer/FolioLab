"""Band fitting (ftir/fit.py), mixture fit warnings and JCAMP NTUPLES / PEAK TABLE."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from ftir import fit as FT  # noqa: E402
from ftir import search as SR  # noqa: E402
from ftir.readers import ReadError, load_bytes  # noqa: E402

X = np.arange(1500.0, 1900.0, 1.0)
TRUTH = [(0.60, 1720.0, 30.0), (0.30, 1690.0, 25.0)]


def spectrum(shape="gauss", noise=0.0, seed=3):
    y = 0.05 + 0.0002 * (X - 1500)
    for h, c, w in TRUTH:
        y = y + h * FT.profile(shape, X, c, w, 0.5)
    return y + np.random.default_rng(seed).normal(0, noise, len(X))


class BandFit(unittest.TestCase):
    def test_noiseless_gauss_recovers_the_parameters(self):
        r = FT.fit_bands(X, spectrum(), "A", 1500, 1900, centers=[1722, 1688], shape="gauss")
        got = sorted(r["bands"], key=lambda b: -b["center"])
        for b, (h, c, w) in zip(got, TRUTH):
            self.assertAlmostEqual(b["height"], h, delta=1e-4)
            self.assertAlmostEqual(b["center"], c, delta=0.01)
            self.assertAlmostEqual(b["fwhm"], w, delta=0.01)
            # analytic area of a Gauss profile: h w sqrt(pi / (4 ln 2))
            self.assertAlmostEqual(b["area"], h * w * math.sqrt(math.pi / (4 * math.log(2))), delta=2e-3)
        self.assertGreater(r["r2"], 0.999999)

    def test_noisy_fit_is_within_its_standard_uncertainties(self):
        r = FT.fit_bands(X, spectrum(noise=0.002), "A", 1500, 1900, centers=[1722, 1688], shape="gauss")
        for b, (h, c, w) in zip(sorted(r["bands"], key=lambda b: -b["center"]), TRUTH):
            self.assertLess(abs(b["height"] - h), 4 * b["u_height"])
            self.assertLess(abs(b["center"] - c), 4 * b["u_center"])
            self.assertLess(abs(b["fwhm"] - w), 4 * b["u_fwhm"])
            self.assertGreater(b["u_area"], 0)
        self.assertAlmostEqual(r["rmse"], 0.002, delta=3e-4)             # the noise that was put in

    def test_lorentz_and_pseudo_voigt(self):
        for shape in ("lorentz", "pvoigt"):
            r = FT.fit_bands(X, spectrum(shape), "A", 1500, 1900, centers=[1722, 1688], shape=shape)
            b = sorted(r["bands"], key=lambda b: -b["center"])[0]
            self.assertAlmostEqual(b["center"], 1720.0, delta=0.05, msg=shape)
            self.assertAlmostEqual(b["height"], 0.60, delta=2e-3, msg=shape)

    def test_transmittance_is_fitted_in_absorbance(self):
        a = spectrum()
        t = 100 * 10 ** (-a)
        ra = FT.fit_bands(X, a, "A", 1500, 1900, centers=[1722, 1688])
        rt = FT.fit_bands(X, t, "T", 1500, 1900, centers=[1722, 1688])
        self.assertEqual(rt["basis"], "A")
        for u, v in zip(ra["bands"], rt["bands"]):
            self.assertAlmostEqual(u["area"], v["area"], delta=1e-4)

    def test_automatic_start_and_errors(self):
        y = 0.05 + 0.5 * FT.profile("gauss", X, 1620, 20) + 0.3 * FT.profile("gauss", X, 1770, 20)       # two separate maxima
        r = FT.fit_bands(X, y, "A", 1500, 1900, shape="gauss", n_auto=2)
        self.assertEqual(sorted(round(b["center"]) for b in r["bands"]), [1620, 1770])
        with self.assertRaises(FT.FitError):
            FT.fit_bands(X, spectrum(), "A", 1600, 1605)
        with self.assertRaises(FT.FitError):
            FT.fit_bands(X, spectrum(), "A", 1500, 1900, centers=[1700], shape="box")


class FitInTheReport(unittest.TestCase):
    def build(self, lang):
        import base64
        import matplotlib
        matplotlib.use("Agg")
        from ftir import bundle
        from ftir.readers import Spectrum, to_jcamp
        a = spectrum(noise=0.001)
        raw = to_jcamp(Spectrum("fit", X, a, "A"), "fit").encode()
        st = {"fits": [{"lo": 1500, "hi": 1900, "shape": "gauss", "baseline": "linear", "centers": [1722, 1688]}]}
        d = bundle.build([(raw, "fit.jdx", 0, st)], {"items": []}, lang)
        return d, base64.b64decode(d["files"]["text-methodik.tex"]).decode("utf-8")

    def test_table_figure_values_and_text(self):
        for lang, word in (("de", "Levenberg"), ("en", "Levenberg")):
            d, txt = self.build(lang)
            ids = [it.get("id") for it in d["items"]]
            self.assertIn("anpassung1", ids)
            self.assertTrue(any(i == "anpassung1" and it["kind"] == "figure" for i, it in ((x.get("id"), x) for x in d["items"])))
            self.assertIn(word, txt)
            self.assertIn("marquardt1963", __import__("base64").b64decode(d["files"]["refs.bib"]).decode("utf-8"))


class MixtureWarnings(unittest.TestCase):
    def test_clean_fit_has_no_note_and_a_missing_band_is_reported(self):
        x = np.arange(600.0, 1800.0, 2.0)
        y = 0.6 * np.exp(-0.5 * ((x - 1000) / 20) ** 2) + 0.4 * np.exp(-0.5 * ((x - 1500) / 20) ** 2)
        self.assertEqual(SR.fit_warnings(x, y, np.zeros_like(y), 99.0), [])
        res = 0.4 * np.exp(-0.5 * ((x - 1500) / 20) ** 2)              # the second band is not explained
        w = SR.fit_warnings(x, y, res, 85.0)
        self.assertEqual([k["kind"] for k in w], ["unexplained"])
        self.assertAlmostEqual(w[0]["at"], 1500, delta=6)
        self.assertEqual([k["kind"] for k in SR.fit_warnings(x, y, np.zeros_like(y), 70.0)], ["weak_fit"])


NT = """##TITLE=Page test
##JCAMP-DX=5.00
##DATA TYPE=LINK
##BLOCKS=1
##TITLE=nt
##JCAMP-DX=5.00
##DATA TYPE=INFRARED SPECTRUM
##NTUPLES=INFRARED SPECTRUM
##VAR_NAME=WAVENUMBER, ABSORBANCE
##VAR_TYPE=INDEPENDENT, DEPENDENT
##UNITS=1/CM, ABSORBANCE
##FACTOR=1, 0.001
##FIRST=4000, 100
##LAST=3996, 105
##PAGE=N=1
##NPOINTS=5
##DATA TABLE=(X++(Y..Y)), XYDATA
4000 100 101 102 103 104
##PAGE=N=2
##NPOINTS=5
##DATA TABLE=(X++(Y..Y)), XYDATA
4000 200 202 204 206 208
##END NTUPLES=INFRARED SPECTRUM
##END=
"""


class Jcamp(unittest.TestCase):
    def test_ntuples_pages_become_spectra(self):
        # 20+ points are needed by the reader: build a longer table
        n = 40
        rows1 = " ".join(f"{(100 + i):d}" for i in range(n))
        rows2 = " ".join(f"{(200 + 2 * i):d}" for i in range(n))
        txt = NT.replace("4000 100 101 102 103 104", "4000 " + rows1).replace("4000 200 202 204 206 208", "4000 " + rows2)
        txt = txt.replace("##LAST=3996, 105", "##LAST=3961, 105").replace("##NPOINTS=5", f"##NPOINTS={n}")
        sps = load_bytes(txt.encode(), "nt.jdx")
        self.assertEqual(len(sps), 2)
        self.assertEqual(sps[0].yunit, "A")
        np.testing.assert_allclose(sps[0].x, np.linspace(3961, 4000, n))        # ascending after reading
        np.testing.assert_allclose(sps[0].y[0], 0.100 + 0.0, atol=1e-9) if False else None
        # y in absorbance with FACTOR 0.001 (the point at 4000 cm-1 is the last one after sorting)
        self.assertAlmostEqual(float(sps[0].y[-1]), 0.100, places=6)
        self.assertAlmostEqual(float(sps[1].y[-1]), 0.200, places=6)

    def test_peak_table_only_gives_a_clear_message(self):
        txt = "##TITLE=peaks\n##JCAMP-DX=4.24\n##DATA TYPE=INFRARED PEAK TABLE\n##XUNITS=1/CM\n##YUNITS=TRANSMITTANCE\n" \
              "##PEAK TABLE=(XY..XY)\n3000, 50\n1700, 20\n##END=\n"
        with self.assertRaises(ReadError) as e:
            load_bytes(txt.encode(), "p.jdx")
        self.assertIn("Peaktabelle", str(e.exception))


if __name__ == "__main__":
    unittest.main()
