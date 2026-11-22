"""A library entry with an unreadable unit reports it in the language of the page (the save error was German in English mode)."""
from __future__ import annotations

import unittest

import labentry as LE
import labmsg


class UnitMessagesEn(unittest.TestCase):
    def test_unit_en_covers_the_messages_of_labcalc_units(self):
        from labcalc import units as U
        cases = {"xyz": "Unknown unit “xyz”", "kg*(m": "Bracket in “kg*(m” not closed"}
        for unit, en in cases.items():
            with self.assertRaises(U.UnitError) as cm:
                U.parse_unit(unit)
            self.assertEqual(labmsg.unit_en(str(cm.exception)), en)
        self.assertIn("ambiguous", labmsg.unit_en(U._AMBIGUOUS["pt"]))
        self.assertEqual(labmsg.unit_en("etwas anderes"), "etwas anderes")
        self.assertEqual(labmsg.shared_en("Unbekannte Einheit „q“"), "Unknown unit “q”")

    def test_save_error_follows_the_language(self):
        item = {"symbol": "qa", "name": "Test", "base": "xyz"}
        for ltype in ("unit",):
            with self.assertRaises(LE.EntryError) as de:
                LE.clean(ltype, dict(item), "de")
            with self.assertRaises(LE.EntryError) as en:
                LE.clean(ltype, dict(item), "en")
            self.assertIn("Unbekannte Einheit", str(de.exception))
            self.assertIn("Unknown unit", str(en.exception))
            self.assertNotIn("Unbekannte", str(en.exception))

    def test_constant_with_bad_unit(self):
        raw = {"sym": "qc", "name": "Test", "unit": "xyz", "values": {"value": {"v": 1.5}}}
        with self.assertRaises(LE.EntryError) as en:
            LE.clean("constant", raw, "en")
        self.assertIn("Unknown unit", str(en.exception))


if __name__ == "__main__":
    unittest.main()
