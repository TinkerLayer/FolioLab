"""Sweep fixes: units in multi-image reports, stack frames, Mode of float images, area fraction on binary images, duplicate
keys, pipeline cache, watershed against the reference implementation, robust 16-bit threshold, PNG pHYs, grain size and
phase fractions against hand-computed values."""
from __future__ import annotations

import base64
import io
import math
import struct
import sys
import time
import unittest
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from PIL import Image  # noqa: E402

from mikro import analysis as AN  # noqa: E402
from mikro import bundle, grain as GR, imageio, measure as M, ops, phases as PH, threshold as TH  # noqa: E402
from mikro import watershed as WS  # noqa: E402
from mikro.imageio import Calib, Stack, load_bytes, sample_image  # noqa: E402


def png_bytes(arr, phys=None):
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    data = buf.getvalue()
    if phys is None:
        return data
    x, y, unit = phys
    chunk = b"pHYs" + struct.pack(">IIB", x, y, unit)
    ihdr_end = 8 + 12 + 13
    body = struct.pack(">I", 9) + chunk + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    return data[:ihdr_end] + body + data[ihdr_end:]


def stack_of(arr, name="t.tif", calib=None, kind="gray", bits=8):
    return Stack(name=name, data=np.asarray(arr, np.float32)[None], kind=kind, bitdepth=bits, calib=calib or Calib())


# ---------------------------------------------------------------------------------------------- measure
class Measure(unittest.TestCase):
    def test_mode_of_float_image(self):
        rng = np.random.default_rng(1)
        v = np.concatenate([rng.uniform(0, 1, 5000), np.full(2000, 0.3125) + rng.uniform(-0.001, 0.001, 2000)])
        mode = M._mode(v)
        self.assertAlmostEqual(mode, 0.3125, delta=1 / 256)            # one bin of 256 between min and max
        self.assertNotIn(mode, (0.0, 1.0))                              # before: rounded to 0 or 1

    def test_mode_of_integers_unchanged(self):
        self.assertEqual(M._mode(np.array([5, 7, 7, 7, 9, 1000.0])), 7.0)

    def test_area_fraction_on_binary(self):
        grey = np.full((40, 40), 100.0)
        grey[:10, :] = 200.0                                            # 25 % bright
        st = stack_of(grey)
        state = {"pipeline": [{"op": "threshold", "lo": 150, "hi": 255}],
                 "rois": [{"type": "rect", "x": 0, "y": 0, "w": 40, "h": 20, "name": "oben"}]}
        a = AN.run(st, state)
        self.assertAlmostEqual(a.measurements[0]["AreaFraction"], 50.0)   # 10 of 20 rows
        self.assertAlmostEqual(a.measurements[0]["Mean"], 150.0)          # grey values stay those before the threshold


# ---------------------------------------------------------------------------------------------- imageio
class Files(unittest.TestCase):
    def test_png_phys_scale(self):
        arr = (np.arange(100).reshape(10, 10) * 2).astype(np.uint8)
        # 1 000 000 px/m = 1 um/px (the same as 25400 dpi)
        st = load_bytes(png_bytes(arr, (1_000_000, 1_000_000, 1)), "m.png")
        self.assertTrue(st.calib.calibrated)
        self.assertEqual(st.calib.unit, "µm")
        self.assertAlmostEqual(st.calib.pw, 1.0)
        self.assertEqual(st.info["calib_meta"]["kind"], "png-phys")
        # anisotropic
        st = load_bytes(png_bytes(arr, (500_000, 250_000, 1)), "m.png")
        self.assertAlmostEqual(st.calib.pw, 2.0)
        self.assertAlmostEqual(st.calib.ph, 4.0)

    def test_png_print_resolution_and_aspect_only_are_no_scale(self):
        arr = np.zeros((8, 8), np.uint8)
        self.assertFalse(load_bytes(png_bytes(arr, (2835, 2835, 1)), "p.png").calib.calibrated)    # 72 dpi
        self.assertFalse(load_bytes(png_bytes(arr, (11811, 11811, 1)), "p.png").calib.calibrated)  # 300 dpi
        self.assertFalse(load_bytes(png_bytes(arr, (1, 1, 0)), "p.png").calib.calibrated)          # unit unknown
        self.assertFalse(load_bytes(png_bytes(arr), "p.png").calib.calibrated)

    def test_frames_of_other_size(self):
        frames = [Image.fromarray(np.full((20, 30), i * 10, np.uint8)) for i in range(4)]
        frames[2] = Image.fromarray(np.zeros((10, 10), np.uint8))
        buf = io.BytesIO()
        frames[0].save(buf, format="TIFF", save_all=True, append_images=frames[1:])
        st = load_bytes(buf.getvalue(), "s.tif")
        self.assertEqual(st.slices, 3)
        self.assertEqual(st.info["dropped_frames"], 1)
        # more than half different: refused instead of cut silently
        frames = [Image.fromarray(np.zeros((20, 30), np.uint8))] + [Image.fromarray(np.zeros((10 + i, 10), np.uint8)) for i in range(3)]
        buf = io.BytesIO()
        frames[0].save(buf, format="TIFF", save_all=True, append_images=frames[1:])
        with self.assertRaises(ValueError):
            load_bytes(buf.getvalue(), "s.tif")


# ---------------------------------------------------------------------------------------------- threshold
class Robust(unittest.TestCase):
    def test_hot_pixel_does_not_wreck_16bit_otsu(self):
        rng = np.random.default_rng(5)
        a = np.concatenate([rng.normal(1000, 15, 20000), rng.normal(1100, 15, 20000)]).reshape(200, 200)
        base = TH.auto_range(a.copy(), 16, "otsu", True)["value"]
        self.assertAlmostEqual(base, 1050, delta=15)
        hot = a.copy()
        hot[0, 0] = 65535
        r = TH.auto_range(hot, 16, "otsu", True)
        self.assertAlmostEqual(r["value"], 1050, delta=15)              # without the guard: about 1361
        self.assertTrue(r.get("range_trimmed"))
        self.assertEqual(r["hi"], 65535.0)                              # the hot pixel still belongs to the range

    def test_normal_image_is_untouched(self):
        rng = np.random.default_rng(6)
        a = rng.uniform(0, 60000, (100, 100))
        h, lo, bw = TH.histogram(a, 16)
        self.assertAlmostEqual(lo, a.min())
        self.assertAlmostEqual(bw, (a.max() - a.min()) / 256)
        self.assertNotIn("range_trimmed", TH.auto_range(a, 16, "otsu", True))


# ---------------------------------------------------------------------------------------------- watershed, cache
def _blobs(shape, n, rmin, rmax, seed):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    m = np.zeros(shape, bool)
    for _ in range(n):
        cy, cx, r = rng.uniform(0, shape[0]), rng.uniform(0, shape[1]), rng.uniform(rmin, rmax)
        m |= (yy - cy) ** 2 + (xx - cx) ** 2 <= r * r
    return m


class WatershedFast(unittest.TestCase):
    def test_identical_to_reference(self):
        import _ws_reference as R
        for seed, h in ((1, 1.0), (2, 0.5), (3, 2.0), (4, 1.0)):
            m = _blobs((70, 80), 10, 3, 14, seed)
            if seed == 4:
                m ^= np.random.default_rng(9).random(m.shape) < 0.03      # rough edges
            a, ia = WS.watershed(m, h)
            b, ib = R.watershed(m, h)
            self.assertTrue(np.array_equal(a, b), f"seed {seed}")
            self.assertEqual(ia, ib)

    def test_dense_network_is_fast(self):
        m = _blobs((700, 700), 150, 10, 40, 11)
        t = time.time()
        out, info = WS.watershed(m)
        self.assertLess(time.time() - t, 20.0)                            # the reference needs about 10 s here, 1000x1000 minutes
        self.assertGreater(info["markers"], 20)


class Cache(unittest.TestCase):
    def test_pipeline_runs_once(self):
        grey = np.random.default_rng(2).uniform(0, 255, (60, 60))
        st = stack_of(grey)
        pipe = [{"op": "gauss", "sigma": 2}, {"op": "threshold", "method": "otsu", "dark": True}]
        calls = []
        orig = ops.apply
        ops.apply = lambda *a, **k: (calls.append(1), orig(*a, **k))[1]
        try:
            AN.run(st, {"pipeline": pipe}, "de")
            AN.run(st, {"pipeline": pipe, "rois": [{"type": "rect", "x": 0, "y": 0, "w": 10, "h": 10}]}, "de")
            AN.run(st, {"pipeline": pipe, "particles": {"size_min": 1}}, "de")
            self.assertEqual(len(calls), 1)
            AN.run(st, {"pipeline": pipe + [{"op": "fill"}]}, "de")
            self.assertEqual(len(calls), 2)
        finally:
            ops.apply = orig
            AN.cache_drop(st)


# ---------------------------------------------------------------------------------------------- reports
class MultiReport(unittest.TestCase):
    def setUp(self):
        self.raw, self.name = sample_image()
        self.st = load_bytes(self.raw, self.name)
        self.pipe = [{"op": "gauss", "sigma": 1.5}, {"op": "threshold", "method": "otsu", "dark": True}]

    def _values(self, d):
        return {v["key"]: v["latex"] for it in d["items"] if it["kind"] == "values" for v in it["values"]}

    def test_units_are_converted_not_mixed(self):
        s1 = {"pipeline": self.pipe, "particles": {"size_min": 2}, "calib": {"pw": 0.5, "ph": 0.5, "unit": "µm"}}
        s2 = {"pipeline": self.pipe, "particles": {"size_min": 2}, "calib": {"pw": 500, "ph": 500, "unit": "nm"}}
        d = bundle.build([(self.st, self.raw, s1), (self.st, self.raw, s2)], {"items": [{"name": self.name}] * 2}, "de")
        vals = self._values(d)
        d50 = [v for k, v in vals.items() if k.endswith("D50")]
        self.assertEqual(len(d50), 2)
        self.assertEqual(d50[0], d50[1])                                  # same content, same value in the reference unit (um)
        self.assertNotIn("10045", "".join(d50))
        tex = " ".join(base64.b64decode(v).decode() for k, v in d["files"].items() if k.startswith("methods/"))
        self.assertIn("umgerechnet", tex)                                 # the methods text says so
        self.assertTrue(any("umgerechnet" in str(it.get("notes") or "") for it in d["items"] if it["kind"] == "table"))

    def test_scale_missing_on_one_image_is_refused(self):
        s1 = {"pipeline": self.pipe, "particles": {"size_min": 2}, "calib": {"pw": 0.5, "ph": 0.5, "unit": "µm"}}
        s2 = {"pipeline": self.pipe, "particles": {"size_min": 2}, "calib": {"pw": 1, "ph": 1, "unit": "px"}}
        with self.assertRaises(ValueError):
            bundle.build([(self.st, self.raw, s1), (self.st, self.raw, s2)], {"items": [{"name": self.name}] * 2}, "en")

    def test_same_file_name_keeps_keys_and_sources_unique(self):
        s = {"pipeline": self.pipe, "particles": {"size_min": 2}}
        d = bundle.build([(self.st, self.raw, s), (self.st, self.raw, dict(s))], {"items": [{"name": self.name}] * 2}, "de")
        keys = [k for k in self._values(d)]
        self.assertEqual(len(keys), len(set(keys)))
        names = [it["name"] for it in d["source"]["request"]["items"]]
        self.assertEqual(len(set(names)), 2)

    def test_scale_provenance_in_methods(self):
        s = {"pipeline": self.pipe, "particles": {"size_min": 2}}
        d = bundle.build([(self.st, self.raw, s)], {"items": [{"name": self.name}]}, "en")
        text = " ".join(base64.b64decode(v).decode() for k, v in d["files"].items() if k.startswith("methods/"))
        self.assertIn("taken from the TIFF file", text)
        s["calib"] = {"pw": 0.4, "ph": 0.4, "unit": "µm"}
        s["scale_origin"] = {"from": "Linie 100 px = 40 µm", "src": {"mode": "line", "L": 40, "N": 100}}
        d = bundle.build([(self.st, self.raw, s)], {"items": [{"name": self.name}]}, "en")
        text = " ".join(base64.b64decode(v).decode() for k, v in d["files"].items() if k.startswith("methods/"))
        self.assertIn("a distance of 100,0".replace(",", "."), text)

    def test_area_fraction_in_report(self):
        s = {"pipeline": self.pipe, "particles": {"size_min": 2},
             "rois": [{"type": "rect", "x": 50, "y": 60, "w": 200, "h": 150, "name": "A"}]}
        d = bundle.build([(self.st, self.raw, s)], {"items": [{"name": self.name}]}, "de")
        self.assertIn("roi1AreaFrac", self._values(d))


# ---------------------------------------------------------------------------------------------- grain size
def lattice(n=10, pitch=20, boundary_value=True):
    """n x n square grains of pitch-1 pixels, boundaries one pixel wide on the right and bottom side of each grain.
    True = boundary."""
    size = n * pitch
    b = np.zeros((size, size), bool)
    b[:, pitch - 1::pitch] = True
    b[pitch - 1::pitch, :] = True
    return b if boundary_value else ~b


class Grain(unittest.TestCase):
    pw = 0.5

    def test_intercept_square_lattice(self):
        calib = Calib(self.pw, self.pw, "µm")
        r = GR.analyze(lattice(), calib, {"method": "intercept", "pattern": "grid", "boundary": "fg", "n_lines": 5})
        it = r["intercept"]
        # a line inside a grain row crosses the 10 vertical boundary lines (x = 19, 39, ..., 199) once each; lines that lie on
        # a boundary row are not used (rows 10, 50, 90, ...: no boundary row)
        self.assertEqual(it["P"], 10 * 10)                               # 10 lines (5 h, 5 v) with 10 crossings each
        self.assertAlmostEqual(it["L"], 10 * 200 * self.pw)
        self.assertAlmostEqual(it["lbar"], 10.0)                         # 20 px * 0.5 um
        self.assertAlmostEqual(it["lbar_mm"], 0.010)
        # G = -6.6457 * lg(0.010) - 3.298 = 13.2914 - 3.298
        self.assertAlmostEqual(it["G"], 9.9934, places=4)

    def test_planimetric_square_lattice_and_inverted_image(self):
        calib = Calib(self.pw, self.pw, "µm")
        for boundary_fg, img in ((True, lattice()), (False, lattice(boundary_value=False))):
            r = GR.analyze(img, calib, {"method": "planimetric", "boundary": "fg" if boundary_fg else "bg", "min_px": 4})
            p = r["planimetric"]
            # 100 grains of 19 x 19 px; those in the top row or left column touch the frame (19), the others lie inside (81):
            # the bottom row and right column end one pixel before the frame edge
            self.assertEqual((p["N_in"], p["N_int"]), (81, 19))
            self.assertAlmostEqual(p["N"], 90.5)
            self.assertAlmostEqual(p["A"], 200 * 200 * 0.25)              # um^2
            self.assertAlmostEqual(p["NA_mm2"], 90.5 / 0.01)              # 0.01 mm^2 frame
            # G = 3.321928 * lg(9050) - 2.954 = 3.321928 * 3.956649 - 2.954
            self.assertAlmostEqual(p["G"], 10.1897, places=3)

    def test_circle_runs_cyclic(self):
        v = np.array([1, 1, 0, 0, 1, 0, 1, 1], bool)
        self.assertEqual(GR._runs(v), 3)
        self.assertEqual(GR._runs(v, cyclic=True), 2)                    # the first and last run join around the circle
        self.assertEqual(GR._runs(np.ones(5, bool), cyclic=True), 1)
        self.assertEqual(GR._runs(np.zeros(5, bool)), 0)

    def test_circles_on_concentric_rings(self):
        n = 201
        yy, xx = np.mgrid[:n, :n]
        rr = np.hypot(yy - n // 2, xx - n // 2)
        rmax = 0.5 * n - 1.0
        ring = np.abs(rr - rmax * 2 / 3) < 1.3                           # boundary ring on the middle one of three test circles
        r = GR.analyze(ring, Calib(1.0, 1.0, "µm"), {"method": "intercept", "pattern": "circles", "circles": 3, "boundary": "fg"})
        # the middle circle lies completely on the boundary: one closed run; the other two do not touch it
        self.assertEqual([x["P"] for x in r["intercept"]["lines"]], [0, 1, 0])
        self.assertAlmostEqual(r["intercept"]["lines"][1]["length"], 2 * math.pi * rmax * 2 / 3, delta=0.01)
    def test_uncalibrated_gives_pixels_and_no_G(self):
        r = GR.analyze(lattice(), Calib(), {"method": "both"})
        self.assertEqual(r["unit"], "px")
        self.assertIsNone(r["intercept"]["G"])
        self.assertIsNone(r["planimetric"]["G"])
        self.assertAlmostEqual(r["intercept"]["lbar"], 20.0)

    def test_series_confidence_interval(self):
        res = [{"intercept": {"G": g}} for g in (9.0, 10.0, 11.0)]
        s = GR.series(res)["intercept"]
        self.assertAlmostEqual(s["G_mean"], 10.0)
        self.assertAlmostEqual(s["G_sd"], 1.0)
        self.assertAlmostEqual(s["G_ci95"], 4.302653 / math.sqrt(3), places=4)   # t(0.975, 2) = 4.302653 from tables

    def test_series_table_for_several_fields(self):
        raw, name = sample_image()
        st = load_bytes(raw, name)
        pipe = [{"op": "gauss", "sigma": 1.5}, {"op": "threshold", "method": "otsu", "dark": True}]
        s1 = {"pipeline": pipe, "grain": {"method": "both", "n_lines": 4}, "phases": {"classes": [{"name": "hell", "lo": 2500, "hi": 65535}]}}
        s2 = {"pipeline": pipe, "grain": {"method": "both", "n_lines": 6}, "phases": {"classes": [{"name": "hell", "lo": 2500, "hi": 65535}]}}
        s3 = {"pipeline": pipe, "grain": {"method": "both", "n_lines": 8}, "phases": {"classes": [{"name": "hell", "lo": 2500, "hi": 65535}]}}
        d = bundle.build([(st, raw, s1), (st, raw, s2), (st, raw, s3)], {"items": [{"name": name}] * 3}, "de")
        ids = {it.get("id") for it in d["items"]}
        self.assertIn("korngroesse-serie", ids)
        self.assertIn("phasen-serie", ids)
        tex = base64.b64decode(d["files"]["korngroesse-serie.tex"]).decode()
        self.assertIn("95", tex)

    def test_grain_in_bundle_and_needs_binary(self):
        raw, name = sample_image()
        st = load_bytes(raw, name)
        with self.assertRaises(ops.OpError):
            AN.run(st, {"grain": {"method": "both"}})
        pipe = [{"op": "gauss", "sigma": 1.5}, {"op": "threshold", "method": "otsu", "dark": True}]
        a = AN.run(st, {"pipeline": pipe, "grain": {"method": "both", "boundary": "fg", "n_lines": 4}})
        self.assertIsNotNone(a.grain["intercept"]["G"])
        d = bundle.build([(st, raw, {"pipeline": pipe, "grain": {"method": "both", "n_lines": 4}})], {"items": [{"name": name}]}, "de")
        vals = {v["key"]: v["latex"] for it in d["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertIn("grainG", vals)
        self.assertIn("grainLbar", vals)
        bib = base64.b64decode(d["files"]["refs.bib"]).decode()
        self.assertIn("astm-e112", bib)
        self.assertIn("nicht am Original", bib)                          # unchecked mark of the source record


# ---------------------------------------------------------------------------------------------- phases
class Phases(unittest.TestCase):
    def img(self):
        g = np.full((100, 100), 50.0)
        g[:, 50:] = 200.0
        g[:, 90:] = 130.0                                                # 10 % in between
        return g

    def test_fractions_sum_to_100(self):
        r = PH.analyze(self.img(), {"classes": [{"name": "dunkel", "lo": 0, "hi": 100}, {"name": "hell", "lo": 150, "hi": 255}]})
        f = [x["fraction"] for x in r["rows"]]
        self.assertAlmostEqual(f[0], 50.0)
        self.assertAlmostEqual(f[1], 40.0)
        self.assertAlmostEqual(r["rest"]["fraction"], 10.0)
        self.assertAlmostEqual(sum(f) + r["rest"]["fraction"], 100.0)

    def test_first_phase_wins_on_overlap(self):
        r = PH.analyze(self.img(), {"classes": [{"lo": 0, "hi": 255}, {"lo": 100, "hi": 255}]})
        self.assertAlmostEqual(r["rows"][0]["fraction"], 100.0)
        self.assertAlmostEqual(r["rows"][1]["fraction"], 0.0)

    def test_point_count(self):
        s = {"classes": [{"name": "dunkel", "lo": 0, "hi": 100}, {"name": "hell", "lo": 150, "hi": 255}],
             "grid": {"rows": 10, "cols": 10}}
        r = PH.analyze(self.img(), s)
        self.assertEqual(r["grid_points"], 100)
        # cell centres at x = 5, 15, ..., 95: columns 0-4 dark (50 points), 5-8 bright (40), column 9 (x = 95) in between
        self.assertEqual([x["points"]["count"] for x in r["rows"]], [50, 40])
        self.assertEqual(r["rest"]["points"]["count"], 10)
        self.assertAlmostEqual(r["rows"][0]["points"]["se"], math.sqrt(0.5 * 0.5 / 100) * 100)   # binomial, in per cent

    def test_selection_limits_points_and_pixels(self):
        s = {"classes": [{"lo": 0, "hi": 100}], "grid": {"rows": 4, "cols": 4}}
        r = PH.analyze(self.img(), s, {"type": "rect", "x": 0, "y": 0, "w": 50, "h": 100})
        self.assertAlmostEqual(r["rows"][0]["fraction"], 100.0)
        self.assertEqual(r["grid_points"], 16)

    def test_series_interval(self):
        res = [PH.analyze(np.full((10, 10), v), {"classes": [{"name": "p", "lo": 0, "hi": 100}]}) for v in (50, 50, 50)]
        res[1] = PH.analyze(np.where(np.arange(100).reshape(10, 10) < 40, 50.0, 500.0), {"classes": [{"name": "p", "lo": 0, "hi": 100}]})
        res[2] = PH.analyze(np.where(np.arange(100).reshape(10, 10) < 60, 50.0, 500.0), {"classes": [{"name": "p", "lo": 0, "hi": 100}]})
        s = PH.series(res)["rows"][0]                                    # fractions 100, 40, 60
        self.assertAlmostEqual(s["mean"], 200 / 3)
        sd = float(np.std([100, 40, 60], ddof=1))
        self.assertAlmostEqual(s["sd"], sd)
        self.assertAlmostEqual(s["ci95"], 4.302653 * sd / math.sqrt(3), places=4)

    def test_phases_in_bundle(self):
        raw, name = sample_image()
        st = load_bytes(raw, name)
        state = {"phases": {"classes": [{"name": "Partikel", "lo": 2500, "hi": 65535}, {"name": "Matrix", "lo": 0, "hi": 2499}],
                            "grid": {"rows": 20, "cols": 20}}}
        d = bundle.build([(st, raw, state)], {"items": [{"name": name}]}, "en")
        vals = {v["key"]: v["latex"] for it in d["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertIn("phase1Frac", vals)
        self.assertIn("phase2Frac", vals)
        self.assertIn("phase1Points", vals)
        ids = {it.get("id") for it in d["items"]}
        self.assertIn("phasen", ids)


if __name__ == "__main__":
    unittest.main()
