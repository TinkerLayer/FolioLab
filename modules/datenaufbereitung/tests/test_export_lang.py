"""CSV export in English mode: English cleaning-state headers and flag texts; German files and older presets keep working."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import labdataset as DS  # noqa: E402

from daten import clean as C  # noqa: E402
from daten import export as X  # noqa: E402
from daten import server as S  # noqa: E402
from test_share import sample_ds  # noqa: E402


class CsvLanguage(unittest.TestCase):
    def test_english_headers_and_flag_text(self):
        lines = X.to_csv(sample_ds(), lang="en").decode("utf-8").splitlines()
        self.assertEqual(lines[0].split(",")[-2:], ["used", "flags"])
        self.assertTrue(lines[4].endswith(",0,outlier in c (excluded: Luftblase)"), lines[4])   # the typed reason stays as written
        for word in ("verwendet", "Markierungen", "Ausreisser", "ausgeschlossen"):
            self.assertNotIn(word, "\n".join(lines))

    def test_german_is_the_default_and_unchanged(self):
        for raw in (X.to_csv(sample_ds()), X.to_csv(sample_ds(), lang="de")):
            lines = raw.decode("utf-8").splitlines()
            self.assertEqual(lines[0].split(",")[-2:], [X.CSV_USED, X.CSV_FLAGS])
            self.assertTrue(lines[4].endswith(",0,Ausreisser in c (ausgeschlossen: Luftblase)"))

    def test_both_files_read_back_without_the_two_columns(self):
        ds = sample_ds()
        for lang in ("de", "en"):
            for preset in X.CSV_PRESETS:
                back = X.reimport(X.to_csv(ds, preset=preset, lang=lang), "e.csv")
                self.assertEqual(X.same(ds, back), [], (lang, preset))
        self.assertEqual(X.same(ds, X.reimport(X.export(ds, "csv", lang="en")[0], "e.csv")), [])

    def test_a_data_column_called_used_is_kept(self):
        ds = DS.from_columns("U", [{"key": "a", "name": "a", "unit": "s", "role": "x", "values": [1, 2, 3]},
                                   {"key": "used", "name": "used", "unit": "g", "values": [4, 5, 6]}])
        back = X.reimport(X.to_csv(ds, flags=False, lang="en"), "e.csv")
        self.assertEqual([c["name"] for c in back.columns], ["a", "used"])

    def test_xlsx_protocol_in_english(self):
        import io
        import openpyxl
        ds = sample_ds()
        raw = X.export(ds, "xlsx", S.describe_step, lang="en")[0]
        wb = openpyxl.load_workbook(io.BytesIO(raw))
        self.assertEqual(wb.sheetnames, ["Data", "Protocol"])
        text = "\n".join(" | ".join(str(c) for c in r if c is not None) for r in wb["Protocol"].iter_rows(values_only=True))
        for word in ("Datensatz", "Zeilen", "Spalte", "Schlüssel", "Markierung", "ausgeschlossen", "Ausreisser", "Grund"):
            self.assertNotIn(word, text)
        self.assertIn("Luftblase", text)                    # the reason typed by the user stays as written
        self.assertEqual(X.same(ds, X.reimport(raw, "e.xlsx")), [])
        de = openpyxl.load_workbook(io.BytesIO(X.export(ds, "xlsx", S.describe_step)[0]))
        self.assertEqual(de.sheetnames, ["Daten", "Protokoll"])

    def test_flag_names_cover_the_same_codes(self):
        self.assertEqual(set(X.FLAG_NAMES), set(X.FLAG_NAMES_EN))

    def test_preview_flag_texts_in_english(self):
        self.assertEqual(C.en_text("Fit-Residuum (Polynom Grad 2 über x"), "Fit residual (polynomial of degree 2 over x")
        self.assertEqual(S._lang({"lang": "en"}), "en")


if __name__ == "__main__":
    unittest.main()
