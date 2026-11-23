"""Report values with a group, an exact number and an equation (labbundle.add_value, describe_values)."""
import base64
import unittest

import labbundle as L


def values_tex(d):
    return base64.b64decode(d["files"]["values.tex"]).decode("utf-8")


def values_of(d):
    return next(i for i in d["items"] if i["kind"] == "values")["values"]


class PrintedNumber(unittest.TestCase):
    def test_a_number_with_its_unit(self):
        for text, want in (("12.3 N", (12.3, "N")), ("1,5 %", (1.5, "%")), ("0.82", (0.82, "")), ("-4.1 MPa", (-4.1, "MPa")),
                           ("−4.1 MPa", (-4.1, "MPa")), ("1.2e-3 1/s", (0.0012, "1/s")), ("15.2 N/mm²", (15.2, "N/mm²")),
                           ("120 °C", (120.0, "°C")), ("3.5kJ/mol", (3.5, "kJ/mol"))):
            self.assertEqual(L.value_number(text), want, text)

    def test_anything_else_is_not_a_number(self):
        for text in ("3.2 ± 0.1 N", "2024-01-12", "Exponentiell", "--", "", None, "1 234 N"):
            self.assertIsNone(L.value_number(text), text)


class ReadFromLatex(unittest.TestCase):
    def test_plain_text_of_a_printed_value(self):
        for tex, want in (("3,2000\\,mm$^2$", "3,2000 mm²"), ("4\\,MPa", "4 MPa"), ("17,9\\,\\%", "17,9 %"),
                          ("1{,}5\\,s$^{-1}$", "1,5 s⁻¹"), ("", "")):
            self.assertEqual(L.latex_text(tex), want, tex)

    def test_a_value_without_plain_text_still_has_its_number(self):
        b = L.Bundle("m", "M", "T", "de", slug="t")
        b.add_values([("a", "A", "3,2000\\,mm$^2$", ""), ("b", "B", "Exponentiell", "")])
        a, other = values_of(b.to_dict())
        self.assertEqual((a["num"], a["unit"]), (3.2, "mm²"))
        self.assertNotIn("num", other)


class DistinctNames(unittest.TestCase):
    def test_only_a_repeated_name_gets_its_position(self):
        self.assertEqual(L.distinct_names(["a", "b  c", "a"]), ["a (1)", "b c", "a (3)"])
        self.assertEqual(L.distinct_names([]), [])


class AddValue(unittest.TestCase):
    def bundle(self, lang="de"):
        return L.Bundle("m", "M", "T", lang, slug="t")

    def test_prints_for_the_language_and_keeps_the_exact_number(self):
        b = self.bundle()
        self.assertTrue(b.add_value("d", "Abfall", 17.8861, 1, "%", group="Spitzen"))
        v = values_of(b.to_dict())[0]
        self.assertEqual((v["latex"], v["text"], v["num"], v["unit"], v["group"]), ("17,9\\,\\%", "17.9 %", 17.8861, "%", "Spitzen"))
        b = self.bundle("en")
        b.add_value("d", "Drop", 17.8861, 1, "%")
        self.assertEqual(values_of(b.to_dict())[0]["latex"], "17.9\\,\\%")

    def test_no_number_adds_nothing(self):
        b = self.bundle()
        for bad in (None, float("nan"), float("inf"), "x"):
            self.assertFalse(b.add_value("x", "X", bad))
        self.assertEqual(b.values, [])

    def test_minus_zero_is_printed_as_zero(self):
        b = self.bundle()
        b.add_value("z", "Z", -0.001, 1, "N")
        v = values_of(b.to_dict())[0]
        self.assertEqual((v["text"], v["latex"]), ("0.0 N", "0,0\\,N"))

    def test_needs_are_kept(self):
        b = self.bundle()
        b.add_value("a", "A", 1.0, needs=["fit"])
        self.assertEqual(values_of(b.to_dict())[0]["needs"], ["fit"])


class Equations(unittest.TestCase):
    def test_an_equation_is_a_value_of_its_own(self):
        b = L.Bundle("m", "M", "T", "de", slug="t")
        b.add_values([("a", "A", "12,3\\,N", "12.3 N")])
        b.describe_values({"a": {"group": "G", "eq": r"a = \frac{1}{n}\sum_i F_i", "eqn": r"a = \frac{36.9}{3}"}, "missing": {"eq": "x"}})
        d = b.to_dict()
        tex = values_tex(d)
        self.assertIn(r"\labset{t}{a-eq}{a = \frac{1}{n}\sum_i F_i}", tex)
        self.assertIn(r"\labset{t}{a-eqn}{a = \frac{36.9}{3}}", tex)
        self.assertEqual([v["key"] for v in values_of(d)], ["a"], "the equation is not listed as a value")
        self.assertEqual(values_of(d)[0]["num"], 12.3, "read from the printed value")

    def test_an_equation_that_cannot_stand_in_a_line_is_left_out_with_a_warning(self):
        for bad in ("bad $x$", "a = {b", "a = b}", "a\nb", "50 % of x"):
            b = L.Bundle("m", "M", "T", "de", slug="t")
            b.add_values([("a", "A", "1", "1")])
            b.describe_values({"a": {"eq": bad}})
            d = b.to_dict()
            self.assertNotIn("eq", values_of(d)[0], bad)
            self.assertNotIn("a-eq", values_tex(d), bad)
            self.assertTrue(d.get("warnings"), bad)

    def test_an_escaped_percent_is_fine(self):
        b = L.Bundle("m", "M", "T", "de", slug="t")
        b.add_values([("a", "A", "1", "1")])
        b.describe_values({"a": {"eq": r"a = \frac{x}{y}\cdot 100\,\%"}})
        self.assertIn("eq", values_of(b.to_dict())[0])

    def test_a_key_taken_by_a_real_value_is_not_overwritten(self):
        b = L.Bundle("m", "M", "T", "de", slug="t")
        b.add_values([("a", "A", "1", "1"), ("a-eq", "Real", "2", "2")])
        b.describe_values({"a": {"eq": "a = b"}})
        tex = values_tex(b.to_dict())
        self.assertIn(r"\labset{t}{a-eq}{2}", tex)
        self.assertNotIn(r"\labset{t}{a-eq}{a = b}", tex)


if __name__ == "__main__":
    unittest.main()
