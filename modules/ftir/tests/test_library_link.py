"""Own IR bands from the shared library take part in the band assignment and leave it again when deleted."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
from ftir import groups as GR                    # noqa: E402
from ftir import server as FS                    # noqa: E402


class LibraryLink(unittest.TestCase):
    def setUp(self):
        self.env = os.environ.get("FOLIO_SUITE_DIR")
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "suite"
        os.environ["FOLIO_SUITE_DIR"] = str(root)
        self.state = FS.STATE
        FS.STATE = type("S", (), {"out_root": Path(self.tmp.name) / "ftir"})()
        self.lib = LB.Library.at(root)
        self.item = self.lib.put("irband", LE.clean("irband", {
            "name": "Own band", "assignment": "v(X=Y) own", "group": "Test", "intensity": "s", "values": {"nu": {"v": 2111}},
            "source": {"type": "misc", "title": "Test source", "year": "2020"}}))
        FS.sync_library()

    def tearDown(self):
        for it in self.lib.items("irband"):
            self.lib.delete(it["id"])
        FS.sync_library()
        FS.STATE = self.state
        if self.env is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.env
        self.tmp.cleanup()

    def test_own_band_is_assigned(self):
        self.assertIn("v(X=Y) own", str(GR.assign(2111.0, "s", "de", n=2)))

    def test_deleted_band_is_gone(self):
        self.lib.delete(self.item["id"])
        FS.sync_library()
        self.assertNotIn("v(X=Y) own", str(GR.assign(2111.0, "s", "de", n=2)))


if __name__ == "__main__":
    unittest.main()
