"""Import dialog contract (plan, per-entry choices, outcome) and the quiet sync failure in the list."""
import json
import os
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

import lablib as LB                          # noqa: E402
from bibliothek import server as SV          # noqa: E402


class Dialog(unittest.TestCase):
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
        from labcalc import units as U
        U.set_custom()
        LB._synced = (None, object())
        cls.tmp.cleanup()
        if cls._env:
            os.environ["FOLIO_SUITE_DIR"] = cls._env

    def post(self, path, body=None):
        req = urllib.request.Request(self.url + "/api/" + path, data=json.dumps(body or {}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def clear(self):
        for t in ("constant", "unit", "material"):
            for x in self.post("list", {"type": t})[1]["items"]:
                self.post("delete", {"id": x["id"]})

    def const(self, name, sym, v):
        return self.post("save", {"type": "constant", "item": {"name": name, "sym": sym, "unit": "J/K", "values": {"value": [{"v": v}]}}})[1]["item"]

    def value(self, sym):
        return [x for x in self.post("list", {"type": "constant"})[1]["items"] if x["sym"] == sym][0]["values"]["value"][0]["v"]

    def test_choice_per_changed_entry(self):
        self.clear()
        self.const("Konst A", "k_a", 1)
        self.const("Konst B", "k_b", 2)
        self.const("Konst C", "k_c", 3)
        _, exp = self.post("export", {})
        for x in exp["items"]:                                     # every entry of the file is changed
            x["values"]["value"][0]["v"] += 10
        _, plan = self.post("import_plan", {"data": exp})
        self.assertEqual(plan["counts"], {"new": 0, "same": 0, "conflict": 3})
        by_sym = {r["name"]: r["index"] for r in plan["rows"]}
        choices = {str(by_sym["Konst A"]): "update", str(by_sym["Konst B"]): "both"}
        code, r = self.post("import", {"data": exp, "on_conflict": "skip", "choices": choices})
        self.assertEqual(code, 200, r)
        self.assertEqual((r["imported"], r["updated"], r["kept_both"], r["kept"], r["unchanged"]), (1, 1, 1, 1, 0), r)
        self.assertEqual(r["skipped"], [])                         # a kept entry is a choice, not a refusal
        self.assertEqual(self.value("k_a"), 11)                    # overwritten
        self.assertEqual(self.value("k_c"), 3)                     # kept
        self.assertEqual(self.post("list", {"type": "constant"})[1]["counts"]["constant"], 4)    # B exists twice
        self.assertTrue(r["backups"])
        self.clear()

    def test_default_for_all_and_old_mode_name(self):
        self.clear()
        self.const("Konst A", "k_a", 1)
        _, exp = self.post("export", {})
        exp["items"][0]["values"]["value"][0]["v"] = 5
        self.post("import", {"data": exp, "mode": "update"})                  # the name the page used before
        self.assertEqual(self.value("k_a"), 5)
        exp["items"][0]["values"]["value"][0]["v"] = 7
        self.post("import", {"data": exp, "on_conflict": "update", "mode": "skip"})   # on_conflict wins
        self.assertEqual(self.value("k_a"), 7)
        self.clear()

    def test_second_import_of_the_same_file_adds_nothing(self):
        self.clear()
        self.const("Konst A", "k_a", 1)
        _, exp = self.post("export", {})
        exp["items"].append({"ltype": "unit", "name": "Dyn", "symbol": "dyn", "base": "N", "values": {"factor": [{"v": 1e-5}]}})
        _, plan = self.post("import_plan", {"data": exp})
        self.assertEqual(plan["counts"], {"new": 1, "same": 1, "conflict": 0})
        _, first = self.post("import", {"data": exp, "on_conflict": "skip"})
        self.assertEqual((first["imported"], first["unchanged"]), (1, 1))
        n = sum(self.post("list", {})[1]["counts"].values())
        for mode in ("skip", "update", "both"):
            _, again = self.post("import", {"data": exp, "on_conflict": mode})
            self.assertEqual((again["imported"], again["updated"], again["unchanged"], again["kept"]), (0, 0, 2, 0), mode)
        self.assertEqual(self.post("import_plan", {"data": exp})[1]["counts"], {"new": 0, "same": 2, "conflict": 0})
        self.assertEqual(sum(self.post("list", {})[1]["counts"].values()), n)
        self.clear()

    def test_refusal_reasons_follow_the_language(self):
        self.clear()
        bad = {"items": [{"ltype": "nonsense", "name": "?"}, {"ltype": "material", "name": "x", "links": [{"url": "javascript:alert(1)"}]}]}
        _, de = self.post("import_plan", {"data": bad, "lang": "de"})
        _, en = self.post("import_plan", {"data": bad, "lang": "en"})
        self.assertIn("unbekannter Typ", [s["reason"] for s in de["skipped"]])
        self.assertIn("unknown type", [s["reason"] for s in en["skipped"]])
        self.assertEqual(len(en["skipped"]), 2)

    def test_sync_failure_is_in_meta_and_list(self):
        self.clear()
        SV.STATE.lib.put("unit", {"name": "zz", "symbol": "zz", "base": "nonsense", "values": {"factor": [{"v": 2}]}})
        with urllib.request.urlopen(self.url + "/api/meta", timeout=10) as r:
            m = json.loads(r.read())
        self.assertEqual([i["name"] for i in m["library_sync"]["items"]], ["zz"])
        self.assertIn("not fully loaded", m["library_sync"]["en"])
        self.assertEqual(self.post("list", {"type": "unit"})[1]["sync"]["items"][0]["en"], "base unit unknown")
        self.clear()
        self.assertIsNone(self.post("list", {"type": "unit"})[1]["sync"])
        with urllib.request.urlopen(self.url + "/api/meta", timeout=10) as r:
            self.assertIsNone(json.loads(r.read())["library_sync"])

    def test_page_has_the_dialog_pieces(self):
        with urllib.request.urlopen(self.url + "/", timeout=10) as r:
            page = r.read().decode("utf-8")
        for piece in ("data-row=", "on_conflict: pick.mode", "choices: pick.choices", "importReport", "syncNote", "Es wurde nichts hinzugefügt"):
            self.assertIn(piece, page)


if __name__ == "__main__":
    unittest.main()
