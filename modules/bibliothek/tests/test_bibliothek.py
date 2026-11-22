"""Das Sammelfenster: Ablauf über die echten Routen."""
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labentry as LE                        # noqa: E402
import lablib as LB                          # noqa: E402
from bibliothek import server as SV          # noqa: E402


class Routes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._env = os.environ.pop("FOLIO_SUITE_DIR", None)
        cls.tmp = tempfile.TemporaryDirectory()
        SV.STATE = SV.State(Path(cls.tmp.name) / "bibliothek")
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), SV.Handler)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()
        if cls._env:
            os.environ["FOLIO_SUITE_DIR"] = cls._env

    def post(self, path, body=None, headers=None):
        req = urllib.request.Request(self.url + "/api/" + path, data=json.dumps(body or {}).encode("utf-8"),
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_page_and_meta(self):
        with urllib.request.urlopen(self.url + "/", timeout=10) as r:
            self.assertIn(b"labref.js", r.read())
        with urllib.request.urlopen(self.url + "/api/meta", timeout=10) as r:
            m = json.loads(r.read())
        self.assertEqual(len(m["types"]), len(LB.TYPES))
        with urllib.request.urlopen(self.url + "/", timeout=10) as r:
            page = r.read().decode("utf-8")
        for src in ("labcore.js", "labui.js", "labdialog.js", "labfile.js", "labref.js", "static/libmerge.js"):
            self.assertIn(f'<script src="{src}">', page)
        self.assertIsNone(re.search(r"(?<![.\w])(alert|confirm|prompt)\(", page))          # one dialog for everything: LabDialog
        for asset in ("/static/libmerge.js", "/labcore.js", "/labdialog.js", "/labfile.js",
                      "/labui.js", "/labref.js", "/labenv.js", "/labunc.js"):      # every sdk/web/lab*.js is served (labcite.is_web_asset)
            with urllib.request.urlopen(self.url + asset, timeout=10) as r:
                self.assertEqual(r.status, 200)

    def test_material_roundtrip(self):
        code, j = self.post("save", {"type": "material", "item": {
            "name": "Testlegierung", "values": {"E": [{"v": "70", "u": "GPa"}], "nu": [{"v": "0,33"}], "Rm": [{"v": 310, "u": "MPa"}],
                                                "A": [{"v": 12, "u": "%"}]},
            "source": {"type": "datasheet", "title": "Datenblatt X", "year": "2020"}}})
        self.assertEqual(code, 200, j)
        it = j["item"]
        self.assertAlmostEqual(it["derived"]["G"]["v"], 70 / 2.66, places=6)
        self.assertEqual(it["e_gpa"], 70)                 # Felder, die der Zugversuch liest
        self.assertEqual(it["rm"], 310)
        self.assertEqual(it["cite"]["title"], "Datenblatt X")
        _, got = self.post("get", {"id": it["id"]})
        self.assertEqual(got["item"]["name"], "Testlegierung")
        _, d = self.post("delete", {"id": it["id"]})
        self.assertTrue(d["ok"])

    def test_invalid_entries_are_refused(self):
        self.assertEqual(self.post("save", {"type": "material", "item": {"values": {}}})[0], 400)
        self.assertEqual(self.post("save", {"type": "equation", "item": {"name": "x", "expr": "m*(a"}})[0], 400)
        self.assertEqual(self.post("save", {"type": "nonsense", "item": {"name": "x"}})[0], 400)
        self.assertEqual(self.post("save", {"type": "material", "item": {"name": "x", "links": [{"url": "javascript:alert(1)"}]}})[0], 400)
        self.assertEqual(self.post("save", {"type": "unit", "item": {"name": "m", "symbol": "m", "base": "m"}})[0], 400)

    def test_equation_is_split_and_scoped(self):
        code, j = self.post("save", {"type": "equation", "item": {"name": "Kraft", "expr": "F_x = m*a", "modules": ["zugversuch"]}})
        self.assertEqual(code, 200, j)
        self.assertEqual(j["item"]["sym"], "F_x")
        self.assertEqual(j["item"]["expr"], "m*a")
        self.assertEqual(j["item"]["names"], ["a", "m"])
        self.assertEqual(self.post("save", {"type": "equation", "item": {"name": "Kraft 2", "expr": "F_x = 2*m", "modules": ["zugversuch"]}})[0], 400)
        self.post("delete", {"id": j["item"]["id"]})

    def test_device_gets_uncertainty_parts(self):
        code, j = self.post("save", {"type": "device", "item": {
            "name": "Kraftaufnehmer 5 kN", "category": "force", "unit": "N", "cal_date": "2026-01-15", "cal_months": "12",
            "values": {"res": [{"v": 0.1}], "U_cal": [{"v": 2}], "k_cal": [{"v": 2}]}}})
        self.assertEqual(code, 200, j)
        it = j["item"]
        self.assertEqual(len(it["parts"]), 2)
        self.assertEqual(it["cal"]["due"], "2027-01-15")
        self.assertAlmostEqual(it["derived"]["u_cal"]["v"], 1.0)
        self.post("delete", {"id": it["id"]})

    def test_standard_devices_keep_their_source(self):
        _, j = self.post("standard")
        self.assertGreaterEqual(len(j["devices"]), 30)
        self.assertTrue(all(d["parts"] for d in j["devices"]))
        self.assertTrue(any(d["source"] for d in j["devices"]))

    def test_substance_formula(self):
        code, j = self.post("save", {"type": "substance", "item": {"name": "Testethanol", "formula": "C2H6O", "smiles": "CCO",
                                                                  "values": {"density": [{"v": 0.789, "u": "g/cm^3"}]}}})
        self.assertEqual(code, 200, j)
        self.assertAlmostEqual(j["item"]["derived"]["M"]["v"], 46.07, places=1)
        self.assertAlmostEqual(j["item"]["derived"]["Vm"]["v"], 46.07 / 0.789, delta=0.05)
        self.post("delete", {"id": j["item"]["id"]})

    def test_foreign_origin_is_refused(self):
        code, _ = self.post("list", {}, {"Origin": "https://example.invalid"})
        self.assertEqual(code, 403)

    def clear(self):
        for t in ("constant", "equation", "material", "substance", "phase", "device"):
            for x in self.post("list", {"type": t})[1]["items"]:
                self.post("delete", {"id": x["id"]})

    def test_export_import_twice_does_not_double(self):
        self.clear()
        self.post("save", {"type": "constant", "item": {"name": "Testkonstante", "sym": "k_test", "unit": "J/K", "values": {"value": [{"v": 2.5}]}}})
        self.post("save", {"type": "equation", "item": {"name": "Gl", "expr": "y = 2*x", "modules": ["tga"]}})
        _, exp = self.post("export", {})
        for _i in range(2):
            code, imp = self.post("import", {"data": exp})
            self.assertEqual((code, imp["imported"], imp["unchanged"]), (200, 0, 2), imp)
        self.assertEqual(sum(self.post("list", {})[1]["counts"].values()), 2)
        self.clear()

    def test_import_plan_and_choices(self):
        self.clear()
        self.post("save", {"type": "constant", "item": {"name": "Testkonstante", "sym": "k_test", "unit": "J/K", "values": {"value": [{"v": 2.5}]}}})
        _, exp = self.post("export", {})
        exp["items"][0]["values"]["value"][0]["v"] = 9
        exp["items"].append({"ltype": "unit", "name": "Dyn", "symbol": "dyn", "base": "N", "values": {"factor": [{"v": 1e-5}]}})
        exp["items"].append({"ltype": "nonsense", "name": "?"})
        exp["items"].append({"ltype": "material", "name": "bad", "links": [{"url": "javascript:alert(1)"}]})
        _, plan = self.post("import_plan", {"data": exp})
        self.assertEqual(plan["counts"], {"new": 1, "same": 0, "conflict": 1})
        self.assertEqual(len(plan["skipped"]), 2)                                   # unknown type and the refused link
        _, r = self.post("import", {"data": exp, "mode": "skip"})
        self.assertEqual((r["imported"], r["updated"]), (1, 0))
        self.assertEqual(self.post("list", {"type": "constant"})[1]["items"][0]["values"]["value"][0]["v"], 2.5)
        _, r = self.post("import", {"data": exp, "mode": "update"})
        self.assertEqual((r["imported"], r["updated"], r["unchanged"]), (0, 1, 1), r)
        self.assertEqual(self.post("list", {"type": "constant"})[1]["items"][0]["values"]["value"][0]["v"], 9)
        self.assertTrue(r["backups"])
        self.clear()

    def test_backup_and_restore_routes(self):
        self.clear()
        _, a = self.post("save", {"type": "constant", "item": {"name": "Wichtig", "sym": "k_w", "unit": "J/K", "values": {"value": [{"v": 1}]}}})
        self.post("delete", {"id": a["item"]["id"]})
        _, b = self.post("backups")
        self.assertTrue(b["backups"])
        code, r = self.post("restore", {"name": b["backups"][0]["name"]})
        self.assertEqual((code, r["restored"]), (200, 1), r)
        self.assertEqual(r["counts"]["constant"], 1)
        self.assertEqual(self.post("restore", {"name": "../x"})[0], 400)
        self.clear()

    def test_meta_offers_only_modules_that_read_equations(self):
        with urllib.request.urlopen(self.url + "/api/meta", timeout=10) as r:
            m = json.loads(r.read())
        self.assertEqual([x["id"] for x in m["equation_modules"]], ["rechner", "zugversuch", "ftir", "tga", "mikroskopie"])
        self.assertEqual([x["id"] for x in m["value_kinds"]], ["typ", "min", "max", "mean"])
        self.assertIsNone(m["error"])
        self.assertTrue(any(f["key"] == "E1" for f in m["fields"]["material"]))

    def test_saving_an_opened_entry_unchanged_keeps_metadata(self):
        self.clear()
        crc = {"type": "book", "title": "CRC Handbook of Chemistry and Physics", "year": "2020"}
        _, a = self.post("save", {"type": "substance", "item": {"name": "Testsalz", "formula": "NaCl", "values": {
            "dfH": [{"v": -411.1, "u": "kJ/mol", "phase": "cr", "source": crc}, {"v": -407.3, "u": "kJ/mol", "phase": "aq", "source": crc}],
            "bp": [{"v": 1413, "u": "°C", "est": True, "method": "Joback"}]}}})
        stored = SV.STATE.lib.get(a["item"]["id"])                                   # a field written by a newer version
        SV.STATE.lib.put("substance", {**stored, "from_newer_version": [1, 2]})
        _, got = self.post("get", {"id": a["item"]["id"]})
        _, b = self.post("save", {"type": "substance", "item": got["item"]})
        self.assertEqual(b["item"]["values"], a["item"]["values"])
        self.assertEqual(b["item"]["values"]["dfH"][1]["phase"], "aq")
        self.assertTrue(b["item"]["values"]["bp"][0]["est"])
        # a form that only knows the first row (the old page) still must not lose a stored field it never showed
        item = {k: v for k, v in got["item"].items() if k != "from_newer_version"}
        _, c = self.post("save", {"type": "substance", "item": item})
        self.assertEqual(c["item"]["from_newer_version"], [1, 2])
        self.clear()

    def test_poisson_half_and_trigonal_axes_can_be_saved(self):
        code, j = self.post("save", {"type": "material", "item": {"name": "Gummi", "values": {"E": [{"v": 0.01, "u": "GPa"}], "nu": [{"v": 0.5}]}}})
        self.assertEqual(code, 200, j)
        code, j = self.post("save", {"type": "phase", "item": {"name": "Korund", "formula": "Al2O3", "system": "trigonal", "atoms": "Al 0 0 0.3523",
                                                              "values": {"a": [{"v": 0.4759, "u": "nm"}], "c": [{"v": 1.2991, "u": "nm"}]}}})
        self.assertEqual(code, 200, j)
        self.clear()


class Entries(unittest.TestCase):
    def test_extra_rows_are_measurements(self):
        it = LE.clean("material", {"name": "x", "values": {"E": [{"v": 70, "u": "GPa"}, {"v": 71, "u": "GPa", "T": 20, "txt": "eigene Messung"}]}})
        self.assertEqual(len(it["values"]["E"]), 2)
        self.assertEqual(it["e_gpa"], 70)

    def test_old_tensile_entry_is_understood(self):
        it = LE.clean("material", {"name": "alt", "rm": 300, "rp": 200, "a_pct": 10, "e_gpa": 70, "cite": {"title": "Q"}})
        self.assertEqual(it["values"]["Rm"][0]["v"], 300)
        self.assertEqual(it["source"]["title"], "Q")


if __name__ == "__main__":
    unittest.main()
