"""Own phases and materials from the shared library reach the X-ray tools and the finder, and leave them when deleted."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
from werk import cryst as C                      # noqa: E402
from werk import finder as FI                    # noqa: E402
from werk import server as WS                    # noqa: E402
from werk import tools as T                      # noqa: E402

SOURCE = {"type": "misc", "title": "Test source", "year": "2020"}


class LibraryLink(unittest.TestCase):
    def setUp(self):
        self.env = os.environ.get("FOLIO_SUITE_DIR")
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "suite"
        os.environ["FOLIO_SUITE_DIR"] = str(root)
        self.state = WS.STATE
        WS.STATE = type("S", (), {"out_root": Path(self.tmp.name) / "w"})()
        self.lib = LB.Library.at(root)
        self.phase = self.lib.put("phase", LE.clean("phase", {
            "name": "Own iron", "formula": "Fe", "system": "cubic", "spacegroup": "Im-3m", "values": {"a": {"v": 0.2866}},
            "atoms": "Fe 0 0 0", "source": SOURCE}))
        self.mat = self.lib.put("material", LE.clean("material", {
            "name": "Testlegierung Z9", "family": "", "values": {"E": {"v": 100, "u": "GPa"}, "nu": {"v": 0.3}, "rho": {"v": 3.0}}}))
        WS.sync_library()

    def tearDown(self):
        for t in ("phase", "material"):
            for it in self.lib.items(t):
                self.lib.delete(it["id"])
        WS.sync_library()
        WS.STATE = self.state
        if self.env is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.env
        self.tmp.cleanup()

    def test_own_phase_gives_the_bcc_lines(self):
        ph = T.Ctx({}).phase("own:" + self.phase["id"])
        lines = [round(x["tth"], 1) for x in C.reflections(ph)[:3]]
        self.assertEqual(lines, [44.7, 65.0, 82.3])

    def test_finder_sees_the_material_and_forgets_it(self):
        self.assertIn("Testlegierung Z9", json.dumps(FI._index("de"), ensure_ascii=False, default=str))
        self.lib.delete(self.mat["id"])
        WS.sync_library()
        self.assertNotIn("Testlegierung Z9", json.dumps(FI._index("de"), ensure_ascii=False, default=str))

    def test_deleted_phase_is_gone(self):
        pid = "own:" + self.phase["id"]
        self.lib.delete(self.phase["id"])
        WS.sync_library()
        self.assertNotIn(pid, [p["id"] for p in C.builtin_phases()])


if __name__ == "__main__":
    unittest.main()
