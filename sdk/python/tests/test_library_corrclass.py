"""Own corrosion classes as library entries (ticket EC-13): checked on save, converted to SCE, ranked by `identify`.

Synthetic windows only; the numbers are made up for the test and are not material data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labentry as LE  # noqa: E402
import lablib as LB  # noqa: E402
from labcalc import polarisation as PZ  # noqa: E402

SRC = {"type": "article", "authors": "Muster, A.", "year": "2020", "title": "Testfenster", "container": "J. Test"}


def entry(**kw):
    base = {"name": "Testlegierung", "metal": "Fe", "ref": "sce", "electrolyte": "chloride", "passive": "yes",
            "transients": "typical", "source": SRC,
            "values": {"Ecorr_lo": {"v": -0.30}, "Ecorr_hi": {"v": -0.20}, "ipass_lo": {"v": 0.5}, "ipass_hi": {"v": 5},
                       "Eb_lo": {"v": 0.20}, "Eb_hi": {"v": 0.40}, "icorr_lo": {"v": 0.01}, "icorr_hi": {"v": 0.5}}}
    base.update(kw)
    return base


class CorrClassEntry(unittest.TestCase):
    def test_type_is_known_to_the_library(self):
        self.assertIn("corrclass", LB.TYPES)
        a = {**LE.clean("corrclass", entry()), "ltype": "corrclass"}
        b = {**LE.clean("corrclass", entry(electrolyte="chloride")), "ltype": "corrclass"}
        self.assertEqual(LB.match_keys(a), LB.match_keys(b))

    def test_clean_keeps_the_windows_and_refuses_bad_ones(self):
        it = LE.clean("corrclass", entry())
        self.assertEqual(it["values"]["Eb_hi"][0]["v"], 0.40)
        with self.assertRaises(LE.EntryError):                       # no source
            LE.clean("corrclass", entry(source=None))
        with self.assertRaises(LE.EntryError):                       # from > to
            LE.clean("corrclass", entry(values={"Ecorr_lo": {"v": -0.1}, "Ecorr_hi": {"v": -0.2}}))
        with self.assertRaises(LE.EntryError):                       # only one end of a window
            LE.clean("corrclass", entry(values={"Ecorr_lo": {"v": -0.1}}))
        with self.assertRaises(LE.EntryError):
            LE.clean("corrclass", entry(passive="maybe"))
        with self.assertRaises(LE.EntryError):
            LE.clean("corrclass", entry(ref="nope"))

    def test_units_and_scale_are_converted(self):
        it = {**LE.clean("corrclass", entry(ref="agcl_sat", values={
            "Ecorr_lo": {"v": -300, "u": "mV"}, "Ecorr_hi": {"v": -200, "u": "mV"},
            "icorr_lo": {"v": 0.001, "u": "mA/cm^2"}, "icorr_hi": {"v": 0.01, "u": "mA/cm^2"}})), "id": "c1"}
        el, block = LE.corrclass_block(it)
        shift = float(PZ.to_sce(0.0, "agcl_sat"))
        self.assertEqual(el, "chloride")
        self.assertAlmostEqual(block["Ecorr"][0], -0.300 + shift, places=9)
        self.assertAlmostEqual(block["icorr"][1], 10.0, places=9)        # µA/cm²
        self.assertIsNone(block["Eb"])

    def test_rows_merge_by_name_and_skip_damaged(self):
        good = {**LE.clean("corrclass", entry()), "id": "a1"}
        twin = {**LE.clean("corrclass", entry(metal="Ni")), "id": "a2"}      # same name and electrolyte: first wins
        bad = {"id": "b1", "name": "Kaputt", "source": SRC, "values": {"Ecorr_lo": [{"v": 1}]}}
        none = {**LE.clean("corrclass", entry(name="Ohne Durchbruch", passive="no", breakdown="none", values={
            "Ecorr_lo": {"v": -0.7}, "Ecorr_hi": {"v": -0.5}})), "id": "n1"}
        rows = LE.corrclass_rows([good, twin, bad, none])
        self.assertEqual([r["de"] for r in rows], ["Testlegierung", "Ohne Durchbruch"])
        self.assertEqual(rows[0]["metal"], "Fe")
        self.assertIn("Testfenster", rows[0]["source"])
        self.assertEqual(rows[1]["chloride"]["Eb"], "none")

    def test_library_class_is_ranked_and_flagged(self):
        PZ.set_library_classes(LE.corrclass_rows([{**LE.clean("corrclass", entry()), "id": "a1"}]))
        try:
            own = PZ.library_classes()
            obs = {"Ecorr": -0.25, "passive": True, "ipass": 2.0, "Eb": 0.30, "transients": 3, "icorr": 0.1}
            ide = PZ.identify(obs, "chloride", "sce", 0.8, None, own)
            mine = [c for c in ide["candidates"] if c.get("user")]
            self.assertEqual(len(mine), 1)
            self.assertEqual(mine[0]["id"], "user_lib_a1")
            self.assertIn("Testfenster", mine[0]["source"])
            self.assertEqual(mine[0]["score"], 1.0)                            # every window met
            self.assertTrue(all(v in ("ok", "na") for v in mine[0]["verdicts"].values()), mine[0]["verdicts"])
        finally:
            PZ.set_library_classes([])
        self.assertEqual(PZ.library_classes(), [])


if __name__ == "__main__":
    unittest.main()
