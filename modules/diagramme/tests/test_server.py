"""The HTTP API, over a real socket on a free port of this machine."""
import base64
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import helpers as H  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import server as V  # noqa: E402


class Api(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = H.TempDir()
        cls.dir = cls.tmp.__enter__()
        cls._suite = os.environ.get("FOLIO_SUITE_DIR")
        os.environ["FOLIO_SUITE_DIR"] = str(cls.dir / "suite")
        V.setup(cls.dir / "out")
        V.Handler.log_errors = False
        V.Handler.log_message = lambda *a, **k: None
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), V.Handler)
        cls.port = cls.srv.server_address[1]
        cls.th = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.th.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.th.join(timeout=5)
        if cls._suite is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = cls._suite
        cls.tmp.__exit__(None, None, None)

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def post(self, path, body=None, raw=None, ctype="application/json"):
        data = raw if raw is not None else json.dumps(body or {}).encode("utf-8")
        req = urllib.request.Request(self.url(path), data=data, method="POST", headers={"Content-Type": ctype})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out = r.read()
                return r.status, json.loads(out) if "json" in r.headers.get("Content-Type", "") else out, r.headers
        except urllib.error.HTTPError as e:
            out = e.read()
            return e.code, json.loads(out) if out[:1] == b"{" else out, e.headers

    def test_meta(self):
        with urllib.request.urlopen(self.url("/api/meta"), timeout=30) as r:
            m = json.loads(r.read())
        self.assertEqual(m["schema"], D.SCHEMA)
        self.assertEqual(len(m["layer_types"]), len(D.LAYER_TYPES))
        self.assertEqual(m["palettes"][0]["id"], "okabe-ito")
        self.assertIn("gauss", m["fit_params"])
        self.assertEqual(m["fit_params"]["gauss"]["params"], ["A", "xc", "w", "y0"])

    def test_index_page(self):
        with urllib.request.urlopen(self.url("/"), timeout=30) as r:
            self.assertIn(b"brand", r.read())

    def test_normalise(self):
        c, out, _ = self.post("/api/doc/normalise", {"doc": {"panels": [{"layers": [{"type": "line", "extra": {"transform": 1}}]}]}})
        self.assertEqual(c, 200)
        self.assertEqual(out["doc"]["schema"], D.SCHEMA)
        self.assertTrue(out["warnings"])

    def test_render(self):
        raw = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear"}])
        c, out, _ = self.post("/api/render", {"doc": raw, "dpi": 80, "lang": "en"})
        self.assertEqual(c, 200)
        self.assertTrue(base64.b64decode(out["image"]).startswith(b"\x89PNG"))
        p = out["hitmap"]["panels"][0]
        self.assertEqual(p["id"], "p1")
        self.assertEqual(p["layers"][0]["id"], "l1")
        self.assertEqual(p["axes"]["x"]["scale"], "linear")
        self.assertIn("f1", out["fits"])
        self.assertEqual(out["tables"]["t1"]["rows"], 40)

    def test_render_svg(self):
        c, out, _ = self.post("/api/render", {"doc": H.simple_doc(), "format": "svg"})
        self.assertEqual(c, 200)
        self.assertIn(b"<svg", base64.b64decode(out["image"])[:2000])

    def test_bad_document_is_400_in_both_languages(self):
        c, out, _ = self.post("/api/render", {"doc": 5})
        self.assertEqual(c, 400)
        self.assertIn("error", out)
        self.assertEqual(out["error_en"], "The document must be a JSON object.")

    def test_unknown_route_404(self):
        c, _, _ = self.post("/api/nope", {})
        self.assertEqual(c, 404)
        c, _, _ = self.post("/api/script/nope", {})
        self.assertEqual(c, 404)

    def test_fit(self):
        c, out, _ = self.post("/api/fit", {"doc": H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear"}]), "fit": "f1", "n": 50})
        self.assertEqual(c, 200)
        f = out["fit"]
        self.assertEqual([p["name"] for p in f["params"]], ["a", "b"])
        self.assertEqual(len(f["curve"]["x"]), 50)
        self.assertEqual(len(f["residuals"]["r"]), 40)
        self.assertEqual(len(f["curve"]["conf"]), 2)

    def test_fit_not_found(self):
        c, out, _ = self.post("/api/fit", {"doc": H.simple_doc(), "fit": "zz"})
        self.assertEqual(c, 400)
        self.assertEqual(out["error_en"], "Fit not found.")

    def test_formula_check(self):
        c, out, _ = self.post("/api/formula/check", {"formula": "a * sin(x)"})
        self.assertEqual((c, out["ok"], out["names"]), (200, True, ["a", "x"]))
        c, out, _ = self.post("/api/formula/check", {"formula": "__import__('os')"})
        self.assertEqual(c, 200)
        self.assertFalse(out["ok"])
        self.assertTrue(out["error_en"])

    def test_parse_paste(self):
        c, out, _ = self.post("/api/table/parse", {"text": "t [s]\tF [N]\n1\t2,5\n2\t3,5\n3\t4,5\n", "name": "Paste"})
        self.assertEqual(c, 200, out)
        t = out["table"]
        self.assertEqual([x["name"] for x in t["columns"]], ["t", "F"])
        self.assertEqual(t["columns"][1]["unit"], "N")
        self.assertEqual(t["columns"][1]["values"], [2.5, 3.5, 4.5])

    def test_parse_text_column(self):
        c, out, _ = self.post("/api/table/parse", {"text": "Probe;Wert\nA;1.5\nB;2.5\nC;3.5\n"})
        self.assertEqual(c, 200, out)
        cols = out["table"]["columns"]
        self.assertEqual(cols[0]["dtype"], "text")
        self.assertEqual(cols[0]["values"], ["A", "B", "C"])
        self.assertEqual(cols[1]["values"], [1.5, 2.5, 3.5])

    def test_parse_one_column(self):
        c, out, _ = self.post("/api/table/parse", {"text": "Wert A\n0,5\n2,5\n3,5\n"})
        self.assertEqual(c, 200, out)
        col = out["table"]["columns"]
        self.assertEqual([x["name"] for x in col], ["Wert A"])
        self.assertEqual(col[0]["values"], [0.5, 2.5, 3.5])

    def test_parse_comma_lines_without_header_warn(self):
        c, out, _ = self.post("/api/table/parse", {"text": "1,5\n2,5\n3,5\n"})
        self.assertEqual(c, 200, out)
        self.assertEqual(len(out["table"]["columns"]), 2)
        self.assertTrue(any("decimal" in w["en"] for w in out["warnings"]))
        c, out, _ = self.post("/api/table/parse", {"text": "1,5\n2,5\n3,5\n", "decimal": ","})
        self.assertEqual(c, 200, out)
        self.assertEqual(out["table"]["columns"][0]["values"], [1.5, 2.5, 3.5])
        self.assertEqual(out["warnings"], [])

    def test_parse_comma_csv_with_header_stays_two_columns(self):
        c, out, _ = self.post("/api/table/parse", {"text": "x,y\n1,5\n2,5\n3,5\n"})
        self.assertEqual(c, 200, out)
        self.assertEqual([k["name"] for k in out["table"]["columns"]], ["x", "y"])
        self.assertEqual(out["warnings"], [])

    def test_parse_text_column_with_unit_and_comma(self):
        c, out, _ = self.post("/api/table/parse", {"text": "Probe;F [N]\nA;1,5\nB;2,5\nC;3,5\n"})
        self.assertEqual(c, 200, out)
        cols = out["table"]["columns"]
        self.assertEqual(cols[1]["unit"], "N")
        self.assertEqual(cols[1]["values"], [1.5, 2.5, 3.5])

    def test_parse_empty(self):
        c, out, _ = self.post("/api/table/parse", {"text": "  "})
        self.assertEqual(c, 400)
        self.assertTrue(out["error_en"])

    def test_parse_csv_upload(self):
        c, out, _ = self.post("/api/table/parse?name=daten.csv", raw="x,y\n1,2\n3,4\n5,6\n".encode(), ctype="text/csv")
        self.assertEqual(c, 200, out)
        self.assertEqual(out["table"]["name"], "daten")
        self.assertEqual(out["table"]["columns"][1]["values"], [2.0, 4.0, 6.0])

    def test_parse_xlsx(self):
        import io

        import openpyxl
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Blatt"
        for r in (["Zeit [s]", "Probe", "F [N]"], [1, "A", 2.5], [2, "B", 3.5]):
            ws.append(r)
        wb.create_sheet("Zwei").append([1, 2])
        buf = io.BytesIO()
        wb.save(buf)
        c, out, _ = self.post("/api/table/parse?name=m.xlsx", raw=buf.getvalue(), ctype="application/octet-stream")
        self.assertEqual(c, 200, out)
        t = out["table"]
        self.assertEqual(t["sheets"], ["Blatt", "Zwei"])
        self.assertEqual([x["dtype"] for x in t["columns"]], ["number", "text", "number"])
        self.assertEqual(t["columns"][2]["unit"], "N")
        c, out, _ = self.post("/api/table/parse", {"base64": base64.b64encode(buf.getvalue()).decode(), "name": "m.xlsx", "sheet": "Zwei"})
        self.assertEqual(c, 200, out)
        self.assertEqual(out["table"]["sheet"], "Zwei")

    def test_broken_xlsx(self):
        c, out, _ = self.post("/api/table/parse?name=m.xlsx", raw=b"not a workbook", ctype="application/octet-stream")
        self.assertEqual(c, 400)
        self.assertTrue(out["error_en"])

    def test_table_preview_and_resolve(self):
        raw = H.simple_doc()
        raw["tables"][0]["derived"] = [{"key": "d", "name": "D", "formula": "y + 1"}]
        c, out, _ = self.post("/api/table/preview", {"doc": raw, "table": "t1", "r0": 2, "r1": 5})
        self.assertEqual(c, 200)
        self.assertEqual(len(out["values"]["d"]), 3)
        c, out, _ = self.post("/api/tables/resolve", {"doc": raw})
        self.assertEqual(out["tables"]["t1"]["rows"], 40)
        self.assertTrue(any(k["key"] == "d" for k in out["tables"]["t1"]["columns"]))

    def test_export_download(self):
        for fmt, magic in (("pdf", b"%PDF"), ("png", b"\x89PNG"), ("svg", b"<?xml"), ("eps", b"%!PS")):
            with self.subTest(fmt):
                c, out, h = self.post("/api/export", {"doc": H.simple_doc(), "format": fmt, "dpi": 60})
                self.assertEqual(c, 200)
                self.assertTrue(out.startswith(magic))
                self.assertIn("attachment", h["Content-Disposition"])

    def test_export_inline_py(self):
        c, out, _ = self.post("/api/export", {"doc": H.simple_doc(), "format": "py", "inline": True})
        self.assertEqual(c, 200)
        text = base64.b64decode(out["base64"]).decode("utf-8")
        self.assertIn("import matplotlib", text)
        self.assertTrue(out["name"].endswith(".py"))

    def test_export_template(self):
        c, out, _ = self.post("/api/export", {"doc": H.simple_doc(), "format": "template", "inline": True})
        self.assertEqual(c, 200)
        tpl = json.loads(base64.b64decode(out["base64"]))
        self.assertNotIn("values", tpl["tables"][0]["columns"][0])

    def test_script_flow(self):
        code = "results['v'] = 5"
        doc = {**H.simple_doc(), "script": {"mode": "after", "code": code}}
        _, chk, _ = self.post("/api/script/check", {"code": code})
        self.assertFalse(chk["approved"])
        _, run, _ = self.post("/api/script/run", {"doc": doc})
        self.assertFalse(run["ok"])
        self.assertTrue(run["error_en"])
        _, app, _ = self.post("/api/script/approve", {"code": code})
        self.assertTrue(app["approved"])
        _, run, _ = self.post("/api/script/run", {"doc": doc})
        self.assertTrue(run["ok"], run)
        self.assertEqual(run["values"], {"v": 5})
        _, rev, _ = self.post("/api/script/revoke", {"code": code})
        self.assertFalse(rev["approved"])

    def test_bundle_and_rebuild_routes(self):
        c, b, _ = self.post("/api/bundle", {"doc": H.simple_doc(), "lang": "de"})
        self.assertEqual(c, 200)
        self.assertEqual(b["module"], "diagramme")
        c, again, _ = self.post("/api/bundle/rebuild", {"source": b["source"]})
        self.assertEqual(c, 200)
        self.assertEqual(again["files"]["fig/plot.png"], b["files"]["fig/plot.png"])

    def test_publish_route(self):
        c, out, _ = self.post("/api/publish", {"doc": H.simple_doc(), "table": "t1", "title": "Neu"})
        self.assertEqual(c, 200, out)
        self.assertEqual(out["version"], 1)
        c, listing, _ = self.post("/api/env/datasets", {})
        self.assertEqual(c, 200)
        self.assertTrue(any(d["id"] == out["share"] for d in listing["datasets"]))

    def test_env_routes(self):
        c, out, _ = self.post("/api/env/open", {})
        self.assertEqual(c, 200)
        c, _, _ = self.post("/api/env/client", {"client": {"doc": H.simple_doc(), "report": {"doc": H.simple_doc()}}})
        self.assertEqual(c, 200)
        c, env, _ = self.post("/api/env/info", {})
        self.assertEqual(c, 200)
        c, b, _ = self.post("/api/env/bundle", {"env": V.STATE.envs.eid, "lang": "en"})
        self.assertEqual(c, 200, b)
        self.assertEqual(b["lang"], "en")
        self.assertEqual(b["origin"]["module"], "diagramme")

    def test_foreign_origin_is_refused(self):
        req = urllib.request.Request(self.url("/api/render"), data=b"{}", method="POST",
                                     headers={"Content-Type": "application/json", "Origin": "https://example.com"})
        with self.assertRaises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=20)
        self.assertEqual(e.exception.code, 403)

    def test_fit_points_name_the_rows_left_out(self):
        doc = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear", "omit": [3, 7]}])
        c, out, _ = self.post("/api/fit/points", {"doc": doc, "fit": "f1"})
        self.assertEqual(c, 200, out)
        self.assertEqual((out["fit"], out["layer"], out["panel"]), ("f1", "l1", "p1"))
        self.assertEqual(len(out["x"]), len(out["rows"]))
        self.assertEqual(len(out["y"]), len(out["rows"]))
        left = [r for r, o in zip(out["rows"], out["omitted"]) if o]
        self.assertEqual(left, [3, 7])
        c, out, _ = self.post("/api/fit/points", {"doc": doc, "fit": "nope"})
        self.assertEqual(c, 400, out)

    def test_bundle_route_answers_the_values_view(self):
        doc = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear"}])
        c, b, _ = self.post("/api/bundle", {"doc": doc, "lang": "en", "preview": {"item": "@values", "svg": False, "dpi": 72}})
        self.assertEqual(c, 200, b)
        keys = {v["key"] for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertIn("fit-f1-a", keys)
        self.assertEqual([k for k in b["files"] if k.startswith("fig/")], [])


class ModuleFiles(unittest.TestCase):
    def test_module_json(self):
        m = json.loads((ROOT / "module.json").read_text(encoding="utf-8"))
        self.assertEqual((m["id"], m["name"], m["name_en"], m["order"], m["status"]), ("diagramme", "Diagramme", "Graphs", 16, "ready"))
        self.assertIn("-m", m["runtime"]["args"])

    def test_requirements_add_nothing_new(self):
        names = {ln.split(">")[0].split("=")[0].strip() for ln in (ROOT / "requirements.txt").read_text().splitlines() if ln.strip()}
        self.assertEqual(names, {"numpy", "matplotlib", "openpyxl"})

    def test_no_scipy_at_run_time(self):
        for p in (ROOT / "diagramme").glob("*.py"):
            text = p.read_text(encoding="utf-8")
            self.assertNotIn("import scipy", text, p.name)
            self.assertNotIn("from scipy", text, p.name)

    def test_no_import_from_other_modules(self):
        import re
        others = {d.name for d in (ROOT.parent).iterdir() if d.is_dir() and d.name != "diagramme"}
        for p in (ROOT / "diagramme").glob("*.py"):
            for m in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_]\w*)", p.read_text(encoding="utf-8"), re.M):
                self.assertNotIn(m.group(1), others, p.name)

    def test_no_eval_of_document_text(self):
        for p in (ROOT / "diagramme").glob("*.py"):
            if p.name == "runner.py":                  # the approved script
                continue
            text = p.read_text(encoding="utf-8")
            self.assertNotRegex(text, r"(?<![\w.])eval\(", p.name)
            self.assertNotRegex(text, r"(?<![\w.])exec\(", p.name)
            self.assertNotRegex(text, r"(?m)^\s*(?:import|from)\s+c?pickle", p.name)


if __name__ == "__main__":
    unittest.main()
