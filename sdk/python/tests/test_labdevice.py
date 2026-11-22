"""Eigene Geräte, Einheiten und Konstanten: von der Bibliothek bis in die Rechnung."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import labdevice as LD                     # noqa: E402
import labentry as LE                      # noqa: E402
import lablib as LB                        # noqa: E402
import labunc                              # noqa: E402
from labcalc import uncertainty as UN      # noqa: E402
from labcalc import units as U             # noqa: E402


class _Suite:
    def __init__(self, root):
        self.root = Path(root)


class _Envs:
    def __init__(self, root):
        self.suite = _Suite(root)

    def ensure(self):
        pass


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(U.set_custom)
        self.addCleanup(UN.set_own_instruments, [])
        self.addCleanup(setattr, LB, "_synced", (None, object()))
        self.envs = _Envs(self.tmp.name)
        self.lib = LB.Library.at(self.tmp.name)


class CustomUnits(Base):
    def test_unit_and_prefixless_conversion(self):
        self.lib.put("unit", LE.clean("unit", {"name": "Dyn", "symbol": "dyn", "base": "N", "values": {"factor": [{"v": 1e-5}]}}))
        LB.sync_calc(self.lib)
        self.assertAlmostEqual(U.to_si(2.0, "dyn"), 2e-5)
        self.assertTrue(U.compatible("dyn", "kN"))

    def test_unit_on_top_of_a_custom_unit(self):
        U.set_custom([{"symbol": "bb", "base": "aa", "factor": 2}, {"symbol": "aa", "base": "N", "factor": 3}])
        self.assertAlmostEqual(U.to_si(1.0, "bb"), 6.0)

    def test_builtin_is_never_replaced(self):
        before = U.to_si(1.0, "N")
        errs = U.set_custom([{"symbol": "N", "base": "kN", "factor": 5}])
        self.assertTrue(errs)
        self.assertEqual(U.to_si(1.0, "N"), before)

    def test_removed_entry_disappears(self):
        U.set_custom([{"symbol": "dyn", "base": "N", "factor": 1e-5}])
        U.set_custom()
        with self.assertRaises(U.UnitError):
            U.parse_unit("dyn")

    def test_digits_in_a_symbol_are_refused(self):
        with self.assertRaises(LE.EntryError):
            LE.clean("unit", {"name": "x", "symbol": "ab2", "base": "N", "values": {"factor": [{"v": 2}]}})


class CustomConstants(Base):
    def test_constant_is_stored_in_si(self):
        self.lib.put("constant", LE.clean("constant", {"name": "Testenergie", "sym": "E_test", "unit": "kJ/mol",
                                                       "values": {"value": [{"v": 2.5}]}}))
        LB.sync_calc(self.lib)
        self.assertAlmostEqual(U.CONSTANTS["E_test"][0], 2500.0)
        self.assertTrue(U.deq(U.constant_dims("E_test"), U.parse_unit("J/mol")[1]))
        self.assertIn("E_test", {c["name"] for c in U.constants_list()})

    def test_constant_stays_editable(self):
        it = self.lib.put("constant", LE.clean("constant", {"name": "K", "sym": "k_t", "values": {"value": [{"v": 1}]}}))
        LB.sync_calc(self.lib)
        again = LE.clean("constant", {**it, "values": {"value": [{"v": 2}]}})
        self.assertEqual(again["values"]["value"][0]["v"], 2)

    def test_builtin_name_is_refused(self):
        with self.assertRaises(LE.EntryError):
            LE.clean("constant", {"name": "x", "sym": "kB", "values": {"value": [{"v": 1}]}})


class Devices(Base):
    def _device(self, **kw):
        return self.lib.put("device", LE.clean("device", {
            "name": "Kraftaufnehmer", "manufacturer": "Acme", "model": "F-5", "serial": "S-123", "category": "force", "unit": "N",
            "cal_date": "2026-01-15", "cal_months": "12", "values": {"res": [{"v": 0.1}], "U_cal": [{"v": 2}], "k_cal": [{"v": 2}]},
            "source": {"type": "datasheet", "title": "Datenblatt F-5", "year": "2025"}, **kw}))

    def test_device_contributes_to_uncertainty(self):
        it = self._device()
        labunc.load_own(self.envs)
        parts = UN.instrument_parts(it["id"], 100.0, "N")
        self.assertEqual(len(parts), 2)
        self.assertAlmostEqual(next(p for p in parts if p["dist"] == "normal")["u"], 1.0)

    def test_device_without_accuracy_is_listed_but_not_used(self):
        self.lib.put("device", LE.clean("device", {"name": "Waage", "category": "mass", "unit": "g"}))
        self.assertEqual(labunc.load_own(self.envs), [])
        self.assertEqual(len(labunc.route(self.envs, "devices", {})["items"]), 1)

    def test_snapshot_survives_deletion_and_edit(self):
        it = self._device()
        labunc.load_own(self.envs)
        copy = LD.uncertainty_copy(it)
        before = UN.instrument_parts(it["id"], 100.0, "N", snapshot=copy)
        self.lib.delete(it["id"])
        labunc.load_own(self.envs)
        with self.assertRaises(UN.UncError):
            UN.instrument_parts(it["id"], 100.0, "N")
        after = UN.instrument_parts(it["id"], 100.0, "N", snapshot=copy)
        self.assertEqual([p["u"] for p in before], [p["u"] for p in after])

    def test_report_copy_has_no_serial(self):
        it = self._device()
        self.assertNotIn("S-123", json.dumps(LD.report_copy(it)))
        self.assertNotIn("S-123", json.dumps(LD.clean_copy({**LD.report_copy(it), "serial": "S-123"})))

    def test_sentence(self):
        rec = LD.report_copy(self._device(cert="K-77"))
        s = LD.sentence(rec, "en", tex=False)
        self.assertEqual(s, "Acme F-5 (certificate K-77, calibrated on 2026-01-15)")

    def test_expired_calibration_is_a_note_not_a_block(self):
        it = self._device(cal_date="2000-01-15")
        self.assertTrue(LD.cal_state(it)["expired"])
        labunc.load_own(self.envs)
        self.assertTrue(UN.instrument_parts(it["id"], 100.0, "N"))

    def test_saving_from_the_uncertainty_window_keeps_library_fields(self):
        it = self._device()
        saved = labunc.route(self.envs, "own_save", {"item": {"id": it["id"], "name": "Kraftaufnehmer 2", "unit": "N",
                                                               "parts": it["parts"], "params": [], "calibrated": "2026-03-01"}})
        self.assertEqual(saved["model"], "F-5")
        self.assertEqual(saved["serial"], "S-123")
        self.assertEqual(saved["cal_date"], "2026-03-01")
        self.assertIn("res", saved["values"])

    def test_changed_limits_replace_the_entered_accuracy(self):
        it = self._device()
        saved = labunc.route(self.envs, "own_save", {"item": {"id": it["id"], "name": "K", "unit": "N",
                                                               "parts": [{"a": "0.5", "dist": "rect"}]}})
        self.assertNotIn("res", saved["values"])

    def test_old_file_is_taken_over_once(self):
        old = Path(self.tmp.name) / "messmittel.json"
        old.write_text(json.dumps({"format": "folio-messmittel/1", "items": [
            {"id": "a1", "name": "Alt", "unit": "mm", "group": "own", "parts": [{"a": "0.02", "dist": "rect"}]}]}), encoding="utf-8")
        before = old.read_bytes()
        self.assertEqual([x["name"] for x in labunc.load_own(self.envs)], ["Alt"])
        labunc.route(self.envs, "own_delete", {"id": "a1"})
        self.assertEqual(labunc.load_own(self.envs), [])
        self.assertEqual(old.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
