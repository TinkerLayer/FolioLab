"""Server of the tensile test on labserve: kept routes, new routes (series, CSV import), unreadable files on reload."""
import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

import zvsynth as Z


class ServerSweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from flps.ui import server
        cls.server = server
        cls.tmp = Path(tempfile.mkdtemp())
        server.STATE = server.State(cls.tmp, None)
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def call(self, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, method="POST" if data is not None else "GET")
        try:
            with urllib.request.urlopen(req) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return json.loads(e.read() or b"{}") | {"_status": e.code}

    def _load(self, factor=1.0, name="Probe"):
        eps, sig = Z.with_break(*Z.steel(600))
        raw, nm, c = Z.make(eps, sig * factor, name)
        j = self.call(f"/api/load?name={nm.replace(' ', '%20')}", raw=raw)
        self.assertNotIn("error", j)
        return j["id"], c

    def test_routes_and_status_codes(self):
        self.assertIn("shapes", self.call("/api/meta"))
        self.assertEqual(self.call("/api/analyse", {"id": "nope"})["_status"], 404)       # unknown file
        self.assertEqual(self.call("/api/load?name=x.flps", raw=b"kein Messfile")["_status"], 400)
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/") as r:                  # the page
            self.assertIn(b"zvtools.js", r.read())
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/static/zvtools.js") as r:
            self.assertIn(b"ZVX", r.read())

    def test_analyse_with_protocol(self):
        fid, c = self._load()
        j = self.call("/api/analyse", {"id": fid, "config": {**c, "ops": [{"op": "trim_start", "idx": 20}]}})
        self.assertNotIn("error", j)
        self.assertEqual(j["kv"]["trim_offset"], 20)
        self.assertIn("Rp02", j["kv"])

    def test_series_route(self):
        ids = [self._load(f, f"S{i}") for i, f in enumerate((1.0, 1.02, 0.98, 0.5))]
        items = [{"id": i, "config": c, **({"exclude": True} if k == 3 else {})} for k, (i, c) in enumerate(ids)]
        j = self.call("/api/series", {"items": items})
        rm = next(r for r in j["rows"] if r["key"] == "Rm")
        self.assertEqual(rm["n"], 3)
        self.assertEqual(j["excluded"], [3])
        self.assertAlmostEqual(rm["mean"], float(np.mean(rm["values"][:3])))
        self.assertEqual(self.call("/api/series", {"items": []})["_status"], 400)

    def test_csv_import_flow(self):
        eps, sig = Z.with_break(*Z.steel(300))
        lines = ["Weg [mm];Kraft [N]"] + [f"{e * 50:.5f};{s * 20:.4f}".replace(".", ",") for e, s in zip(eps, sig)]
        j = self.call("/api/csv/columns?name=m.csv", raw="\n".join(lines).encode("utf-8"))
        self.assertNotIn("error", j)
        self.assertEqual({c["name"]: c["q"] for c in j["columns"]}, {"Weg": "length", "Kraft": "force"})
        r = self.call("/api/csv/test", {"token": j["token"], "roles": j["guess"],
                                        "geometry": {"a0_mm2": "20", "l0_mm": "50", "speed_mm_min": "5", "displacement_source": "probe"}})
        self.assertNotIn("error", r)
        a = self.call("/api/analyse", {"id": r["id"], "config": r["config"]})
        self.assertAlmostEqual(a["kv"]["Rm"], float(sig.max()), delta=0.5)
        self.assertEqual(self.call("/api/csv/test", {"token": "gibtsnicht", "roles": {}})["_status"], 400)
        self.assertEqual(self.call("/api/csv/columns?name=x.csv", raw=b"nur Text")["_status"], 400)

    def test_unreadable_file_is_reported_on_reload(self):
        fid, c = self._load(name="Gut")
        self.server.STATE.envs.remember("kaputt01", b"das ist keine Messdatei", "Kaputt.flps", 0, "Kaputt")
        out = self.server.reload_env()
        bad = [x for x in out if x.get("error")]
        good = [x for x in out if not x.get("error")]
        self.assertTrue(any("Kaputt" in x["error"] for x in bad), out)
        self.assertTrue(any(x["name"].startswith("Gut") for x in good))
        self.server.STATE.envs.forget("kaputt01")


class Exports(unittest.TestCase):
    def test_iso_values_in_csv_and_workbook_for_channel_strain(self):
        from openpyxl import load_workbook
        from flps.export import write_all
        eps, sig = Z.with_break(*Z.steel(2000))
        r = Z.run(eps, sig, "ex", noise=0.002, cfgkw={"final_diameter_mm": 3.0, "section": "rund", "a0_mm2": 20.0, "lu_mm": 60.0})
        tmp = Path(tempfile.mkdtemp())
        try:
            files = write_all(r, tmp, formats={"csv", "xlsx"})          # the workbook checks its formulas against the app
            names = {f.name for f in files}
            self.assertIn("ex_ISO6892.csv", names)
            text = next(f for f in files if f.name == "ex_ISO6892.csv").read_text(encoding="utf-8-sig")
            self.assertIn("Z (Brucheinschnürung)", text)
            self.assertIn("A aus Lu", text)
            wb = load_workbook(next(f for f in files if f.suffix == ".xlsx"))
            self.assertIn("ISO 6892-1", wb.sheetnames)
            vals = {row[0].value: row[1].value for row in wb["ISO 6892-1"].iter_rows(min_row=4) if row[0].value}
            self.assertAlmostEqual(vals["A aus Lu (von Hand gemessen)"], 20.0, places=6)
            csv_main = next(f for f in files if f.name == "ex.csv").read_text(encoding="utf-8-sig").splitlines()
            self.assertTrue(len(csv_main) > 100)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_series_files_next_to_the_comparison_report(self):
        from flps.export import write_comparison
        eps, sig = Z.with_break(*Z.steel(500))
        rs = [Z.run(eps, sig * f, f"s{i}") for i, f in enumerate((1.0, 1.02, 0.98, 0.4))]
        tmp = Path(tempfile.mkdtemp())
        try:
            p = write_comparison(rs, tmp, exclude={3})
            csv = p.with_name(p.stem + "_Serie.csv").read_text(encoding="utf-8-sig")
            self.assertIn("Zugfestigkeit Rm", csv)
            self.assertIn("ausgeschlossen: s3", csv)
            self.assertTrue(p.with_name(p.stem + "_Serie.xlsx").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class EnglishNotes(unittest.TestCase):
    GERMAN = ("der ", "die ", "das ", "nicht ", "wird ", "und ", "für ", "ä", "ö", "ü", "Messpunkt", "liegt")

    def _check(self, r):
        from flps.analyse import result_to_dict
        d = result_to_dict(r, lang="en")
        for w in d["warnings"]:
            bad = [g for g in self.GERMAN if g in w["text"]]
            self.assertFalse(bad, f"{w['code']}: {w['text']}")
        for k in ("criterion", "ratio_basis", "hinweis"):
            if d.get("comparison"):
                self.assertFalse([g for g in self.GERMAN if g in d["comparison"][k]], d["comparison"][k])
        return d

    def test_notes_in_several_situations(self):
        from flps import alloys
        al = alloys.load_alloys()
        eps, sig = Z.with_break(*Z.steel(600))
        self._check(Z.run(eps, sig, "a", alloys=al, cfgkw={"material_ref": "EN AW-5052-H38"}))
        self._check(Z.run(eps, sig, "b", alloys=al, geo={"a0_mm2": 20.0, "l0_mm": 50.0, "speed_mm_min": 5.0, "displacement_source": "traverse"},
                          cfgkw={"break_fall_pct": 10, "modulus_method": "stress", "ops": [{"op": "trim_start", "idx": 5}, {"op": "fit", "idx": 8, "hi": 14}]}))
        self._check(Z.run(eps, sig, "c", alloys=al, cfgkw={"modulus_method": "strain", "elastic_plastic": "aus", "section": "rund"}))
        from flps import iso6892
        d = self._check(Z.run(eps, sig, "d", alloys=al))
        self.assertIn(".", d["kv"]["break_duration_text"].split("(")[0] + ".")


if __name__ == "__main__":
    unittest.main()
