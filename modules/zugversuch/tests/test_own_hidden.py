"""An own material that cannot enter the tensile comparison is listed with the values it lacks, not dropped silently."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python"), str(HERE)]

import labentry as LE                            # noqa: E402
import lablib                                    # noqa: E402


class OwnHidden(unittest.TestCase):
    def setUp(self):
        from flps.ui import server
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.state = server.State(self.tmp, None)
        self.lib = lablib.Library.at(self.state.own.lib.path.parent)

    def put(self, name, **vals):
        v = {k: [{"v": x, "u": u}] for k, (x, u) in vals.items()}
        self.lib.put("material", LE.clean("material", {
            "name": name, "values": v, "source": {"type": "misc", "title": "Datenblatt"}}))
        self.state.rebuild()

    def test_rm_and_rp_only_is_reported_with_what_is_missing(self):
        self.put("Datenblatt-Stahl", Rm=(520, "MPa"), Rp=(380, "MPa"))
        self.assertEqual(self.state.own_rows(), [])
        hid = self.state.own_hidden()
        self.assertEqual([h["name"] for h in hid], ["Datenblatt-Stahl"])
        self.assertEqual(hid[0]["missing"], ["a_pct", "e_gpa"])

    def test_complete_material_is_in_the_comparison_not_in_the_hidden_list(self):
        self.put("Voll-Stahl", Rm=(520, "MPa"), A=(20, "%"), E=(210, "GPa"))
        self.assertEqual(len(self.state.own_rows()), 1)
        self.assertEqual(self.state.own_hidden(), [])

    def test_density_only_material_is_not_a_tensile_candidate(self):
        self.put("Nur Dichte", rho=(7.8, "g/cm^3"))
        self.assertEqual(self.state.own_hidden(), [])


if __name__ == "__main__":
    unittest.main()
