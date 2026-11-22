"""Own entries reach every module: UD plies, substances outside the Elementrechner, import that does not duplicate."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labentry as LE                          # noqa: E402
import lablib as LB                            # noqa: E402
import labroutes as LR                         # noqa: E402
from labcalc import materials as MT            # noqa: E402
from labcalc import substances as SB           # noqa: E402
from labcalc import units as U                 # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(MT.set_user_materials, [])
        self.addCleanup(SB.set_user_store, None)
        self.addCleanup(setattr, LB, "_synced", (None, object()))
        self.lib = LB.Library.at(self.tmp.name)


class OwnPly(Base):
    def test_own_ud_ply_is_a_material_with_ply_values(self):
        src = {"type": "misc", "title": "Datenblatt Testprepreg"}
        vals = {k: [{"v": v, "u": u}] for k, v, u in (
            ("E1", 140, "GPa"), ("E2", 9, "GPa"), ("G12", 5, "GPa"), ("nu12", 0.3, ""), ("Xt", 2000, "MPa"),
            ("Xc", 1200, "MPa"), ("Yt", 50, "MPa"), ("Yc", 200, "MPa"), ("S12", 70, "MPa"))}
        self.lib.put("material", LE.clean("material", {"name": "Eigenes UD-Prepreg", "values": vals, "source": src}))
        LB.sync_calc(self.lib)
        self.assertAlmostEqual(MT.value("Eigenes UD-Prepreg", "E1")["si"], 140e9, delta=1e3)
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "modules" / "werkstoffe"))
        from werk import laminate as LAM
        ply = LAM.ply_from_material("Eigenes UD-Prepreg")
        self.assertAlmostEqual(ply["E1"], 140.0)
        self.assertAlmostEqual(ply["S12"], 70.0)
        self.assertAlmostEqual(ply["nu12"], 0.3)


class SpecimenShapes(Base):
    def test_cross_section_only_and_tube_are_carried(self):
        s = LE.specimen_shape(LE.clean("specimen", {"name": "Nur Querschnitt", "shape": "other", "standard": "Haus",
                                                      "values": {"S0": [{"v": 12.5, "u": "mm^2"}]}}))
        self.assertEqual(s["S0"], 12.5)
        self.assertIsNone(s["b"])
        t = LE.specimen_shape(LE.clean("specimen", {"name": "Rohr 20x2", "shape": "tube", "standard": "Haus",
                                                      "values": {"d0": [{"v": 20, "u": "mm"}], "t0": [{"v": 2, "u": "mm"}]}}))
        self.assertEqual((t["section"], t["d"], t["wall"]), ("rohr", 20.0, 2.0))


class OwnSubstance(Base):
    def test_own_substance_is_found_after_a_plain_sync(self):
        self.lib.put("substance", LE.clean("substance", {"name": "Hauspuffer Zeta", "formula": "C4H11NO3"}))
        with self.assertRaises(Exception):
            SB.resolve("Hauspuffer Zeta") or (_ for _ in ()).throw(KeyError("not found"))
        LB.sync_calc(self.lib)
        key = SB.resolve("Hauspuffer Zeta")
        self.assertTrue(key and key.startswith("own:"))
        self.assertEqual(SB.get(key)["formula"], "C4H11NO3")

    def test_a_later_change_is_seen(self):
        it = self.lib.put("substance", LE.clean("substance", {"name": "Zeta A", "formula": "C4H11NO3"}))
        LB.sync_calc(self.lib)
        self.assertIsNotNone(SB.resolve("Zeta A"))
        self.lib.delete(it["id"])
        LB.sync_calc(self.lib)
        self.assertIsNone(SB.resolve("Zeta A"))


class ViewImport(Base):
    def setUp(self):
        super().setUp()
        self.view = self.lib.view("material", "")
        self.rows = [{"name": "Stahl A", "values": {"E": [{"v": 200, "u": "GPa"}]}},
                     {"name": "Stahl B", "values": {"E": [{"v": 210, "u": "GPa"}]}}]

    def test_second_import_adds_nothing(self):
        self.assertEqual(self.view.import_(self.view.export() if False else self.rows), 2)
        exp = self.view.export()
        self.assertEqual(self.view.import_(exp), 0)
        self.assertEqual(self.view.last_import["unchanged"], 2)
        self.assertEqual(len(self.view.items()), 2)

    def test_changed_entry_default_is_added_as_before_skip_keeps_update_overwrites(self):
        self.view.import_(self.rows)
        exp = self.view.export()
        exp["items"][0]["values"]["E"][0]["v"] = 199
        self.assertEqual(self.view.import_(exp, on_conflict="skip"), 0)
        self.assertEqual(len(self.view.items()), 2)
        self.assertEqual(self.view.import_(exp, on_conflict="update"), 1)
        self.assertEqual(len(self.view.items()), 2)
        self.assertEqual(self.view.import_(exp), 0)                     # now identical
        exp["items"][0]["values"]["E"][0]["v"] = 198
        self.assertEqual(self.view.import_(exp), 1)                     # default: keep both
        self.assertEqual(len(self.view.items()), 3)

    def test_scoped_equation_roundtrip(self):
        v = self.lib.view("equation", "tga")
        v.put({"sym": "y", "expr": "x*2", "name": "y"})
        exp = v.export()
        self.assertEqual(v.import_(exp), 0)
        self.assertEqual(len(v.items()), 1)

    def test_bad_on_conflict_is_refused(self):
        with self.assertRaises(ValueError):
            self.view.import_(self.rows, on_conflict="x")

    def test_route_passes_on_conflict_and_reports_unchanged(self):
        r = LR.own_import(self.view, {"data": self.rows}, validate=lambda x: x)
        self.assertEqual((r["added"], r["unchanged"]), (2, 0))
        r = LR.own_import(self.view, {"data": self.view.export()}, validate=lambda x: x)
        self.assertEqual((r["added"], r["unchanged"]), (0, 2))
        exp = self.view.export()
        exp["items"][1]["values"]["E"][0]["v"] = 1
        r = LR.own_import(self.view, {"data": exp, "on_conflict": "update"}, validate=lambda x: x)
        self.assertEqual((r["added"], r["updated"]), (1, 1))
        self.assertEqual(len(r["items"]), 2)


if __name__ == "__main__":
    unittest.main()
