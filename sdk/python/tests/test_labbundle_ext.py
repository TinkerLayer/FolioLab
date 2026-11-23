"""labbundle: CSV quoting, duplicate ids, number printing, warnings, shared text and +/- helpers."""
import csv
import io
import unittest

import labbundle as LB


def bundle():
    return LB.Bundle("tga", "TGA", "Probe A", lang="de")


class DataCsvTest(unittest.TestCase):
    def test_text_cells_are_quoted(self):
        b = bundle()
        b.add_data_csv("t", ["Name", "Wert"], [["Stahl, unlegiert", 1.5], ["Zeile\nzwei", 2.0], ['sagt "hi"', None], ["x", 3]])
        raw = b.files["data/t.csv"].decode("utf-8")
        rows = list(csv.reader(io.StringIO(raw)))
        self.assertEqual(rows, [["Name", "Wert"], ["Stahl, unlegiert", "1.5"], ["Zeile\nzwei", "2"], ['sagt "hi"', ""],
                                ["x", "3"]])
        self.assertEqual(b.items[0]["rows"], 4)               # four data rows, not the physical line count

    def test_plain_cells_unchanged(self):
        b = bundle()
        b.add_data_csv("t", ["a", "b"], [[1, 0.123456789], [2, None]], nd=4)
        self.assertEqual(b.files["data/t.csv"], b"a,b\n1,0.1235\n2,\n")

    def test_header_with_comma_quoted(self):
        b = bundle()
        b.add_data_csv("t", ["m, g", "x"], [[1, 2]])
        self.assertTrue(b.files["data/t.csv"].startswith(b'"m, g",x\n'))

    def test_generator_rows(self):
        b = bundle()
        b.add_data_csv("t", ["a"], ([i] for i in range(5)))
        self.assertEqual(b.items[0]["rows"], 5)


class DuplicateTest(unittest.TestCase):
    def test_default_keeps_old_behaviour_and_warns(self):
        self.addCleanup(setattr, LB, "STRICT_IDS", LB.STRICT_IDS)
        LB.STRICT_IDS = False                                   # the runner may set FOLIO_STRICT_IDS=1
        b = bundle()
        b.add_values([("k", "K", "1", "1")])
        b.add_values([("k", "K again", "2", "2")])             # accepted as before, but reported
        b.add_table("t", "x", "c")
        b.add_table("t", "y", "c")
        b.add_data_csv("d", ["a"], [[1]])
        b.add_data_csv("d", ["a"], [[1]])
        self.assertEqual(len(b.values), 2)
        self.assertEqual(len(b.warnings), 3)
        self.assertTrue(all(w["where"] == "duplicate id" for w in b.warnings))

    def test_strict_switch_is_global_too(self):
        was = LB.STRICT_IDS
        LB.STRICT_IDS = True
        try:
            b = bundle()
            b.add_table("t", "x", "c")
            with self.assertRaises(ValueError):
                b.add_table("t", "y", "c")
        finally:
            LB.STRICT_IDS = was

    def test_environment_switch(self):
        import os
        import subprocess
        import sys
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for val, want in (("1", "True"), ("", "False"), ("0", "False")):
            env = dict(os.environ, FOLIO_STRICT_IDS=val, PYTHONPATH=here)
            out = subprocess.run([sys.executable, "-c", "import labbundle; print(labbundle.STRICT_IDS)"], env=env,
                                 capture_output=True, text=True, check=True).stdout.strip()
            self.assertEqual(out, want, val)
        env = {k: v for k, v in os.environ.items() if k != "FOLIO_STRICT_IDS"}
        env["PYTHONPATH"] = here
        out = subprocess.run([sys.executable, "-c", "import labbundle; print(labbundle.STRICT_IDS)"], env=env,
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, "False")                       # off unless asked for: users only get a warning

    def test_value_alias_keeps_an_old_key_out_of_the_list(self):
        import base64
        b = bundle()
        b.add_values([("neu", "Neu", "1,5", "1.5")])
        b.add_value_alias("alt", "neu")
        b.add_value_alias("doppelt", "neu", "Key {doppelt} is ambiguous")
        b.add_value_alias("fehlt", "gibt-es-nicht")
        d = b.to_dict()
        self.assertEqual([v["key"] for i in d["items"] if i["kind"] == "values" for v in i["values"]], ["neu"])
        tex = base64.b64decode(d["files"]["values.tex"]).decode("utf-8")
        self.assertRegex(tex, r"\{alt\}\{1,5\}%")
        self.assertIn(r"{doppelt}{1,5\protect\PackageWarning{folio-lab}{Key doppelt is ambiguous}}%", tex)
        self.assertNotIn("fehlt", tex)

    def test_values(self):
        b = bundle()
        b.strict_ids = True
        b.add_values([("k1", "K", "1", "1")])
        with self.assertRaises(ValueError):
            b.add_values([("k1", "K again", "2", "2")])
        with self.assertRaises(ValueError):
            b.add_values([("k2", "a", "1", "1"), ("k2", "b", "2", "2")])
        self.assertEqual([v["key"] for v in b.values], ["k1", "k2"])

    def test_table_and_data_and_figure(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        b = bundle()
        b.strict_ids = True
        b.add_table("t", "x", "cap")
        with self.assertRaises(ValueError):
            b.add_table("t", "y", "cap")
        b.add_data_csv("d", ["a"], [[1]])
        with self.assertRaises(ValueError):
            b.add_data_csv("d", ["a"], [[2]])
        b.add_figure(plt.figure(), "f", "cap")
        with self.assertRaises(ValueError):
            b.add_figure(plt.figure(), "f", "cap")
        b.add_figure(lambda: plt.figure(), "g", "cap")
        with self.assertRaises(ValueError):
            b.add_figure(lambda: plt.figure(), "g", "cap")
        # same id for different kinds is allowed (as before)
        b.add_table("f", "x", "cap")

    def test_citation_same_key_same_source_silent(self):
        b = bundle()
        b.add_citation("k", "misc", title="One", doi="10.1/x")
        b.add_citation("k", "misc", title="One", doi="10.1/x")
        self.assertEqual(b.warnings, [])
        self.assertEqual(len(b.bib), 1)

    def test_citation_conflict_warns_and_keeps_first(self):
        b = bundle()
        b.add_citation("k", "misc", title="One")
        b.add_citation("k", "misc", title="Two")
        self.assertEqual(len(b.bib), 1)
        self.assertIn("One", b.bib[0])
        self.assertEqual(len(b.warnings), 1)
        self.assertIn("'k'", b.warnings[0]["msg"])
        self.assertEqual(b.to_dict()["warnings"], b.warnings)

    def test_no_warnings_key_when_clean(self):
        self.assertNotIn("warnings", bundle().to_dict())


class NumTest(unittest.TestCase):
    def test_negative_zero_and_non_finite(self):
        self.assertEqual(LB.num(-0.0004, 2), "0,00")
        self.assertEqual(LB.num(-0.0004, 2, "en"), "0.00")
        self.assertEqual(LB.num(-0.0, 1), "0,0")
        self.assertEqual(LB.num(float("inf")), "--")
        self.assertEqual(LB.num(float("-inf")), "--")
        self.assertEqual(LB.num(float("nan")), "--")
        self.assertEqual(LB.num(-1.5, 1), "$-$1,5")             # real negatives unchanged
        self.assertEqual(LB.num(-0.05, 1), "$-$0,1")            # rounds to -0.1 (round half even of the float): not zero
        self.assertEqual(LB.num(0.004, 2), "0,00")

    def test_num_or_dash(self):
        import numpy as np
        for v in (None, float("nan"), np.float64("inf"), np.nan):
            self.assertEqual(LB.num_or_dash(v, 2), "--")
        self.assertEqual(LB.num_or_dash(np.float64(1.234), 2, "en", "mm"), "1.23\\,mm")
        self.assertEqual(LB.num_or_dash("abc", 2), "abc")


class TextTest(unittest.TestCase):
    def test_tx_keeps_nu_tilde_and_identical_to(self):
        self.assertEqual(LB.tx("ν̃"), r"$\tilde{\nu}$")
        self.assertEqual(LB.tx("a ≡ b"), r"a $\equiv$ b")
        self.assertEqual(LB.tx("Łódź ø"), r"\L{}ódź \o{}")
        self.assertNotIn("?", LB.tx("≡ł"))
        self.assertEqual(LB.tx(None), "")
        self.assertEqual(LB.tx("CO₃²⁻"), r"CO$_3$$^{2-}$".replace("$$", ""))

    def test_tx_special_characters(self):
        self.assertEqual(LB.tx("50 % & a_b"), r"50 \% \& a\_b")


class FmtPmTest(unittest.TestCase):
    def test_gum_rounding(self):
        self.assertEqual(LB.fmt_pm(12.3456, 0.0567, "de", "mm"), (r"12,346 $\pm$ 0,057\,mm", "12,346 ± 0,057 mm"))
        self.assertEqual(LB.fmt_pm(12.3456, 0.0567, "en"), (r"12.346 $\pm$ 0.057", "12.346 ± 0.057"))
        self.assertEqual(LB.fmt_pm(1234.6, 12.3, "en")[1], "1235 ± 12")         # 2 sig. digits of u -> 12
        self.assertEqual(LB.fmt_pm(-3.456, 0.123, "en")[0], r"$-$3.46 $\pm$ 0.12")

    def test_no_or_zero_uncertainty(self):
        for u in (None, 0, 0.0, float("nan"), float("inf"), -1):
            self.assertEqual(LB.fmt_pm(100.0, u, "de", "N"), (r"100\,N", "100 N"))
        self.assertEqual(LB.fmt_pm(0.123456789, None, "de")[1], "0,123457")

    def test_scientific(self):
        lx, pl = LB.fmt_pm(123456.0, 12.0, "en")
        self.assertEqual(lx, r"(1.23456 $\pm$ 0.00012)$\cdot 10^{5}$")
        self.assertEqual(pl, "(1.23456 ± 0.00012)·10^5")
        self.assertEqual(LB.fmt_pm(123456.0, 12.0, "de", sci=False)[1], "123456 ± 12")

    def test_math_mode(self):
        self.assertEqual(LB.fmt_pm(12.3456, 0.0567, "de", math_mode=True)[0], r"12{,}346 \pm 0{,}057")

    def test_missing_value(self):
        self.assertEqual(LB.fmt_pm(None, 1), ("--", "--"))
        self.assertEqual(LB.fmt_pm(float("nan"), 1), ("--", "--"))


class WarnAndFigureTest(unittest.TestCase):
    def test_try_figure_failure_is_reported(self):
        b = bundle()

        def bad():
            raise RuntimeError("keine Daten")
        self.assertFalse(b.try_figure("f", bad, "cap"))
        self.assertEqual(b.items, [])
        self.assertIn("keine Daten", b.warnings[0]["msg"])
        self.assertIn("'f'", b.warnings[0]["msg"])

    def test_try_figure_success(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        b = bundle()
        self.assertTrue(b.try_figure("f", lambda: plt.figure(), "cap", cites=["k"]))
        self.assertEqual(b.items[0]["id"], "f")
        self.assertEqual(b.warnings, [])
        d = b.to_dict()
        self.assertIn("fig/f.pdf", d["files"])

    def test_warn_deduplicates(self):
        b = bundle()
        b.warn("x", where="a")
        b.warn("x", where="a")
        self.assertEqual(len(b.warnings), 1)


class EqNeedsTest(unittest.TestCase):
    def test_marks_tables_values(self):
        b = bundle()
        b.add_table("pre", "x", "c")
        at = b.added_mark()
        b.add_table("t", "x", "c")
        b.add_values([("k", "K", "1", "1")])
        LB.eq_needs(b, at, ["gleichungen"])
        self.assertNotIn("needs", b.items[0])
        self.assertEqual(b.items[1]["needs"], {"steps": ["gleichungen"]})
        self.assertEqual(b.values[0]["needs"], ["gleichungen"])


if __name__ == "__main__":
    unittest.main()
