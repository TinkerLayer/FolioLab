"""The page-facing meta carries the library sync status (None when fine, else the entries the modules cannot use)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import lablib                                    # noqa: E402
from labcalc import units as U                   # noqa: E402
from labproject import suite_root                # noqa: E402
from labproject import ModuleEnvs
from rechner import server as S


class LibrarySyncInMeta(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = os.environ.pop("FOLIO_SUITE_DIR", None)
        if self.env:
            self.addCleanup(os.environ.__setitem__, "FOLIO_SUITE_DIR", self.env)
        self.addCleanup(U.set_custom)
        self.addCleanup(setattr, lablib, "_synced", (None, object()))
        self.out = Path(self.tmp.name)
        self.lib = lablib.Library.at(suite_root(self.out))
        old = S.ENVS
        S.ENVS = ModuleEnvs(self.out, "rechner")
        self.addCleanup(setattr, S, "ENVS", old)
        self.meta = lambda: {"library_sync": S.library_sync()}

    def test_none_when_fine_and_structured_when_not(self):
        self.assertIsNone(self.meta()["library_sync"])
        self.lib.put("unit", {"name": "zz", "symbol": "zz", "base": "nonsense", "values": {"factor": [{"v": 2}]}})
        s = self.meta()["library_sync"]
        self.assertEqual([i["name"] for i in s["items"]], ["zz"])
        self.assertEqual(s["items"][0]["en"], "base unit unknown")
        self.assertIn("not fully loaded", s["en"])
        self.assertIn("zz", s["de"])


if __name__ == "__main__":
    unittest.main()