"""What the modules take from the library: merged edits, derived values and the shapes each module reads."""
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import labentry as LE                            # noqa: E402
import lablib as LB                              # noqa: E402
from labcalc import formulas as F                # noqa: E402

SOURCE = {"type": "misc", "title": "Test source", "year": "2020"}


class ViewMerge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.lib = LB.Library(Path(self.tmp.name) / "suite")

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_module_form_keeps_library_only_fields(self):
        a = self.lib.put("equation", {"sym": "CI", "expr": "1+1", "description": "kept", "links": [{"url": "https://example.org"}]},
                         module="ftir")
        v = self.lib.view("equation", "ftir")
        v.merge({"id": a["id"], "sym": "CI", "expr": "2+2", "label": "Carbonyl index"})
        got = self.lib.get(a["id"])
        self.assertEqual(got["expr"], "2+2")
        self.assertEqual(got["description"], "kept")
        self.assertEqual(got["links"], [{"url": "https://example.org"}])
        self.assertEqual(got["name"], "Carbonyl index")
        self.assertEqual(got["modules"], ["ftir"])

    def test_all_module_equations_are_marked_but_the_mark_is_not_stored(self):
        a = self.lib.put("equation", {"sym": "X", "expr": "1", "modules": ["*"]})
        v = self.lib.view("equation", "tga")
        row = v.items()[0]
        self.assertTrue(row["anywhere"])
        v.put(row)
        self.assertNotIn("anywhere", self.lib.get(a["id"]))
        v.replace_all(v.items())
        self.assertNotIn("anywhere", self.lib.items("equation")[0])

    def test_own_module_equation_is_not_marked(self):
        self.lib.put("equation", {"sym": "X", "expr": "1"}, module="tga")
        self.assertNotIn("anywhere", self.lib.view("equation", "tga").items()[0])


class AnywhereEquations(unittest.TestCase):
    def test_missing_quantities_skip_quietly(self):
        defs = F.clean_defs([{"sym": "Y", "expr": "F/A", "anywhere": True}, {"sym": "Z", "expr": "q*2"}])
        rows = F.evaluate(defs, {"q": 2.0})
        by = {r["sym"]: r for r in rows}
        self.assertNotIn("Y", by)
        self.assertEqual(by["Z"]["value"], 4.0)

    def test_available_quantities_are_evaluated(self):
        defs = F.clean_defs([{"sym": "Y", "expr": "p/q", "anywhere": True}])
        self.assertEqual(F.evaluate(defs, {"p": 6.0, "q": 2.0})[0]["value"], 3.0)

    def test_a_module_equation_still_reports_its_error(self):
        defs = F.clean_defs([{"sym": "Y", "expr": "nope*2"}])
        self.assertTrue(F.evaluate(defs, {})[0]["error"])


class Substances(unittest.TestCase):
    def base(self):
        return LE.clean("substance", {"name": "Testol", "formula": "C2H6O", "description": "kept",
                                      "links": [{"label": "x", "url": "https://example.org"}],
                                      "values": {"density": {"v": "789", "u": "kg/m^3"}, "Ka": {"v": "1e-5"}}})

    def test_merge_keeps_what_the_form_does_not_show(self):
        old = {**self.base(), "id": "a"}
        out = LE.merge_substance(old, {"id": "a", "name": "Testol", "formula": "C2H6O",
                                       "values": {"density": old["values"]["density"]}}, form_keys={"density"})
        self.assertIn("Ka", out["values"])
        self.assertEqual(out["description"], "kept")
        self.assertTrue(out["links"])

    def test_merge_note_replaces_or_clears_description(self):
        old = {**self.base(), "id": "a"}
        self.assertEqual(LE.merge_substance(old, {"note": "new"})["description"], "new")
        self.assertNotIn("description", LE.merge_substance(old, {"note": ""}))

    def test_values_arrive_in_the_field_unit_with_source(self):
        it = {**self.base(), "source": SOURCE}
        vals = LE.substance_values(it, {"density", "pka"})
        self.assertAlmostEqual(vals["density"][0]["v"], 0.789, places=6)
        self.assertEqual(vals["density"][0]["u"], "g/cm^3")
        self.assertEqual(vals["density"][0]["source"], SOURCE)

    def test_pka_follows_from_ka(self):
        vals = LE.substance_values(self.base(), {"pka"})
        self.assertAlmostEqual(vals["pka"][0]["v"], 5.0, places=6)

    def test_keys_outside_the_list_stay_out(self):
        self.assertNotIn("Ka", LE.substance_values(self.base(), {"density"}))

    def test_form_gets_the_old_note_as_description(self):
        self.assertEqual(LE.for_form({"ltype": "substance", "note": "old"})["description"], "old")


class Atoms(unittest.TestCase):
    def test_fractions_and_occupancy(self):
        rows = LE.parse_atoms("Fe 0 0 0\nC 1/2 1/3 0.25 0.5\n")
        self.assertEqual(rows[0], {"el": "Fe", "x": 0.0, "y": 0.0, "z": 0.0})
        self.assertAlmostEqual(rows[1]["y"], 1 / 3)
        self.assertEqual(rows[1]["occ"], 0.5)

    def test_saved_rows_read_back(self):
        rows = LE.parse_atoms("Fe 0 0 0 0.9")
        self.assertEqual(LE.parse_atoms(rows), rows)

    def test_bad_lines_name_the_line(self):
        for bad in ("Fe 0 0", "Xx 0 0 0", "Fe 0 0 a", "Fe 0 0 0 1.5"):
            with self.assertRaises(LE.EntryError) as e:
                LE.parse_atoms("Fe 0 0 0\n" + bad, "en")
            self.assertIn("line 2", str(e.exception))


class Phases(unittest.TestCase):
    def item(self, **kw):
        raw = {"name": "Own iron", "formula": "Fe", "system": "cubic", "spacegroup": "Im-3m", "values": {"a": {"v": 0.2866}},
               "atoms": "Fe 0 0 0", "source": SOURCE, **kw}
        return {**LE.clean("phase", raw), "id": "p1"}

    def test_record_in_angstrom_with_centring(self):
        rec = LE.phase_record(self.item())
        self.assertEqual(rec["id"], "own:p1")
        self.assertAlmostEqual(rec["cell"]["a"], 2.866)
        self.assertEqual(rec["centring"], "I")
        self.assertTrue(rec["own"])

    def test_no_atom_sites_no_pattern(self):
        self.assertIsNone(LE.phase_record(self.item(atoms="")))


class Bands(unittest.TestCase):
    def test_single_wavenumber_gets_a_window(self):
        it = {**LE.clean("irband", {"name": "b", "assignment": "X=Y", "intensity": "s", "values": {"nu": {"v": 2111}}}), "id": "b1"}
        row = LE.irband_row(it)
        self.assertEqual(row[0], "own:b1")
        self.assertEqual((row[1], row[2]), (2111 + LE.IR_HALF_WIDTH, 2111 - LE.IR_HALF_WIDTH))
        self.assertEqual(row[3], "s")

    def test_range_is_used_in_order(self):
        it = {**LE.clean("irband", {"name": "b", "values": {"low": {"v": 1700}, "high": {"v": 1750}}}), "id": "b2"}
        row = LE.irband_row(it)
        self.assertEqual((row[1], row[2]), (1750, 1700))

    def test_source_is_in_the_label(self):
        it = {**LE.clean("irband", {"name": "b", "assignment": "X", "source": SOURCE, "values": {"nu": {"v": 1000}}}), "id": "b3"}
        self.assertIn("2020", LE.irband_row(it)[5])


class Specimens(unittest.TestCase):
    def test_round_specimen(self):
        s = LE.specimen_shape(LE.clean("specimen", {"name": "Own round", "shape": "round", "standard": "House",
                                                    "values": {"d0": {"v": 6}, "L0": {"v": 30}}}))
        self.assertEqual((s["name"], s["d"], s["L0"], s["section"], s["norm"]), ("Own round", 6, 30, "rund", "House"))
        self.assertTrue(s["own"])


class Robustness(unittest.TestCase):
    def test_one_broken_entry_does_not_block_the_others(self):
        def fn(x):
            if x == "bad":
                raise KeyError(x)
            return x if x != "none" else None
        self.assertEqual(LE.rows_of(fn, ["a", "bad", "none", "b"]), ["a", "b"])


if __name__ == "__main__":
    unittest.main()
