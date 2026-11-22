"""Gaps closed late in the sweep: true-curve and r value in the exports, one workbook for a series, English texts for every
message the server and the analysis can raise, r value (plastic strain ratio) from values entered after the test.
Synthetic data only."""
import ast
import math
import re
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

import zvsynth as Z

FLPS = Path(__file__).resolve().parent.parent / "flps"


class PlasticStrainRatio(unittest.TestCase):
    def test_isotropic_sheet_has_r_one(self):
        from flps import iso6892 as iso
        # r = 1: width and thickness shrink equally; with constant volume b1 = b0 / sqrt(L1/L0) = 10 / 1.1
        rv = iso.plastic_strain_ratio(10.0, 50.0, 10.0 / 1.1, 50.0 * 1.21)
        self.assertAlmostEqual(rv["r"], 1.0, places=9)
        self.assertEqual(rv["method"], "volume")
        self.assertAlmostEqual(rv["elong_pct"], 21.0, places=9)

    def test_known_r_is_recovered_from_width_and_length(self):
        from flps import iso6892 as iso
        for r_true in (0.5, 1.5, 2.2):
            el = math.log(1.15)                              # longitudinal true strain
            et = -el / (1.0 + r_true)                        # r = eb / et and el + eb + et = 0
            eb = r_true * et
            rv = iso.plastic_strain_ratio(12.5, 80.0, 12.5 * math.exp(eb), 80.0 * 1.15)
            self.assertAlmostEqual(rv["r"], r_true, places=9)
            # the same sheet measured with a micrometer: thickness t1 = t0·exp(et)
            rt = iso.plastic_strain_ratio(12.5, 80.0, 12.5 * math.exp(eb), None, 1.5, 1.5 * math.exp(et))
            self.assertAlmostEqual(rt["r"], r_true, places=9)
            self.assertEqual(rt["method"], "thickness")

    def test_missing_or_degenerate_input_gives_none(self):
        from flps import iso6892 as iso
        self.assertIsNone(iso.plastic_strain_ratio(10, 50, None, 60))
        self.assertIsNone(iso.plastic_strain_ratio(10, 50, 9, None))                 # neither length nor thickness
        self.assertIsNone(iso.plastic_strain_ratio(10, 50, 10 / 1.2, 60))            # eps_l = -eps_b: no thickness strain, r undefined
        self.assertIsNone(iso.plastic_strain_ratio(10, 50, 0, 60))

    def _run(self, **cfg):
        from flps import alloys as alloys_mod
        eps, sig = Z.with_break(*Z.steel(800))
        return Z.run(eps, sig, "rv", alloys=alloys_mod.load_alloys(), geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0, "displacement_source": "probe"},
                     cfgkw={"width_mm": 10.0, "thickness_mm": 2.0, **cfg})

    def test_not_present_without_input_and_kv_unchanged(self):
        r = self._run()
        self.assertNotIn("r_value", r.kv)
        self.assertNotIn("r_width_mm", r.config.to_dict())
        self.assertNotIn("r_val", r.variables)

    def test_appears_when_entered_and_reaches_export_and_bundle(self):
        from flps import bundle
        r = self._run(r_width_mm=10.0 / 1.1, r_length_mm=50.0 * 1.21)
        self.assertAlmostEqual(r.kv["r_value"]["r"], 1.0, places=9)
        self.assertAlmostEqual(r.variables["r_val"]["value"], 1.0, places=9)
        self.assertEqual(r.config.to_dict()["r_length_mm"], 60.5)
        from flps.export.iso_export import iso_rows
        row = [x for x in iso_rows(r) if x[0].startswith("r-Wert")][0]
        self.assertAlmostEqual(row[1], 1.0, places=9)
        # a 21 % elongation is above the uniform elongation of the synthetic curve (about 18 %): noted
        self.assertTrue(any(w["code"] == "6.3" for w in r.warnings))
        import base64
        for lang, word in (("de", "wahren Breitendehnung"), ("en", "true width strain")):
            bd = bundle.build([r], {}, {"items": [{"name": "rv", "config": {}}]}, lang=lang)
            vals = base64.b64decode(bd["files"]["values.tex"]).decode()
            self.assertIn("{rval}", vals)
            self.assertIn(word, base64.b64decode(bd["files"]["text-methodik.tex"]).decode())
            self.assertIn("not checked" if lang == "en" else "nicht am Original", base64.b64decode(bd["files"]["refs.bib"]).decode()
                          + base64.b64decode(bd["files"]["text-methodik.tex"]).decode())
        plain = bundle.build([self._run()], {}, {"items": [{"name": "rv", "config": {}}]}, lang="en")
        self.assertNotIn("rval", base64.b64decode(plain["files"]["values.tex"]).decode())          # unused: bundle unchanged

    def test_only_for_flat_specimens(self):
        r = self._run(section="rund", diameter_mm=5.0, r_width_mm=9.0, r_length_mm=60.0)
        self.assertNotIn("r_value", r.kv)

    def test_incomplete_input_warns_instead_of_guessing(self):
        r = self._run(r_width_mm=9.0)
        self.assertNotIn("r_value", r.kv)
        self.assertTrue(any(w["code"] == "6.3" and w["text"].startswith("r-Wert nicht bestimmt") for w in r.warnings))

    def test_series_statistics_include_r(self):
        from flps import iso6892 as iso
        rs = [self._run(r_width_mm=10.0 / 1.1, r_length_mm=50.0 * 1.21) for _ in range(3)]
        row = next(x for x in iso.series_stats(rs)["rows"] if x["key"] == "r")
        self.assertAlmostEqual(row["mean"], 1.0, places=9)


class TrueCurveExport(unittest.TestCase):
    def setUp(self):
        eps, sig = Z.with_break(*Z.steel(800))
        self.r = Z.run(eps, sig, "tc")
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_csv_and_sheet_carry_the_true_curve(self):
        from openpyxl import load_workbook
        from flps.export import write_all
        files = write_all(self.r, self.tmp, formats={"csv", "xlsx"})
        names = {f.name for f in files}
        self.assertIn("tc_wahre_Kurve.csv", names)
        lines = next(f for f in files if f.name == "tc_wahre_Kurve.csv").read_text(encoding="utf-8-sig").splitlines()
        self.assertEqual(len(lines) - 3, self.r.imax + 1)                      # header, blank line, note
        e, s, et, st = [float(x.replace(",", ".")) for x in lines[1 + 100].split(";")]
        self.assertAlmostEqual(et, math.log1p(self.r.strain[100]) * 100, delta=1e-4)         # ln(1 + eps), in %
        self.assertAlmostEqual(st, self.r.y[100] * (1 + self.r.strain[100]), delta=1e-3)     # sigma (1 + eps)
        self.assertAlmostEqual(e, self.r.strain[100] * 100, delta=1e-4)
        wb = load_workbook(next(f for f in files if f.suffix == ".xlsx"))
        self.assertIn("Wahre Kurve", wb.sheetnames)
        ws = wb["Wahre Kurve"]
        self.assertAlmostEqual(ws.cell(102, 4).value, self.r.y[100] * (1 + self.r.strain[100]), places=6)

    def test_no_true_curve_files_without_strain(self):
        from flps.export import write_all
        r = Z.run(*Z.with_break(*Z.steel(600)), "ns", geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0})
        r.true = None
        files = write_all(r, self.tmp, formats={"csv"})
        self.assertNotIn("ns_wahre_Kurve.csv", {f.name for f in files})


class SeriesWorkbook(unittest.TestCase):
    def test_one_workbook_with_statistics_values_and_curves(self):
        from openpyxl import load_workbook
        from flps.export.iso_export import write_series
        eps, sig = Z.with_break(*Z.steel(500))
        rs = [Z.run(eps, sig * f, f"s{i}") for i, f in enumerate((1.0, 1.02, 0.98))]
        tmp = Path(tempfile.mkdtemp())
        try:
            csv, xl = write_series(rs, tmp / "Serie.pdf", {2})
            wb = load_workbook(xl)
            self.assertEqual(wb.sheetnames[:2], ["Statistik", "Einzelwerte"])
            self.assertIn("Kurven", wb.sheetnames)
            self.assertIn("Wahre Kurven", wb.sheetnames)
            k = wb["Kurven"]
            self.assertEqual([k.cell(1, c).value for c in (1, 3, 5)], ["s0", "s1", "s2 (ausgeschlossen)"])
            self.assertAlmostEqual(k.cell(3 + 50, 2).value, float(rs[0].y[50]), places=6)
            self.assertAlmostEqual(k.cell(3 + 50, 1).value, float(rs[0].strain[50] * 100), places=6)
            w = wb["Wahre Kurven"]
            self.assertAlmostEqual(w.cell(3 + 40, 4).value, float(rs[1].y[40] * (1 + rs[1].strain[40])), places=6)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class EnglishCoverage(unittest.TestCase):
    """Every message the analysis or the server can raise has an English rule (flps/warn_en.py)."""
    FILES = ["analyse.py", "dataset.py", "csvimport.py", "prepare.py", "parser.py", "alloys.py", "uncertainty.py", "bundle.py",
             "ui/server.py", "export/__init__.py", "export/report.py", "export/xlsx_export.py"]

    @staticmethod
    def _consts(tree):
        out = {}
        for n in tree.body:
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.Constant) \
                    and isinstance(n.value.value, str):
                out[n.targets[0].id] = n.value.value
        return out

    def _text(self, a, consts):
        """German text of a literal message with placeholders filled by 7; None when the message is not a literal."""
        if isinstance(a, ast.Constant) and isinstance(a.value, str):
            return a.value
        if isinstance(a, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "7" for v in a.values)
        if isinstance(a, ast.Name):
            return consts.get(a.id)
        if isinstance(a, ast.BinOp) and isinstance(a.op, ast.Add):
            lft, rgt = self._text(a.left, consts), self._text(a.right, consts)
            return lft + rgt if lft is not None and rgt is not None else None
        if isinstance(a, ast.Call) and isinstance(a.func, ast.Attribute) and a.func.attr == "format":
            t = self._text(a.func.value, consts)
            return None if t is None else re.sub(r"\{[^}]*\}", "3", t)
        if isinstance(a, ast.IfExp):
            return self._text(a.body, consts)
        if isinstance(a, ast.Call) and getattr(a.func, "id", "") == "str":
            return "7"
        return None

    def _scan(self, rel, what):
        tree = ast.parse((FLPS / rel).read_text(encoding="utf-8"))
        consts = self._consts(tree)
        for n in ast.walk(tree):
            if what == "warn" and isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_warn":
                yield n.lineno, self._text(n.args[2], consts)
            if what == "note" and isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "append" \
                    and getattr(n.func.value, "id", "") == "notes" and n.args:
                yield n.lineno, self._text(n.args[0], consts)
            if what == "raise" and isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call) and n.exc.args \
                    and getattr(n.exc.func, "id", "") in ("ValueError", "LookupError", "FlpsError", "DatasetTestError", "EnvError", "WorkbookError"):
                yield n.lineno, self._text(n.exc.args[0], consts)

    def test_every_analysis_note_has_a_rule(self):
        from flps.warn_en import translate
        seen = 0
        for rel in ("analyse.py",):
            for line, t in self._scan(rel, "warn"):
                if t is None or not re.search(r"[A-Za-zÄÖÜäöüß]{3}", t):     # built at run time (plausibility, peaks, dataset notes): below
                    continue
                seen += 1
                self.assertNotEqual(translate(t, "en"), t, f"analyse.py:{line}: {t[:80]}")
        self.assertGreater(seen, 30)
        for line, t in self._scan("dataset.py", "note"):
            if t is not None:
                self.assertNotEqual(translate(t + ".", "en"), t + ".", f"dataset.py:{line}: {t[:80]}")

    def test_runtime_built_notes_have_rules(self):
        from flps.warn_en import translate
        from flps import peaks
        pk = {"unit": "MPa", "delta": 5.0, "frac": 0.05, "n": 3, "delta_basis": "aufloesung"}
        for a0 in (True, False):
            t = peaks.warning_text(pk, a0, lambda v, nd=1, u="": f"{v:.{nd}f} {u}".strip())
            self.assertNotEqual(translate(t, "en"), t)
        src = (FLPS / "parser.py").read_text(encoding="utf-8")                 # the two texts of the plausibility check
        self.assertIn('f"Einheitencode {self.force_unit_code} unbekannt."', src)
        self.assertIn("Einheitenzuordnung ist falsch", src)
        for msg in ("Einheitencode 9 unbekannt.", "Grösste Kraft 50 N = 50 N liegt über dem Messbereich 5 N des Modells XX-5N: "
                                                    "Einheitenzuordnung ist falsch."):
            self.assertNotEqual(translate(msg, "en"), msg)

    def test_every_raised_message_has_a_rule(self):
        from flps.warn_en import translate_error
        seen, missing = 0, []
        for rel in self.FILES:
            for line, t in self._scan(rel, "raise"):
                if t is None or not re.search(r"[A-Za-zÄÖÜäöüß]{3}", t):
                    continue
                seen += 1
                if translate_error(t, "en") == t:
                    missing.append(f"{rel}:{line}: {t[:90]}")
        self.assertGreater(seen, 45)
        self.assertEqual(missing, [])

    def test_translation_samples(self):
        from flps.warn_en import translate_error
        self.assertEqual(translate_error("Datei nicht geladen"), "File not loaded")
        self.assertEqual(translate_error("Name fehlt"), "Name is missing")
        self.assertEqual(translate_error("Rm: keine Zahl (abc)"), "Rm: not a number (abc)")
        self.assertEqual(translate_error("X: Name ist schon vergeben; Y: Rm min ist grösser als Rm max"),
                         "X: name is already taken; Y: Rm min is greater than Rm max")
        self.assertEqual(translate_error("m.flps: keine lesbare .flps Datei (Datei endet unerwartet)"),
                         "m.flps: not a readable .flps file (File ends unexpectedly)")
        self.assertEqual(translate_error("Bruchdehnung A fehlt"), "Elongation A is missing")
        self.assertEqual(translate_error("Datei nicht geladen", "de"), "Datei nicht geladen")
        self.assertEqual(translate_error("unbekannt etwas"), "unbekannt etwas")           # no rule: stays German, never lost

    def test_page_gets_the_rules_with_the_meta(self):
        from flps.ui import server
        server.STATE = server.State(Path(tempfile.mkdtemp()), None)
        try:
            meta = server.meta_payload()
        finally:
            shutil.rmtree(server.STATE.out_root, ignore_errors=True)
        self.assertGreater(len(meta["err_en"]), 40)
        for p, t in meta["err_en"]:
            re.compile(p)                                                                  # valid, and written without inline flags
            self.assertNotIn("(?", p.replace("(?:", ""))
        self.assertIn("decoded_en", meta)

    def test_uncertainty_model_text_is_english(self):
        from flps import uncertainty as U
        self.assertEqual(U._model_text("At", "en"), "At = 100 · ΔL(fracture) / L0")
        self.assertEqual(U._model_text("At", "de"), "At = 100 · ΔL(Bruch) / L0")


if __name__ == "__main__":
    unittest.main()
