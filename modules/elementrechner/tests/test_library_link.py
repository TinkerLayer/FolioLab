"""Substances from the shared library appear in the Elementrechner, and its form never loses their extra fields."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
from elementrechner import server as ER          # noqa: E402
from labcalc import substances as S              # noqa: E402


class LibraryLink(unittest.TestCase):
    def setUp(self):
        self.env = os.environ.get("FOLIO_SUITE_DIR")
        self.tmp = tempfile.TemporaryDirectory()
        self.old = ER.STATE
        os.environ["FOLIO_SUITE_DIR"] = str(Path(self.tmp.name) / "suite")
        self.lib = LB.Library.at(Path(self.tmp.name) / "suite")
        ER.STATE = ER.State(Path(self.tmp.name) / "er")
        self.item = self.lib.put("substance", LE.clean("substance", {
            "name": "Testol", "formula": "C2H6O", "description": "kept", "links": [{"label": "x", "url": "https://example.org"}],
            "values": {"density": {"v": "789", "u": "kg/m^3"}, "Ka": {"v": "1e-5"}}}))
        ER.STATE.refresh()

    def tearDown(self):
        for it in self.lib.items("substance"):
            self.lib.delete(it["id"])
        ER.STATE.refresh()
        ER.STATE = self.old
        if self.env is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.env
        self.tmp.cleanup()

    def test_the_substance_is_found_with_converted_values(self):
        key = S.resolve("Testol")
        rec = S.molecules()[key]
        self.assertAlmostEqual(rec["values"]["density"][0]["v"], 0.789, places=6)

    def test_pka_is_derived_from_ka(self):
        self.assertAlmostEqual(S.pka("Testol")["value"], 5.0, places=6)

    def test_saving_from_the_module_form_keeps_library_fields(self):
        old = ER.STATE.own.items()[0]
        form = ER.own_clean({**old, "note": "new", "values": {k: v for k, v in old["values"].items() if k in ER.VALUE_KEYS}})
        saved = ER.own_put(form)
        self.assertIn("Ka", saved["values"])
        self.assertTrue(saved.get("links"))
        self.assertEqual(saved["description"], "new")

    def test_deleting_removes_it_from_the_module(self):
        self.lib.delete(self.item["id"])
        ER.STATE.refresh()
        self.assertNotIn("Testol", [r.get("name") for r in S.molecules().values()])


if __name__ == "__main__":
    unittest.main()
