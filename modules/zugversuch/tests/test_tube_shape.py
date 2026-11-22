"""An own tube shape fills D and t in the tensile test; A0 then follows from them and equals the stored cross-section."""
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
from flps import analyse as AN                   # noqa: E402


class OwnTube(unittest.TestCase):
    def test_area_from_the_picked_shape(self):
        sh = LE.specimen_shape(LE.clean("specimen", {"name": "Rohr 20x2", "shape": "tube", "standard": "House",
                                                       "values": {"d0": [{"v": 20, "u": "mm"}], "t0": [{"v": 2, "u": "mm"}]}}))
        cfg = AN.Config(section=sh["section"], outer_d_mm=sh["d"], wall_mm=sh["wall"])
        self.assertAlmostEqual(cfg.area(), 36 * math.pi, places=9)          # pi * 2 * (20 - 2)
        self.assertAlmostEqual(cfg.area(), sh["S0"], places=9)


if __name__ == "__main__":
    unittest.main()
