"""An own library constant with a standard uncertainty `u` counts in the uncertainty of a calculation line."""
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from labcalc import units as LU_  # noqa: E402
from rechner import workspace as W  # noqa: E402


def run(*srcs):
    items = [{"id": f"l{i}", "type": "calc", "src": s} for i, s in enumerate(srcs)]
    env = {"id": "e", "name": "A", "items": items}
    return W.evaluate({"values": [], "envs": [env], "lang": "de"})["envs"]["e"]


class OwnConstantU(unittest.TestCase):
    def tearDown(self):
        LU_.set_custom()

    def test_constant_u_enters_the_budget(self):
        LU_.set_custom(constants=[{"name": "Fallbeschl", "sym": "zqg", "unit": "m/s^2", "value": 9.81, "u": 0.05}])
        o = run("t = 2,0 ± 0,02 s", "s = zqg * t^2 / 2")
        unc = o["lines"]["l1"]["unc"]
        # s = g t^2/2: u_t part = g t u_t = 0.3924; u_g part = t^2/2 u_g = 0.1
        hand = math.hypot(9.81 * 2.0 * 0.02, 2.0 * 0.05)
        self.assertAlmostEqual(unc["u"], hand, delta=hand * 1e-6)
        self.assertEqual({b["name"] for b in unc["budget"]}, {"t", "zqg"})
        self.assertEqual(unc["own_constants"][0]["name"], "zqg")
        self.assertTrue(any("zqg" in t for t in unc["note_texts"]))

    def test_constant_without_u_adds_nothing(self):
        LU_.set_custom(constants=[{"name": "Fallbeschl", "sym": "zqg", "unit": "m/s^2", "value": 9.81}])
        unc = run("t = 2,0 ± 0,02 s", "s = zqg * t^2 / 2")["lines"]["l1"]["unc"]
        self.assertAlmostEqual(unc["u"], 9.81 * 2.0 * 0.02, delta=1e-6)
        self.assertNotIn("own_constants", unc)


if __name__ == "__main__":
    unittest.main()
