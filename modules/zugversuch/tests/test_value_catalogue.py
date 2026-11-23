"""Every number the graphs can show is also a report value, in a group and, when it is calculated, with its equation.

Synthetic data only: a sawtooth curve of known peaks (force with extension, with and without a cross-section) and the
smooth curve of test_dataset.py.
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT.parents[1] / "sdk" / "python"), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)

import matplotlib  # noqa: E402

matplotlib.use("Agg")

import labdataset as DSET  # noqa: E402
from labbundle import slugify  # noqa: E402

from flps import analyse, bundle, report_values  # noqa: E402
from flps import dataset as ZD  # noqa: E402
from flps.export import charts as C  # noqa: E402
from flps.parser import parse_bytes  # noqa: E402
from test_dataset import A0 as CURVE_A0, L0 as CURVE_L0, V as CURVE_V, curve  # noqa: E402

SOURCE = {"share": "s-5e7a00c1", "title": "Sägezahn", "version": 1, "created": "2026-11-22T10:00:00"}
ONLY_VALUES = {"figures": False, "tables": False, "data": False}

# every key row of the graphs -> the values holding its numbers
ROWS = {"k.max": {"Spannung": ["Rm"], "Kraft": ["Fmax"]}, "k.linear": ["fitk", "fitR2"], "k.n": ["npk"],
        "k.abfall": ["pkdropm", "pkpctm"], "k.delta": ["pkdelta"], "k.dauer": ["pkdurm"], "k.ratio": ["pkratiom"],
        "k.anstieg": ["pkrisem"], "k.arbeit": ["pkWsum"], "k.gl.line": ["pkLa", "pkLb", "pkLR2"],
        "k.gl.exp": ["pkEa", "pkEb", "pkER2"]}


def sawtooth(n_peaks=5, first=100.0, step=8.0, valley=0.6):
    """Force in N with extension in mm, sampled every 0.01 mm: rise to a peak, fall to a valley, and so on."""
    knots, x = [(0.0, 0.0)], 0.0
    for k in range(n_peaks):
        x += 1.0
        peak = first - step * k
        knots.append((x, peak))
        x += 0.2
        knots.append((x, valley * peak if k < n_peaks - 1 else 0.0))
    xs = np.arange(0, round(x / 0.01) + 1) * 0.01
    return xs, np.interp(xs, [q[0] for q in knots], [q[1] for q in knots])


def measure(a0=None, n_peaks=5, name="Saegezahn", first=100.0):
    dl, F = sawtooth(n_peaks, first=first, step=8.0 if n_peaks <= 5 else 40.0 / n_peaks)
    ds = DSET.from_columns(name, [{"key": "dl", "name": "Verlängerung", "unit": "mm", "values": dl},
                                  {"key": "F", "name": "Kraft", "unit": "N", "values": F}])
    geo = {"l0_mm": 10.0, "speed_mm_min": 6.0, **({"a0_mm2": a0} if a0 else {})}
    raw, nm, c = ZD.make_raw(ds, {"load": "F", "ext": "dl"}, geo, {**SOURCE, "title": name})
    cfg = analyse.Config.from_dict({**c, "displacement_source": "probe"})
    return analyse.run(parse_bytes(raw, nm), cfg), raw, nm, cfg


def values_of(results, raws, lang="de"):
    req = {"items": [{"name": n, "config": c.to_dict()} for _r, _x, n, c in raws]}
    out = bundle.build(results, {n: x for _r, x, n, _c in raws}, req, lang=lang, include=ONLY_VALUES)
    return next(i["values"] for i in out["items"] if i["kind"] == "values")


def numbers(text):
    """The numbers printed in a key row, with their decimal places."""
    return [(float(m.replace(",", ".")), len(m.split(",")[1]) if "," in m else 0) for m in re.findall(r"\d+(?:,\d+)?", text)]


class PeakCatalogue(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.force = measure()
        cls.stress = measure(a0=4.0)
        cls.v_force = {v["key"]: v for v in values_of([cls.force[0]], [cls.force])}
        cls.v_stress = {v["key"]: v for v in values_of([cls.stress[0]], [cls.stress])}
        cls.v_en = {v["key"]: v for v in values_of([cls.stress[0]], [cls.stress], "en")}

    def test_every_key_row_is_a_value(self):
        for run, vals in ((self.force, self.v_force), (self.stress, self.v_stress)):
            r = run[0]
            rows = C.curve_stats(r, "de")
            self.assertTrue({"k.abfall", "k.dauer", "k.ratio", "k.anstieg", "k.arbeit", "k.gl.line"} <= set(rows))
            for rid, text in rows.items():
                self.assertIn(rid, ROWS, "a new key row needs a report value")
                keys = ROWS[rid][r.mode] if isinstance(ROWS[rid], dict) else ROWS[rid]
                shown = numbers(text)
                for key in keys:
                    self.assertIn(key, vals)
                    n = abs(vals[key]["num"])
                    self.assertTrue(any(abs(n - x) <= 0.51 * 10 ** -nd for x, nd in shown), f"{rid}: {key} = {n} not in {text!r}")

    def test_values_of_the_peak_chart(self):
        r = self.stress[0]
        pts = r.kv["peaks"]["list"]
        for metric, stem in (("drop_y", "drop"), ("drop_pct", "pct"), ("dauer", "dur"), ("ratio", "ratio"), ("k_N_s", "rise"),
                             ("W_J", "W")):
            v = [e[metric] for e in pts if e.get(metric) is not None]
            self.assertAlmostEqual(self.v_stress[f"pk{stem}m"]["num"], float(np.mean(v)), places=9)
            self.assertAlmostEqual(self.v_stress[f"pk{stem}min"]["num"], min(v), places=9)
            self.assertAlmostEqual(self.v_stress[f"pk{stem}max"]["num"], max(v), places=9)

    def test_mean_percent_decline_from_the_single_peaks(self):
        n = int(self.v_force["npk"]["num"])
        pct = []
        for i in range(1, n + 1):
            F, Fv = self.v_force[f"pk{i}-F"]["num"], self.v_force[f"pk{i}-Fv"]["num"]
            self.assertAlmostEqual((F - Fv) / F * 100.0, self.v_force[f"pk{i}-pct"]["num"], places=9)
            pct.append((F - Fv) / F * 100.0)
        self.assertAlmostEqual(sum(pct) / n, self.v_force["pkpctm"]["num"], places=9)
        self.assertIn(r"\frac{1}{n}\sum_{i=1}^{n}", self.v_force["pkpctm"]["eq"])
        self.assertIn(r"\frac{1}{n-1}\sum_{i=2}^{n}", self.v_force["pkratiom"]["eq"])

    def test_decline_between_two_peaks(self):
        v = self.v_force
        first, last = v["pkFfirst"]["num"], v["pkFlast"]["num"]
        self.assertAlmostEqual(first, 100.0, places=6)
        self.assertAlmostEqual(last, 68.0, places=6)
        self.assertAlmostEqual(v["pkdecl"]["num"], 32.0, places=6)
        self.assertAlmostEqual(v["pk3-decl"]["num"], (v["pk2-F"]["num"] - v["pk3-F"]["num"]) / v["pk2-F"]["num"] * 100, places=9)

    def test_groups_and_equations(self):
        for vals in (self.v_force, self.v_stress, self.v_en):
            for k, v in vals.items():
                self.assertRegex(k, r"^[A-Za-z0-9-]+$")
                self.assertFalse(k.endswith(("-eq", "-eqn")), k)
                self.assertTrue(v.get("group"), f"{k} has no group")
                for field in ("eq", "eqn"):
                    if v.get(field):
                        self.assertNotIn("$", v[field], k)
                        self.assertNotIn("\n", v[field], k)
                        self.assertIsNone(re.search(r"(?<!\\)%", v[field]), k)
        calculated = ["Fmax", "hold", "fitk", "fitR2", "t0", "plateau", "pkdropm", "pkpctm", "pkdurm", "pkratiom",
                      "pkrisem", "pkWsum", "pkdelta", "pkdecl", "pkLa", "pkLR2", "pkEa", "pk1-pct", "pk2-ratio", "pk2-decl"]
        for key in calculated:
            self.assertTrue(self.v_force[key].get("eq"), f"{key} has no equation")
        self.assertTrue(self.v_stress["Rm"]["eqn"])

    def test_stress_values_also_in_force(self):
        v = self.v_stress
        self.assertAlmostEqual(v["pkdropFm"]["num"], v["pkdropm"]["num"] * 4.0, places=6)
        self.assertAlmostEqual(v["fitkN"]["num"], v["fitk"]["num"] * 4.0, places=6)

    def test_labels_in_both_languages(self):
        self.assertTrue(self.v_stress["pkpctm"]["label"].startswith("Mittlerer"))
        self.assertTrue(self.v_en["pkpctm"]["label"].startswith("Mean"))
        self.assertIn("Load peak 2", self.v_en["pk2-F"]["label"])
        self.assertEqual(self.v_en["pk2-F"]["group"], "Load peak 2")

    def test_steps_of_the_siblings(self):
        self.assertEqual(self.v_force["pkpctm"]["needs"], ["lastspitzen"])
        self.assertEqual(self.v_force["pkLau"]["needs"], ["lastspitzen", "ausgleich"])
        self.assertEqual(self.v_force["fitk"]["needs"], ["linear"])
        self.assertEqual(self.v_force["holdlim"]["needs"], ["haltezeit"])

    def test_at_most_30_single_peaks(self):
        run = measure(n_peaks=34)
        self.assertGreater(run[0].kv["peaks"]["n"], report_values.MAX_ITEMS)
        vals = {v["key"] for v in values_of([run[0]], [run])}
        self.assertIn("pk30-F", vals)
        self.assertNotIn("pk31-F", vals)
        self.assertIn("pkFlast", vals)


class SmoothCurve(unittest.TestCase):
    def test_single_peak_has_no_peak_values(self):
        eps, sig = curve()
        ds = DSET.from_columns("Kurve", [{"key": "e", "name": "Dehnung", "unit": "%", "values": eps * 100},
                                         {"key": "s", "name": "Spannung", "unit": "MPa", "values": sig}])
        raw, nm, c = ZD.make_raw(ds, {"load": "s", "ext": "e"}, {"a0_mm2": CURVE_A0, "l0_mm": CURVE_L0, "speed_mm_min": CURVE_V}, SOURCE)
        cfg = analyse.Config.from_dict({**c, "displacement_source": "probe"})
        r = analyse.run(parse_bytes(raw, nm), cfg)
        vals = {v["key"]: v for v in values_of([r], [(r, raw, nm, cfg)])}
        self.assertFalse([k for k in vals if re.match(r"pk\d", k) or k == "pkdropm"])
        self.assertTrue(all(v.get("group") for v in vals.values()))
        self.assertAlmostEqual(vals["fitR2"]["num"], r.kv["fit"]["r2"], places=12)
        self.assertAlmostEqual(vals["plateau"]["num"], r.kv["plateau"]["mittel"], places=9)
        for key in ("yield", "yieldF", "ratio", "drop", "Agt", "Ag", "At", "A", "E", "Rp02"):
            self.assertTrue(vals[key].get("eq"), f"{key} has no equation")
        self.assertAlmostEqual(vals["ratio"]["num"], vals["Rm"]["num"] / vals["yield"]["num"], places=9)


class Series(unittest.TestCase):
    def test_series_values(self):
        a, b = measure(a0=4.0, name="Probe A"), measure(a0=5.0, name="Probe B")
        vals = {v["key"]: v for v in values_of([a[0], b[0]], [a, b])}
        self.assertTrue(all(v.get("group") for v in vals.values()), "every value in a group")
        rm = [a[0].kv["Rm"], b[0].kv["Rm"]]
        self.assertAlmostEqual(vals["serie-Rm-mean"]["num"], float(np.mean(rm)), places=9)
        self.assertAlmostEqual(vals["serie-Rm-vmin"]["num"], min(rm), places=9)
        self.assertAlmostEqual(vals["serie-Rm-vmax"]["num"], max(rm), places=9)
        self.assertAlmostEqual(vals["serie-Rm-s"]["num"], float(np.std(rm, ddof=1)), places=9)
        self.assertIn(r"n-1", vals["serie-Rm-s"]["eq"])
        self.assertTrue(vals["serie-Rm-ci"]["eq"])
        self.assertTrue(any(k.endswith("-plateau") for k in vals))
        self.assertEqual(vals["serie-Rm-vmin"]["needs"], ["serie"])


class ComparisonCatalogue(unittest.TestCase):
    """A comparison bundle offers the whole value list of each measurement, with that measurement's own numbers."""

    @classmethod
    def setUpClass(cls):
        cls.a = measure(a0=4.0, n_peaks=5, name="Probe A", first=100.0)
        cls.b = measure(a0=5.0, n_peaks=4, name="Probe B", first=150.0)
        cls.ka, cls.kb = slugify("Probe A", 20), slugify("Probe B", 20)
        cls.vals = {v["key"]: v for v in values_of([cls.a[0], cls.b[0]], [cls.a, cls.b])}

    def test_each_measurement_has_its_own_numbers(self):
        for run, k in ((self.a, self.ka), (self.b, self.kb)):
            pts = run[0].kv["peaks"]["list"]
            self.assertAlmostEqual(self.vals[f"{k}-pkFfirst"]["num"], pts[0]["F"], places=9)
            self.assertAlmostEqual(self.vals[f"{k}-pk2-F"]["num"], pts[1]["F"], places=9)
            self.assertAlmostEqual(self.vals[f"{k}-pkpctm"]["num"], float(np.mean([e["drop_pct"] for e in pts])), places=9)
            self.assertAlmostEqual(self.vals[f"{k}-pkWsum"]["num"], float(np.sum([e["W_J"] for e in pts])), places=9)
            self.assertIn(report_values._dec(pts[1]["F"], 1, "de"), self.vals[f"{k}-pk2-pct"]["eqn"])
        self.assertNotEqual(self.vals[f"{self.ka}-pkFfirst"]["num"], self.vals[f"{self.kb}-pkFfirst"]["num"])
        self.assertIn(f"{self.ka}-pk5-F", self.vals)
        self.assertNotIn(f"{self.kb}-pk5-F", self.vals)                 # the second measurement has four peaks

    def test_same_as_the_report_of_that_measurement(self):
        for run, k, name in ((self.a, self.ka, "Probe A"), (self.b, self.kb, "Probe B")):
            for v in values_of([run[0]], [run]):
                c = self.vals[f"{k}-{v['key']}"]
                if c["label"].startswith(f"{name}: "):           # not a key the comparison already had
                    self.assertEqual((c["latex"], c["text"], c.get("eq"), c.get("eqn"), c.get("unit")),
                                     (v["latex"], v["text"], v.get("eq"), v.get("eqn"), v.get("unit")), v["key"])
                    self.assertEqual(c.get("num"), v.get("num"), v["key"])
                    self.assertEqual(c["group"], f"{name}: {v['group']}")
                    self.assertNotIn("needs", c)                 # would take general steps out of the methods text

    def test_existing_keys_stay(self):
        run = [self.a, self.b]
        req = {"items": [{"name": n, "config": c.to_dict()} for _r, _x, n, c in run]}
        real = report_values.add_catalogues
        report_values.add_catalogues = lambda *a, **k: None
        try:
            out = bundle.build([x[0] for x in run], {n: x for _r, x, n, _c in run}, req, lang="de", include=ONLY_VALUES)
        finally:
            report_values.add_catalogues = real
        before = next(i["values"] for i in out["items"] if i["kind"] == "values")
        self.assertGreater(len(self.vals), len(before))
        for v in before:
            now = self.vals[v["key"]]
            self.assertEqual((now["label"], now["latex"], now["text"], now["group"]), (v["label"], v["latex"], v["text"], v["group"]))

    def test_no_values_when_left_out(self):
        run = [self.a, self.b]
        req = {"items": [{"name": n, "config": c.to_dict()} for _r, _x, n, c in run]}
        out = bundle.build([x[0] for x in run], {n: x for _r, x, n, _c in run}, req, lang="de",
                           include={**ONLY_VALUES, "values": False, "text": False, "citations": False})
        self.assertFalse([i for i in out["items"] if i["kind"] == "values"])


if __name__ == "__main__":
    unittest.main()
