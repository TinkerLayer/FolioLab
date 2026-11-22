"""Reader fixes in labtable: header detection, grouped numbers, decimal sign over the whole file, overrides, codes."""
import math
import unittest

import labtable as LT


class IsNumTest(unittest.TestCase):
    def test_codes_are_not_numbers(self):
        for s in ("T1", "x5", "A1", "S1", "B2", "e5", "-x", "+a", "T1.5"):
            self.assertFalse(LT.isnum(s), s)

    def test_numbers(self):
        for s in ("1", "-1", "+1", "−1,5", "1.5", ".5", "5.", "1e5", "1,5E-3", "1.234,5", "1 234,5", "1,234.5",
                  "1.234.567", "1'234.5", "1 234,5"):
            self.assertTrue(LT.isnum(s), s)

    def test_header_with_letter_digit_names_is_a_header(self):
        text = "T1;T2;T3\n" + "\n".join(f"{i};{i * 2};{i * 3}" for i in range(1, 12))
        s = LT.sniff(text)
        self.assertEqual((s["sep"], s["header"], s["start"], s["ncol"]), (";", 0, 1, 3))
        text = "A1,B1,C1\n" + "\n".join(f"{i},{i * 2},{i * 3}" for i in range(1, 12))
        s = LT.sniff(text)
        self.assertEqual((s["sep"], s["header"], s["start"]), (",", 0, 1))

    def test_exponent_with_letter_is_not_a_number(self):
        self.assertIsNone(LT.number("3x10^a5"))
        self.assertAlmostEqual(LT.number("3x10^5"), 3e5)


class DecimalTest(unittest.TestCase):
    def test_decimal_comma_after_many_integer_rows(self):
        text = "n;v\n" + "\n".join(f"{i};{i}" for i in range(7000)) + "\n0,123;0,456\n1,5;2,5\n"
        s = LT.sniff(text)
        self.assertTrue(s["dec_comma"])
        rows, hdr, meta = LT.read_numeric_table(text)
        self.assertEqual(rows[-2], [0.123, 0.456])
        self.assertEqual(rows[-1], [1.5, 2.5])

    def test_first_lines_without_decimals_short_file(self):
        text = "n;v\n" + "\n".join(f"{i};{i}" for i in range(450)) + "\n0,123;0,456\n"
        self.assertTrue(LT.sniff(text)["dec_comma"])

    def test_german_thousands_in_tab_file(self):
        text = "x\ty\n" + "\n".join(f"{1000 + i},5\t{2.345 + i:.3f}".replace(".", ",") for i in range(3)) + "\n" + \
               "\n".join(f"1.{234 + i},5\t2.{345 + i},5" for i in range(10))
        s = LT.sniff(text)
        self.assertEqual((s["sep"], s["dec_comma"]), ("\t", True))
        rows, hdr, meta = LT.read_numeric_table("1.234,5\t2.345,5\n1.235,5\t2.346,5\n1.236,5\t2.347,5\n")
        self.assertEqual(rows[0], [1234.5, 2345.5])

    def test_space_thousands_in_tab_file(self):
        text = "\n".join(f"{1 + i} 234,5\t{i},5" for i in range(8))
        s = LT.sniff(text)
        self.assertEqual((s["sep"], s["dec_comma"], s["ncol"]), ("\t", True, 2))
        rows, _, _ = LT.read_numeric_table(text)
        self.assertEqual(rows[0], [1234.5, 0.5])

    def test_text_column_with_comma_and_one_numeric_column(self):
        text = "Probe;Wert\n" + "\n".join(f"Fe, rein {i};{i},5" for i in range(10))
        self.assertEqual(LT.sniff_sep(text.splitlines()), ";")

    def test_override_delimiter_and_decimal(self):
        text = "a;b\n1,234;5\n2,345;6\n3,456;7\n"
        rows, _, meta = LT.read_numeric_table(text, decimal=".")
        self.assertEqual(rows[0], [1234.0, 5.0])        # comma read as thousands sign
        self.assertFalse(meta["decimal_guessed"])
        rows, _, meta = LT.read_numeric_table(text)
        self.assertEqual(rows[0], [1.234, 5.0])
        self.assertTrue(meta["sep_guessed"])
        rows, _, meta = LT.read_numeric_table("1 2;3\n4 5;6\n7 8;9\n", sep="semicolon")
        self.assertEqual(meta["sep"], ";")
        with self.assertRaises(ValueError):
            LT.resolve_sep("pipe")
        with self.assertRaises(ValueError):
            LT.resolve_decimal("x")

    def test_number_decimal_argument(self):
        self.assertEqual(LT.number("1.234", ","), 1234.0)
        self.assertEqual(LT.number("1,234", "."), 1234.0)
        self.assertEqual(LT.number("1.234,5", ","), 1234.5)
        self.assertAlmostEqual(LT.number("1,5", ","), 1.5)
        self.assertEqual(LT.number("1.234"), 1.234)           # unchanged guess without override


class CodeTest(unittest.TestCase):
    def test_is_code(self):
        for s in ("007", "0012", "00,5", "+41791234567", "12345678901234567"):
            self.assertTrue(LT.is_code(s), s)
        for s in ("0", "0,5", "0.5", "10", "1e5", "12", "-3", "0e5", "123456789012345"):
            self.assertFalse(LT.is_code(s), s)

    def test_number_keep_codes(self):
        self.assertEqual(LT.number("007"), 7.0)               # default behaviour unchanged
        self.assertIsNone(LT.number("007", keep_codes=True))
        self.assertEqual(LT.number("0,5", keep_codes=True), 0.5)

    def test_read_numeric_table_counts_codes(self):
        text = "Probe;Wert\n007;1,5\n012;2,5\n003;3,5\n"
        rows, hdr, meta = LT.read_numeric_table(text, keep_codes=True)
        self.assertTrue(math.isnan(rows[0][0]))
        self.assertEqual(rows[0][1], 1.5)
        self.assertEqual(meta["text_cells"], 3)
        self.assertEqual(hdr, ["Probe", "Wert"])


class ReadNumericTableTest(unittest.TestCase):
    def test_blocks_header_units_footer(self):
        text = "Sample: X\n\nt;T;m\ns;°C;mg\n" + "\n".join(f"{i};{20 + i},5;{10 - i * 0.1:.2f}".replace(".", ",") for i in range(12)) + "\nEnde\n"
        rows, hdr, meta = LT.read_numeric_table(text)
        self.assertEqual(hdr, ["t", "T", "m"])
        self.assertEqual(meta["units"], ["s", "°C", "mg"])
        self.assertEqual(len(rows), 12)
        self.assertEqual(meta["preamble"], ["Sample: X"])
        self.assertEqual(meta["footer"], ["Ende"])
        self.assertEqual(rows[1][1], 21.5)

    def test_empty_cell_is_nan(self):
        rows, _, _ = LT.read_numeric_table("1;2;3\n4;;6\n7;8;9\n")
        self.assertTrue(math.isnan(rows[1][1]))


if __name__ == "__main__":
    unittest.main()
