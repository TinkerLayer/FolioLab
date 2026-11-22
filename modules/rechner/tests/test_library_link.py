"""Own equations from the shared library: units of numerical-value equations, the formula list, report snapshots."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
from rechner import library as L                 # noqa: E402
from rechner import server as RS                 # noqa: E402
from rechner import solver as SV                 # noqa: E402


class LibraryLink(unittest.TestCase):
    def setUp(self):
        self.env = os.environ.get("FOLIO_SUITE_DIR")
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name) / "suite"
        os.environ["FOLIO_SUITE_DIR"] = str(root)
        self.envs = RS.ENVS
        RS.ENVS = type("E", (), {"suite": type("R", (), {"root": root})})()
        self.lib = LB.Library.at(root)
        self.item = self.lib.put("equation", LE.clean("equation", {
            "name": "Vickers", "sym": "HV", "expr": "0.1891*F/d**2", "var_units": {"F": "N", "d": "mm"},
            "source": {"type": "standard", "title": "ISO 6507-1", "year": "2018"}, "modules": ["*"]}))
        RS.sync_library()
        self.eid = "own:" + self.item["id"]

    def tearDown(self):
        for it in self.lib.items("equation"):
            self.lib.delete(it["id"])
        RS.sync_library()
        RS.ENVS = self.envs
        if self.env is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.env
        self.tmp.cleanup()

    def test_numerical_value_equation_uses_the_declared_unit(self):
        # F in N and d in mm by definition; the calculator hands over SI values.
        self.assertAlmostEqual(SV.solve_for(L.BY_ID[self.eid], "HV", {"F": 98.07, "d": 0.5e-3})[0], 74.18, places=2)

    def test_it_is_in_the_formula_list(self):
        self.assertTrue(any(e["id"] == self.eid for e in RS.meta_payload()["equations"]))

    def test_equation_scoped_to_another_module_is_listed_too(self):
        other = self.lib.put("equation", LE.clean("equation", {
            "name": "Spannung", "sym": "sig", "expr": "F/A0", "modules": ["zugversuch"]}))
        RS.sync_library()
        self.assertTrue(any(e["id"] == "own:" + other["id"] for e in RS.meta_payload()["equations"]))

    def test_own_substance_works_in_M(self):
        from rechner import console as CON
        sub = self.lib.put("substance", LE.clean("substance", {"name": "Hauspuffer Zeta", "formula": "C2H6O"}))
        try:
            RS.sync_library()
            r = CON.evaluate_safe({"line": 'M("Hauspuffer Zeta")', "vars": {}, "lang": "de"})
            self.assertAlmostEqual(r["result"]["value"], 0.04607, places=4)      # ethanol 46.07 g/mol
        finally:
            self.lib.delete(sub["id"])
            RS.sync_library()

    def test_a_report_copy_survives_deletion(self):
        copy = L.own_copies([{"items": [{"type": "card", "eq": self.eid}]}])
        self.lib.delete(self.item["id"])
        RS.sync_library()
        self.assertNotIn(self.eid, L.BY_ID)
        with L.using(copy):
            self.assertIsNotNone(L.eq_by_id(self.eid))
        self.assertIsNone(L.eq_by_id(self.eid))

    def test_builtin_equations_stay(self):
        n = len(L.BY_ID)
        self.lib.delete(self.item["id"])
        RS.sync_library()
        self.assertEqual(len(L.BY_ID), n - 1)


if __name__ == "__main__":
    unittest.main()
