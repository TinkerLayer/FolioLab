"""The check chips follow the language of the page (they were German-only)."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import labdataset as DS  # noqa: E402

from daten import clean as C  # noqa: E402
from daten import server as S  # noqa: E402


def ds_with_gap():
    return DS.from_columns("Probe", [
        {"key": "x", "name": "x", "unit": "s", "role": "x", "values": [1, 2, 3, 4, 20, 21, 22]},
        {"key": "m", "name": "m", "unit": "g", "kind": "mass", "role": "y", "values": [1, 2, -3, 4, 5, float("nan"), 7]}])


class ChecksLanguage(unittest.TestCase):
    def test_default_is_german(self):
        text = " | ".join(c["text"] for c in C.checks(ds_with_gap()))
        self.assertIn("Zeilen gelesen", text)
        self.assertIn("fehlend", text)

    def test_english_has_no_german_words(self):
        chips = C.checks(ds_with_gap(), "en")
        text = " | ".join(c["text"] for c in chips)
        self.assertIn("rows read", text)
        self.assertIn("missing", text)
        self.assertIn("gap", text)
        self.assertIn("below zero", text)
        self.assertIn("mass cannot be negative", text)
        for word in ("Zeilen", "fehlend", "Lücke", "Wert(e)", "Masse", "ohne Einheit", "Markierungen"):
            self.assertNotIn(word, text)
        self.assertEqual([c["key"] for c in chips], [c["key"] for c in C.checks(ds_with_gap())])

    def test_request_language(self):
        self.assertEqual(S._lang({"lang": "en"}), "en")
        self.assertEqual(S._lang({"lang": "EN-us"}), "en")
        self.assertEqual(S._lang({"lang": "de"}), "de")
        self.assertEqual(S._lang({}), "de")
        self.assertIsNone(re.search("[äöü]", S._lang({"lang": "en"})))


if __name__ == "__main__":
    unittest.main()
