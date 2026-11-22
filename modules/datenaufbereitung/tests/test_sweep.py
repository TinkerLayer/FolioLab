"""Sweep fixes: identifiers keep leading zeros, quoted multi-line cells, import options, row fingerprints of recorded
exclusions, English step texts, the Dixon "not verified" mark, thinned report data, CSV presets, fast Hampel/xlsx."""
from __future__ import annotations

import base64
import io
import math
import sys
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import labdataset as DS  # noqa: E402

from daten import bundle as B  # noqa: E402
from daten import clean as C  # noqa: E402
from daten import datasets as D  # noqa: E402
from daten import export as X  # noqa: E402
from daten import readers as R  # noqa: E402
from daten import recipe as RC  # noqa: E402
from daten import server as S  # noqa: E402
from daten import sheet as SH  # noqa: E402
from test_datasets import DatasetServerTest  # noqa: E402


def col_ds(values, title="Probe", extra=None):
    cols = [{"key": "y", "name": "y", "unit": "mm", "role": "y", "values": list(values)}]
    cols += extra or []
    return DS.from_columns(title, cols)


class LeadingZeros(unittest.TestCase):
    def test_csv_ids_stay_text(self):
        sh = R.read_text("Probe;Wert\n007;1,5\n012;2,5\n0,5;3\n", "a.csv")[0]
        self.assertEqual([int(sh.typ[r, 0]) for r in (1, 2, 3)], [SH.TEXT, SH.TEXT, SH.NUM])
        self.assertEqual(sh.display(1, 0), "007")
        tbl = RC.extract(sh, [{"op": "block", "range": "A2:B3"}, {"op": "header", "lines": [0]}])
        self.assertEqual(tbl["columns"][0]["dtype"], "text")
        self.assertEqual(list(tbl["columns"][0]["values"]), ["007", "012"])
        self.assertEqual(tbl["columns"][1]["dtype"], "number")

    def test_xlsx_text_ids_and_signed_numbers(self):
        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["ID", "Delta"])
        for i, d in (("007", "+4"), ("008", "+5"), ("009", "-1")):
            ws.append([i, d])
        b = io.BytesIO()
        wb.save(b)
        sh = R.load_bytes(b.getvalue(), "m.xlsx")[0]
        self.assertEqual([sh.display(r, 0) for r in (1, 2, 3)], ["007", "008", "009"])
        self.assertTrue(all(int(sh.typ[r, 0]) == SH.TEXT and not math.isfinite(sh.num[r, 0]) for r in (1, 2, 3)))
        self.assertTrue(all(math.isfinite(sh.num[r, 1]) for r in (1, 2, 3)))            # "+4" is a number, not a code
        self.assertEqual(float(sh.num[1, 1]), 4.0)

    def test_phone_numbers_and_long_digit_strings_stay_text(self):
        sh = R.read_text("Tel;x\n+41791234567;1\n1234567890123456789;2\n", "t.csv")[0]
        self.assertEqual([int(sh.typ[r, 0]) for r in (1, 2)], [SH.TEXT, SH.TEXT])
        self.assertEqual(sh.display(2, 0), "1234567890123456789")


class TextReading(unittest.TestCase):
    def test_multiline_quoted_cell(self):
        sh = R.read_text('Probe;Wert;n\n"Zeile1\nZeile2";3,5;1\nB;4;2\nC;5;3\nD;6;4\n', "m.csv")[0]
        self.assertEqual(sh.rows, 5)
        self.assertEqual(sh.display(1, 0), "Zeile1\nZeile2")
        self.assertEqual(float(sh.num[2, 1]), 4.0)
        self.assertEqual((sh.meta["header"], sh.meta["start"]), (0, 1))     # sniffed lines are mapped back to rows
        steps = RC.guess(sh)
        self.assertEqual(steps[0]["range"], "A2:C5")

    def test_excel_sep_line_is_not_data(self):
        sh = R.read_text("sep=;\nA;B\n1,5;2\n3;4\n", "e.csv")[0]
        self.assertEqual(sh.rows, 4)
        self.assertEqual([sh.display(1, 0), sh.display(1, 1)], ["A", "B"])
        self.assertEqual(int(sh.typ[0, 0]), SH.EMPTY)

    def test_import_options_override_delimiter_and_decimal(self):
        text = "a\tb\n1.234,5\t2.345,5\n"
        sh = R.read_text(text, "t.tsv", sep="tab", decimal="comma")[0]
        self.assertEqual((float(sh.num[1, 0]), float(sh.num[1, 1])), (1234.5, 2345.5))
        self.assertFalse(sh.meta["sep_guessed"] or sh.meta["decimal_guessed"])
        sh = R.read_text("a;b\n1,234;2\n", "d.csv", decimal="point")[0]                 # point: the comma groups thousands
        self.assertEqual(float(sh.num[1, 0]), 1234.0)
        sh = R.read_text("a;b\n1,234;2\n", "d.csv", decimal="comma")[0]
        self.assertEqual(float(sh.num[1, 0]), 1.234)
        with self.assertRaises(R.ReadError):
            R.read_text("a;b\n1;2\n", "d.csv", sep="pipe")

    def test_encoding_option(self):
        raw = "Name;Wert\nGrösse;1,5\n".encode("cp1252")
        self.assertEqual(R.load_bytes(raw, "g.csv", {"encoding": "cp1252"})[0].display(1, 0), "Grösse")
        with self.assertRaises(R.ReadError):
            R.load_bytes(raw, "g.csv", {"encoding": "utf-8"})

    def test_decimal_comma_after_integer_head(self):
        text = "n;v\n" + "\n".join(f"{i};{i}" for i in range(450)) + "\n450;0,123\n451;0,456\n452;1,5\n"
        sh = R.read_text(text, "k.csv")[0]
        self.assertEqual([float(sh.num[r, 1]) for r in (451, 452, 453)], [0.123, 0.456, 1.5])

    def test_bulk_reader_equals_cell_reader(self):
        rng = np.random.default_rng(3)
        rows = ["a;b;c;d"]
        for i in range(300):
            rows.append(";".join([f"{rng.normal():.3f}".replace(".", ","), "n.d." if i % 7 == 0 else str(i), "x" if i % 5 == 0 else "",
                                  "1.234,5" if i % 11 == 0 else f"{i}e-3".replace("e-3", ",5")]))
        text = "\n".join(rows) + "\n"
        sh = R.read_text(text, "z.csv")[0]
        g = R.LT.sniff(text)
        b = SH.Builder("ref", dec_comma=g["dec_comma"], text_numbers=True)
        import csv
        for row in csv.reader(text.splitlines(), delimiter=";"):
            b.row([c.strip() for c in row])
        ref = b.sheet()
        self.assertEqual((sh.rows, sh.cols), (ref.rows, ref.cols))
        self.assertTrue(np.array_equal(sh.typ, ref.typ))
        self.assertTrue(np.allclose(sh.num, ref.num, equal_nan=True, rtol=0, atol=0))
        self.assertEqual(sh.text, ref.text)


class RecordedExclusions(unittest.TestCase):
    """Row numbers move when the parent changes; a recorded exclusion follows the row, not the number."""

    OPS = lambda self: [{"op": "exclude", "rows": [3], "reason": "Luftblase"}]  # noqa: E731

    def test_exclusion_follows_the_row_after_a_new_first_row(self):
        ops = self.OPS()
        v1 = D.derive(col_ds([1, 2, 3, 100, 5, 6, 7, 8]), ops, "c")
        self.assertEqual({f["row"] for f in v1.header["flags"] if f.get("excluded")}, {3})
        self.assertIn("fp", ops[0])                                  # stored with the step for the next replay
        v2 = D.derive(col_ds([0.5, 1, 2, 3, 100, 5, 6, 7, 8]), ops, "c")
        rows = {f["row"] for f in v2.header["flags"] if f.get("excluded")}
        self.assertEqual(rows, {4})
        self.assertEqual(float(v2.data["y"][4]), 100.0)
        self.assertEqual(float(v2.used_mask().sum()), 8.0)
        text = v2.header["provenance"]["steps"][0]["text"]
        self.assertIn("Zeile 4 jetzt Zeile 5", text)
        self.assertIn("now row 5", v2.header["provenance"]["steps"][0]["text_en"])

    def test_exclusion_refuses_when_the_row_is_gone(self):
        ops = self.OPS()
        D.derive(col_ds([1, 2, 3, 100, 5, 6, 7, 8]), ops, "c")
        with self.assertRaisesRegex(D.DeriveError, "nicht mehr dieselbe"):
            D.derive(col_ds([1, 2, 3, 4, 5, 6, 7, 8]), ops, "c")

    def test_trim_refuses_when_rows_moved(self):
        ops = [{"op": "trim", "first": 2, "last": 5}]
        D.derive(col_ds([1, 2, 3, 4, 5, 6, 7, 8]), ops, "c")
        same = D.derive(col_ds([1, 2, 3, 4, 5, 6, 7, 8]), ops, "c")
        self.assertEqual(same.rows, 4)
        with self.assertRaisesRegex(D.DeriveError, "nicht mehr dieselbe"):
            D.derive(col_ds([0, 1, 2, 3, 4, 5, 6, 7, 8]), ops, "c")


class LiveChildServer(DatasetServerTest):
    def test_live_child_keeps_excluding_the_same_value(self):
        iid, steps = self.sheet()
        st, p = self.post("/api/ds/publish", {"id": iid, "sheet": 0, "steps": steps, "title": "Zugprobe"})
        sid = p["share"]
        ops = [{"op": "exclude", "rows": [1], "reason": "Ausreisser von Hand"}]            # F = 1257
        st, dv = self.post("/api/ds/derive", {"share": sid, "ops": ops, "title": "Ohne", "mode": "live"})
        self.assertEqual(st, 200, dv)
        child = dv["share"]
        # the parent gets a new first data row: every row number moves by one
        self.post("/api/manual/write", {"id": iid, "sheet": 0, "writes": [
            {"r": 1, "c": 0, "v": "-5"}, {"r": 1, "c": 1, "v": "0"}, {"r": 2, "c": 0, "v": "0"}, {"r": 2, "c": 1, "v": "0"},
            {"r": 3, "c": 0, "v": "1257"}, {"r": 3, "c": 1, "v": "0,1"}, {"r": 4, "c": 0, "v": "2514"}, {"r": 4, "c": 1, "v": "0,2"}]})
        st, g = self.post("/api/recipe/guess", {"id": iid, "sheet": 0})
        st, p2 = self.post("/api/ds/publish", {"id": iid, "sheet": 0, "steps": g["steps"] + steps[len(g["steps"]):] if False else
                                               g["steps"] + [s for s in steps if s["op"] == "unit"], "title": "Zugprobe", "share": sid})
        self.assertEqual(st, 200, p2)
        self.assertEqual(p2["children"], [{"share": child, "version": 2}])
        ds, _ = D.load(S.STATE.envs, child)
        ex = [float(ds.data["F"][f["row"]]) for f in ds.header["flags"] if f.get("excluded")]
        self.assertEqual(ex, [1257.0])


class EnglishReport(unittest.TestCase):
    def ds(self):
        vals = [10.0, 10.1, 9.9, 10.2, 9.8, 10.0, 55.0, 10.1]
        return D.derive(col_ds(vals, "Ωł Probe"), [{"op": "outliers", "method": "dixon", "col": "y", "alpha": 0.05},
                                                  {"op": "exclude", "codes": ["outlier"], "reason": "Luftblase"}], "Probe A")

    def text(self, lang):
        b = B.build(self.ds(), {"share": "s1", "version": 2}, {"lang": lang}, S.describe_step)
        files = {k: base64.b64decode(v).decode("utf-8") for k, v in b["files"].items() if k.endswith((".tex", ".bib"))}
        return files

    def test_english_steps_have_no_german_phrases(self):
        f = self.text("en")
        m = f["text-methodik.tex"]
        self.assertIn("Outliers in", m)
        self.assertIn("excluded", m)
        for de in ("Ausreisser in", "ausgeschlossen:", "markiert", "zweiseitig"):
            self.assertNotIn(de, m)
        de = self.text("de")["text-methodik.tex"]
        self.assertIn("Ausreisser in", de)

    def test_flag_table_reason_is_english(self):
        t = self.text("en")["markierungen.tex"]
        self.assertIn("Q = 0.991", t)                              # decimal point in English
        self.assertIn("Q\\_crit", t)
        self.assertNotIn("krit", t)

    def test_non_latin1_title_is_not_turned_into_question_marks(self):
        m = self.text("de")["text-methodik.tex"]
        self.assertNotIn("?", m.replace("\\?", ""))
        self.assertIn("Probe A", m)

    def test_dixon_critical_values_carry_a_not_verified_mark(self):
        for lang, word in (("de", "nicht verifiziert"), ("en", "not verified")):
            f = self.text(lang)
            self.assertIn(word, f["refs.bib"])
            self.assertIn(word, f["text-methodik.tex"])

    def test_recipe_steps_in_english(self):
        self.assertEqual(S.describe_step({"op": "header", "lines": [0]}, "en"), "Header row(s) 1")
        self.assertEqual(S.describe_step({"op": "header", "lines": [0]}), "Kopfzeile(n) 1")
        self.assertIn("Wide", S.describe_step({"op": "wide", "series": [1], "name": "a", "cond": "b"}, "en"))


class ThinnedReport(unittest.TestCase):
    def big(self, n=6000):
        t = np.arange(n, dtype=float)
        y = np.sin(t / 300)
        if n > 2345:
            y[2345] = 50.0
        return DS.from_columns("Lang", [{"key": "t", "name": "t", "unit": "s", "role": "x", "values": t},
                                        {"key": "y", "name": "y", "unit": "mm", "role": "y", "values": y}])

    def test_thin_index_keeps_peaks(self):
        y = np.zeros(100_000)
        y[54321] = 7.0
        y[777] = -9.0
        idx = B.thin_index(y, keep=[1234])
        self.assertLess(idx.size, 2600)
        self.assertTrue({54321, 777, 1234, 0, 99_999} <= set(idx.tolist()))
        self.assertIsNone(B.thin_index(np.zeros(100), cap=2000))

    def test_long_dataset_embeds_a_thinned_table_unless_asked(self):
        ds = self.big()
        files = lambda b: {k: base64.b64decode(v) for k, v in b["files"].items()}  # noqa: E731
        b = B.build(ds, {"share": "s", "version": 1}, {"lang": "de"}, S.describe_step)
        rows = files(b)["data/daten.csv"].decode().strip().splitlines()
        self.assertLess(len(rows) - 1, 2600)
        self.assertTrue(any(r.startswith("2345,50") for r in rows))
        self.assertIn("ausgedünnt", files(b)["text-methodik.tex"].decode("utf-8"))
        b2 = B.build(ds, {"share": "s", "version": 1}, {"lang": "de", "include": {"data_thin": False}}, S.describe_step)
        self.assertEqual(len(files(b2)["data/daten.csv"].decode().strip().splitlines()) - 1, 6000)
        small = B.build(self.big(1500), {"share": "s", "version": 1}, {"lang": "de"}, S.describe_step)
        self.assertEqual(len(files(small)["data/daten.csv"].decode().strip().splitlines()) - 1, 1500)
        self.assertNotIn("ausgedünnt", files(small)["text-methodik.tex"].decode("utf-8"))


class ExportsAndSpeed(unittest.TestCase):
    def ds(self):
        return DS.from_columns("E", [
            {"key": "id", "name": "Probe", "dtype": "text", "values": ["007", "012", "Fe, rein", "A-1"]},
            {"key": "c", "name": "c", "unit": "mmol/L", "role": "y", "values": [1.5, 0.0001234, float("nan"), 2.5]}])

    def test_excel_de_csv(self):
        raw = X.to_csv(self.ds(), preset="excel_de")
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        lines = raw[3:].decode("utf-8").splitlines()
        self.assertEqual(lines[0].split(";")[:2], ["Probe", "c [mmol/L]"])
        self.assertEqual(lines[1].split(";")[:2], ["007", "1,5"])
        self.assertEqual(lines[2].split(";")[1], "0,0001234")
        self.assertEqual(lines[3].split(";")[0], "Fe, rein")
        self.assertEqual(lines[4].split(";")[1], "2,5")
        back = X.reimport(raw, "e.csv")
        self.assertEqual(X.same(self.ds(), back), [])
        with self.assertRaises(ValueError):
            X.to_csv(self.ds(), preset="nix")

    def test_plain_csv_is_unchanged(self):
        raw = X.to_csv(self.ds(), flags=False)
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.decode().splitlines()[1], "007,1.5")

    def test_xlsx_round_trip_keeps_text_ids(self):
        import openpyxl
        ds = self.ds()
        raw = X.to_xlsx(ds)
        wb = openpyxl.load_workbook(io.BytesIO(raw))
        self.assertEqual([c.value for c in wb["Daten"][3]], ["007", 1.5])
        self.assertEqual([c.value for c in wb["Daten"][5]], ["Fe, rein", None])
        self.assertEqual([c.value for c in wb["Daten"][4]][1], 0.0001234)
        self.assertTrue(wb["Daten"]["A1"].font.b)
        back = X.reimport(raw, "e.xlsx")
        self.assertEqual(X.same(ds, back), [])

    def test_hampel_matches_the_brute_force_definition(self):
        def brute(x, k, window, xs=None):
            x = np.asarray(x, float)
            fin = np.where(np.isfinite(x))[0]
            out = []
            if xs is not None:
                xs = np.asarray(xs, float)
                fin = fin[np.isfinite(xs[fin])]
                for i in fin:
                    w = x[fin[np.abs(xs[fin] - xs[i]) <= window]]
                    med = np.median(w)
                    mad = 1.4826 * np.median(np.abs(w - med))
                    if mad > 0 and abs(x[i] - med) > k * mad:
                        out.append(int(i))
                return out
            for p, i in enumerate(fin):
                w = x[fin[max(0, p - int(window)):p + int(window) + 1]]
                med = np.median(w)
                mad = 1.4826 * np.median(np.abs(w - med))
                if mad > 0 and abs(x[i] - med) > k * mad:
                    out.append(int(i))
            return out
        rng = np.random.default_rng(5)
        for trial in range(25):
            n = int(rng.integers(5, 300))
            xs = np.round(np.cumsum(rng.choice([0.01, 0.01, 0.02, 0.0], n)), 2)
            y = rng.normal(size=n)
            y[rng.integers(0, n, 4)] += 8
            y[rng.integers(0, n, 2)] = np.nan
            for w in (0.03, 0.05, 0.2):
                self.assertEqual([r["i"] for r in C.hampel(y, 3.0, w, xs)], brute(y, 3.0, w, xs), (trial, w))
            for w in (1, 4):
                self.assertEqual([r["i"] for r in C.hampel(y, 3.0, w)], brute(y, 3.0, w), (trial, w))

    def test_hampel_x_window_100000_rows_is_fast(self):
        n = 100_000
        rng = np.random.default_rng(1)
        xs = np.arange(n) * 0.01
        y = rng.normal(size=n)
        y[::997] += 9
        t0 = time.time()
        r = C.hampel(y, 3.0, 0.05, xs)
        self.assertLess(time.time() - t0, 5.0)                       # was 36 s
        self.assertGreater(len(r), 50)

    def test_source_row_column(self):
        sh = R.read_text("Kopf\nx;y\n1;2\n3;4\n5;6\n", "s.csv")[0]
        steps = RC.guess(sh)
        tbl = RC.extract(sh, steps)
        ds = RC.to_dataset(tbl, "S", [], steps, "t", source_row=True)
        k = ds.columns[-1]["key"]
        self.assertEqual(ds.columns[-1]["name"], "Quellzeile")
        self.assertEqual(list(ds.data[k]), [3.0, 4.0, 5.0])         # sheet rows of "1;2", "3;4", "5;6"
        plain = RC.to_dataset(tbl, "S", [], steps, "t")
        self.assertEqual(len(plain.columns), len(ds.columns) - 1)


if __name__ == "__main__":
    unittest.main()
