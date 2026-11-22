"""The page in English gets English wording for the engine's errors, hints and the display of the typed line."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

from rechner import console as CON  # noqa: E402
from rechner import messages as M  # noqa: E402
from rechner import workspace as W  # noqa: E402


class EnglishErrors(unittest.TestCase):
    def test_rules(self):
        cases = {
            "Einheiten passen nicht: Summe aus m und s": "Units do not match: sum of m and s",
            "Symbolische Funktionen rechnen im Bogenmass: Winkelmodus auf rad stellen":
                "Symbolic functions work in radians: set the angle mode to rad",
            "Unbekannte Funktion „foo“. Eine Funktion definieren: foo(x) = …; als Produkt foo*(…) schreiben":
                "Unknown function “foo”. Define one with foo(x) = …; write foo*(…) for a product",
            "Ausdruck nicht lesbar: 5 +": "Expression not readable: 5 +",        # the shared editor messages still work
            "Unbekannte Einheit „xyz“": "Unknown unit “xyz”",
            "Ergebnis hat die Einheit m, nicht s": "The result has the unit m, not s",
        }
        for de, en in cases.items():
            self.assertEqual(M.en(de), en)
        self.assertEqual(M.en("Ein ganz neuer Text"), "Ein ganz neuer Text")      # no rule: stays as it is
        self.assertEqual(M.line_error("Leere Eingabe", "de"), "Leere Eingabe")
        self.assertEqual(M.line_error("Leere Eingabe", "en"), "Empty input")

    def test_log_example_has_no_german_in_english(self):
        de = ("Einheiten passen nicht: log() braucht ein dimensionsloses Argument, nicht m. Durch die Bezugseinheit teilen, "
              "z. B. -log10(c/1 M) oder ln(c/(1 mol/L)), dann ist das Argument eine Zahl")
        en = M.en(de)
        self.assertNotIn("oder", en)
        self.assertIn("e.g. -log10(c/1 M) or ln(c/(1 mol/L))", en)


class EnglishLines(unittest.TestCase):
    def test_line_error_in_the_sheet(self):
        req = {"envs": [{"id": "e1", "name": "S", "items": [{"type": "calc", "id": "a", "src": "2 m + 3 s"}]}],
               "values": [], "lang": "de", "unc_lang": "en", "ui_lang": "en"}
        out = W.evaluate(req)
        errs = [v.get("error") for v in out["lines"].values() if isinstance(v, dict) and v.get("error")] if "lines" in out else []
        if not errs:                                           # the answer keeps lines per sheet
            errs = [x for e in out.get("envs", {}).values() for v in (e.get("lines") or {}).values() if v.get("error")
                    for x in [v["error"]]]
        self.assertTrue(errs, out.keys())
        self.assertTrue(all(x.startswith("Units do not match") for x in errs), errs)

    def test_typed_line_is_shown_with_a_decimal_point_in_english(self):
        en = CON.evaluate_line({"line": "E = 0.5*3", "lang": "de", "ui_lang": "en"})
        de = CON.evaluate_line({"line": "E = 0.5*3", "lang": "de"})
        self.assertIn("0.5", en["html"])
        self.assertIn("0,5", de["html"])

    def test_hint_for_names_without_a_value(self):
        en = CON.evaluate_line({"line": "P*Q = Z", "lang": "de", "ui_lang": "en"})
        de = CON.evaluate_line({"line": "P*Q = Z", "lang": "de"})
        self.assertIn("not defined yet", en["text"])
        self.assertIn("noch nicht definiert", de["text"])

    def test_solutions_are_joined_in_the_page_language(self):
        en = CON.evaluate_line({"line": "solve(x^2 - 4 = 0, x)", "lang": "de", "ui_lang": "en"})
        de = CON.evaluate_line({"line": "solve(x^2 - 4 = 0, x)", "lang": "de"})
        self.assertIn(" or ", en["partial_html"])
        self.assertNotIn("oder", en["partial_tex"])
        self.assertIn(" oder ", de["partial_html"])


if __name__ == "__main__":
    unittest.main()
