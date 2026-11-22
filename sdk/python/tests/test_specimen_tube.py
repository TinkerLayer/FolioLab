"""Tube cross-section of an own specimen shape: S0 = pi t0 (d0 - t0), never pi/4 d0^2. Hand values: d0 = 20 mm, t0 = 2 mm
gives pi * 2 * 18 = 36 pi = 113.0973 mm^2 (the same as pi/4 (400 - 256)); a 10 mm solid round gives 25 pi = 78.5398."""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labassist as A                              # noqa: E402
import labentry as LE                              # noqa: E402

TUBE = 36 * math.pi


class TubeArea(unittest.TestCase):
    def test_derived_from_d0_and_wall(self):
        r = A.assist("specimen", {"d0": 20, "t0": 2}, {"shape": "tube"})
        self.assertAlmostEqual(r["derived"]["S0"]["v"], TUBE, places=9)
        self.assertAlmostEqual(r["derived"]["S0"]["v"], 113.0973355, places=6)
        self.assertIn("t₀", r["derived"]["S0"]["formula"])
        self.assertAlmostEqual(r["derived"]["L0_prop"]["v"], 5.65 * math.sqrt(TUBE), places=9)

    def test_wall_decides_even_without_the_shape_text(self):
        self.assertAlmostEqual(A.assist("specimen", {"d0": 20, "t0": 2})["derived"]["S0"]["v"], TUBE, places=9)

    def test_solid_round_is_unchanged(self):
        self.assertAlmostEqual(A.assist("specimen", {"d0": 10}, {"shape": "round"})["derived"]["S0"]["v"], 25 * math.pi, places=9)

    def test_tube_without_wall_has_no_derived_area(self):
        self.assertNotIn("S0", A.assist("specimen", {"d0": 20}, {"shape": "tube"})["derived"])

    def test_correct_entered_area_is_not_a_conflict(self):
        r = A.assist("specimen", {"d0": 20, "t0": 2, "S0": TUBE}, {"shape": "tube"})
        self.assertEqual(r["conflicts"], [])

    def test_the_old_wrong_number_is_a_conflict(self):
        r = A.assist("specimen", {"d0": 20, "t0": 2, "S0": 100 * math.pi}, {"shape": "tube"})
        self.assertEqual(len(r["conflicts"]), 1)
        self.assertAlmostEqual(r["conflicts"][0]["calculated"], TUBE, places=9)

    def test_wall_larger_than_radius_is_refused(self):
        self.assertIn("t0", A.assist("specimen", {"d0": 20, "t0": 11})["errors"])
        self.assertNotIn("t0", A.assist("specimen", {"d0": 20, "t0": 10})["errors"])     # t = D/2: a solid bar, S0 = pi/4 D^2
        self.assertAlmostEqual(A.assist("specimen", {"d0": 20, "t0": 10})["derived"]["S0"]["v"], 100 * math.pi, places=9)


class TubeEntries(unittest.TestCase):
    def entry(self, **extra):
        vals = {"d0": [{"v": 20, "u": "mm"}], "t0": [{"v": 2, "u": "mm"}]}
        vals.update(extra)
        return LE.clean("specimen", {"name": "Rohr 20x2", "shape": "tube", "standard": "House", "values": vals})

    def test_saved_entry_carries_the_right_area(self):
        self.assertAlmostEqual(self.entry()["derived"]["S0"]["v"], TUBE, places=9)

    def test_shape_for_the_tensile_test(self):
        s = LE.specimen_shape(self.entry())
        self.assertEqual((s["section"], s["d"], s["wall"]), ("rohr", 20.0, 2.0))
        self.assertAlmostEqual(s["S0"], TUBE, places=9)

    def test_entered_wrong_area_never_disagrees_with_d_and_t(self):
        s = LE.specimen_shape(self.entry(S0=[{"v": 314.159, "u": "mm^2"}]))
        self.assertAlmostEqual(s["S0"], TUBE, places=9)

    def test_tube_with_only_a_cross_section_keeps_it(self):
        s = LE.specimen_shape(LE.clean("specimen", {"name": "Rohr S", "shape": "tube", "standard": "House",
                                                      "values": {"d0": [{"v": 20, "u": "mm"}], "S0": [{"v": 90, "u": "mm^2"}]}}))
        self.assertEqual((s["d"], s["wall"], s["S0"]), (20.0, None, 90.0))

    def test_entry_saved_with_the_old_number_is_corrected_when_read(self):
        old = {**self.entry(), "ltype": "specimen"}
        old["derived"] = {"S0": {"v": math.pi / 4 * 400, "unit": "mm^2", "formula": "S₀ = π/4·d₀²", "from": ["d0"], "ref": None}}
        old["conflicts"] = [{"key": "S0"}]
        shown = LE.for_form(old)
        self.assertAlmostEqual(shown["derived"]["S0"]["v"], TUBE, places=9)
        self.assertNotIn("conflicts", shown)
        self.assertAlmostEqual(old["derived"]["S0"]["v"], 100 * math.pi, places=9)          # the input is not touched

    def test_stored_wrong_entered_area_is_flagged_when_read(self):
        shown = LE.for_form({**self.entry(S0=[{"v": 314.159, "u": "mm^2"}]), "ltype": "specimen"})
        self.assertEqual(len(shown["conflicts"]), 1)


if __name__ == "__main__":
    unittest.main()
