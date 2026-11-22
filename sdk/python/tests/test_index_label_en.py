"""A value taken from the project index carries "Projektindex g-1 · rechner" in its label. The stored marker
(labtaken.MARK) stays German; the English report must not print the German word."""
import base64
import unittest

import labtaken
from labbundle import Bundle
from labcalc import formulas as F
from labcalc import uncertainty as UN


def tex(b):
    return "\n".join(base64.b64decode(v).decode("utf-8", "replace") for k, v in b.to_dict()["files"].items() if k.endswith(".tex"))


class IndexLabel(unittest.TestCase):
    EXT = [{"key": "Rref", "label": "Reference", "value": 0.5, "unit": "GPa", "u": 0.01, "from_name": "Projektindex g-1 · rechner"}]

    def variables(self):
        return F.merge_ext({"a": {"value": 2.0, "u": 0.1}}, self.EXT)

    def test_marker_is_stored_unchanged(self):
        v = self.variables()["Rref"]
        self.assertTrue(v["from"].startswith(labtaken.MARK))
        self.assertTrue(labtaken.is_taken(v))
        self.assertIn("Projektindex g-1", v["label"])

    def test_english_equation_table_and_values(self):
        res = F.evaluate([{"sym": "y", "expr": "Rref*a", "unit": "GPa"}], self.variables())
        for lang, word, other in (("en", "Project index", "Projektindex"), ("de", "Projektindex", "Project index")):
            b = Bundle(module="t", module_name="T", title="t", lang=lang)
            F.to_report(b, res, lang)
            self.assertNotIn(other, tex(b) + str(b.values), lang)
            self.assertIn(word, tex(b) + str(b.values), lang)

    def test_english_budget_table(self):
        ins = [{"name": "Rref", "value": 0.5, "unit": "GPa", "label": "Reference (Projektindex g-1 · rechner)", "parts": [{"kind": "u", "u": 0.01}]}]
        for lang, word, other in (("en", "Project index", "Projektindex"), ("de", "Projektindex", "Project index")):
            r = UN.evaluate({"expr": "2*Rref"}, ins, "gum", lang=lang, name="y", label="y (Projektindex g-2)")
            b = Bundle(module="t", module_name="T", title="t", lang=lang)
            UN.to_report(b, [r], lang)
            t = tex(b) + str(b.values)
            self.assertIn(word, t, lang)
            self.assertNotIn(other, t, lang)


if __name__ == "__main__":
    unittest.main()
