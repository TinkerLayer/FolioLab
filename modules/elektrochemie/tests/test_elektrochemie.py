"""Modul Elektrochemie (EC-10): Werkzeug, Bericht, Server und Übernahme aus dem Werkstoffe-Werkzeug.

Nur synthetische Dateien (labechem.synth). Die Rechnung steht in der SDK und ist dieselbe wie im Werkstoffe-Werkzeug
"Elektrochemie"; ``ParityTest`` prüft, dass beide Wege dieselben Werte mit denselben Schlüsseln liefern.

Start:  python -m unittest discover -s tests   (im Ordner modules/elektrochemie)
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[2] / "sdk" / "python"
sys.path[:0] = [str(HERE.parent), str(SDK)]

from labechem import synth                       # noqa: E402
from labproject import ModuleEnvs                # noqa: E402

from echem import bundle as B                    # noqa: E402
from echem import server as S                    # noqa: E402
from echem import takeover as TK                 # noqa: E402
from echem import tools as T                     # noqa: E402

SECTIONS = [{"tool": t, "req": q} for t, q in synth.CASES + [synth.POLAR, synth.RDE]]


def ctx_items() -> dict:
    out = {}
    for iid, it in synth.items().items():
        text, info = S.parse_item(it["obj"].encode("utf-8"), it["name"])
        out[iid] = {"kind": "table", "name": it["name"], "obj": text, "info": info}
    return out


def values_of(b: dict) -> dict:
    return {v["key"]: v for it in b["items"] if it.get("kind") == "values" for v in it["values"]}


class NoSuiteEnv(unittest.TestCase):
    """Eigener Suite-Ordner je Test (FOLIO_SUITE_DIR des Hubs gilt hier nicht)."""

    def setUp(self):
        env = os.environ.pop("FOLIO_SUITE_DIR", None)
        if env:
            self.addCleanup(os.environ.__setitem__, "FOLIO_SUITE_DIR", env)


class ToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx = T.Ctx(ctx_items())
        cls.r = [T.run(s["tool"], dict(s["req"]), cls.ctx) for s in SECTIONS]

    def test_files_are_read_with_their_technique(self):
        self.assertEqual([it["info"]["kind"] for it in self.ctx.items.values()], ["cv", "eis", "cycler", "ca", "cv"])
        self.assertEqual([r["mode"] for r in self.r], ["cv", "eis", "zyklen", "ca", "polar", "cv"])

    def test_every_view_names_its_sources(self):
        info = [sorted(r["views_info"]) for r in self.r]
        self.assertEqual(info, [["cv", "rs"], ["bode", "nyquist"], ["dqdv", "zyklen"], ["cottrell"], ["leistung", "polar"],
                                ["cv", "kl", "levich", "rs"]])
        for r in self.r:
            have = {x["key"] for x in r.get("refs") or []}
            for v in r["views_info"].values():
                self.assertLessEqual(set(v["keys"]), have)

    def test_errors_are_readable(self):
        with self.assertRaises(T.ToolError):
            T.run("elektrochemie", {"item": "e1", "mode": "eis"}, self.ctx)
        with self.assertRaises(LookupError):
            T.run("korrosion", {}, self.ctx)

    def test_unreadable_file_is_refused_on_load(self):
        with self.assertRaises(ValueError):
            S.parse_item(b"nur Text ohne Zahlen\n", "leer.txt")


class ReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = ctx_items()
        cls.b = B.build({"sections": SECTIONS, "lang": "de", "include": {"figures": False}}, T.Ctx(cls.items), {})

    def test_values_keep_the_keys_of_the_werkstoffe_tool(self):
        self.assertLessEqual({"elektrochemie-Epa", "elektrochemie-rsD", "elektrochemie2-Rct-R1", "elektrochemie2-p-Q1-alpha",
                              "elektrochemie3-loss", "elektrochemie3-c1-ce", "elektrochemie4-D",
                              "elektrochemie6-levD", "elektrochemie6-klIk"}, set(values_of(self.b)))
        self.assertEqual(self.b["module"], "elektrochemie")

    def test_every_value_says_how_it_was_obtained(self):
        for k, v in values_of(self.b).items():
            self.assertTrue(v.get("kind") or v.get("eq"), k)
            self.assertTrue(v.get("group"), k)

    def test_sources_are_cited(self):
        text = json.dumps(self.b)
        for key in ("bard", "orazem2008", "hsu2001", "kim1995"):
            self.assertIn(key, text)

    def test_every_figure_has_its_points_as_data(self):
        """IN-4: each figure's points are a data item next to it, so they reach the export and Diagramme."""
        data = {it["id"]: it for it in self.b["items"] if it.get("kind") == "data"}
        for tail in ("cv-daten", "rs-daten", "eis-daten", "zyklen-daten", "dqdv-charge", "cottrell-daten",
                     "polar-daten", "leistung-daten", "levich-daten", "kl-daten"):
            hit = [d for i, d in data.items() if i.endswith(tail)]
            self.assertTrue(hit, tail)
            self.assertGreater(hit[0]["rows"], 1, tail)
            self.assertTrue(hit[0]["plot"].get("x") and hit[0]["labels"], tail)

    def test_figures_in_english(self):
        b = B.build({"sections": SECTIONS[:1], "lang": "en"}, T.Ctx(self.items), {})
        figs = [it for it in b["items"] if it.get("kind") == "figure"]
        self.assertTrue(figs)
        self.assertIn("voltammogram", json.dumps(figs))


class ParityTest(unittest.TestCase):
    """Dieselben Werte im Modul und im Werkstoffe-Werkzeug (alte Berichte dort, neue hier)."""

    def test_same_values_as_werkstoffe(self):
        werk = HERE.parents[1] / "werkstoffe"
        code = ("import json,sys\nfrom labechem import synth\nfrom werk import bundle as B, tools as T\n"
                "s=[{'tool':t,'req':q} for t,q in synth.CASES+[synth.POLAR,synth.RDE]]\n"
                "b=B.build({'sections':s,'lang':'de','include':{'figures':False}},T.Ctx(synth.items()),{})\n"
                "v={x['key']:x for it in b['items'] if it.get('kind')=='values' for x in it['values']}\n"
                "sys.stdout.write(json.dumps(v))\n")
        env = {**os.environ, "PYTHONPATH": os.pathsep.join([str(werk), str(SDK)]), "PYTHONIOENCODING": "utf-8"}
        out = subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=str(werk), env=env, capture_output=True, timeout=600)
        self.assertEqual(out.returncode, 0, out.stderr.decode("utf-8", "replace")[-2000:])
        theirs = json.loads(out.stdout.decode("utf-8"))
        ours = values_of(B.build({"sections": SECTIONS, "lang": "de", "include": {"figures": False}}, T.Ctx(ctx_items()), {}))
        self.assertEqual(sorted(ours), sorted(theirs))
        for k in ours:
            for f in ("latex", "sym", "kind", "num", "unit", "eq"):
                self.assertEqual(ours[k].get(f), theirs[k].get(f), f"{k}.{f}")


class ServerTest(NoSuiteEnv):
    @classmethod
    def setUpClass(cls):
        cls.env = os.environ.pop("FOLIO_SUITE_DIR", None)
        cls.tmp = TemporaryDirectory()
        cls.old = S.STATE
        S.STATE = S.State(Path(cls.tmp.name))
        S.STATE.envs.env_bundle = S.env_bundle
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), S.Handler)
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        S.STATE = cls.old
        cls.tmp.cleanup()
        if cls.env:
            os.environ["FOLIO_SUITE_DIR"] = cls.env

    def post(self, path, body=None, raw=None):
        data = raw if raw is not None else json.dumps(body or {}).encode()
        req = urllib.request.Request(self.base + path, data=data, method="POST")
        req.add_header("Content-Type", "application/octet-stream" if raw is not None else "application/json")
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=60) as r:
            return r.status, r.read()

    def test_meta_page_load_tool_bundle_and_refresh(self):
        code, body = self.get("/api/meta")
        meta = json.loads(body)
        self.assertEqual((code, meta["tools"]), (200, ["elektrochemie"]))
        self.assertIn("polar", meta["modes"])
        self.assertIn(".mpt", meta["accepts"])
        code, page = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn(b"labBtn", page)
        it = synth.items()["e1"]
        code, d = self.post("/api/load?name=cv.mpt", raw=it["obj"].encode("utf-8"))
        self.assertEqual((code, d["kind"], d["format"]), (200, "cv", "biologic_mpt"))
        iid = d["id"]
        req = {**synth.CASES[0][1], "item": iid}
        code, r = self.post("/api/tool/elektrochemie", req)
        self.assertEqual(code, 200, r)
        self.assertAlmostEqual(r["peaks"]["Epa"], 0.20, places=3)
        code, r = self.post("/api/tool/elektrochemie", {"item": iid, "mode": "eis"})
        self.assertEqual(code, 400)
        self.assertTrue(r.get("error"))
        code, b = self.post("/api/bundle", {"sections": [{"tool": "elektrochemie", "req": req}], "lang": "de",
                                            "include": {"figures": False}})
        self.assertEqual(code, 200, b)
        self.assertIn("elektrochemie-Epa", values_of(b))
        files = b["source"]["files"]
        self.assertEqual(len(files), 1)
        code, b2 = self.post("/api/bundle/rebuild", {"source": b["source"], "lang": "en"})
        self.assertEqual(code, 200, b2)
        self.assertEqual(values_of(b2)["elektrochemie-Epa"]["num"], values_of(b)["elektrochemie-Epa"]["num"])
        self.assertEqual(b2["lang"], "en")
        code, d = self.post("/api/load?name=leer.txt", raw=b"nichts\n")
        self.assertEqual(code, 400)

    def test_dataset_becomes_a_data_file(self):
        """IN-3: a Datenaufbereitung dataset (here in mV and mA) opens as a data file and evaluates like the file."""
        import labdataset as DSET
        from labcalc import echem_files as EF
        from labshare import Sharebox
        a = EF.arrays(EF.read(synth.items()["e1"]["obj"], "cv.mpt"))
        ds = DSET.from_columns("CV aufbereitet", [
            {"key": "u", "name": "Potential", "unit": "mV", "values": a["E"] * 1000},
            {"key": "i", "name": "Strom", "unit": "mA", "values": a["I"] * 1000},
            {"key": "note", "name": "Bemerkung", "unit": "", "dtype": "text", "values": ["x"] * len(a["E"])}])
        e = S.STATE.envs
        e.ensure()
        sid = Sharebox(e.suite, e.project).publish_dataset({"module": "datenaufbereitung", "env": "e1", "env_name": "P", "item_name": "CV"},
                                                          "CV aufbereitet", ds, ["elektrochemie"])["id"]
        code, info = self.post("/api/dataset/columns", {"id": sid})
        self.assertEqual((code, [c["key"] for c in info["columns"]]), (200, ["u", "i", "note"]), info)
        code, err = self.post("/api/dataset/file", {"id": sid, "roles": {"E": "u"}})
        self.assertEqual(code, 400, err)
        code, err = self.post("/api/dataset/file", {"id": sid, "roles": {"E": "u", "I": "fehlt"}})
        self.assertEqual(code, 400, err)
        code, d = self.post("/api/dataset/file", {"id": sid, "roles": {"E": "u", "I": "i"}})
        self.assertEqual((code, d["kind"]), (200, "cv"), d)
        code, r = self.post("/api/tool/elektrochemie", {**synth.CASES[0][1], "item": d["id"]})
        self.assertEqual(code, 200, r)
        self.assertAlmostEqual(r["peaks"]["Epa"], 0.20, places=3)               # the same as from the .mpt file
        code, err = self.post("/api/dataset/columns", {"id": "s-00000000"})
        self.assertEqual(code, 400)


class TakeoverTest(NoSuiteEnv):
    """Übernahme einer Werkstoffe-Umgebung: die Dateien und Eingaben kommen mit, in Werkstoffe ändert sich nichts."""

    def setUp(self):
        super().setUp()
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        werk = ModuleEnvs(self.out, "werkstoffe")
        it = synth.items()
        werk.ensure()
        self.eid = werk.create("Versuch 3")
        for iid in ("e1", "e2"):
            werk.remember(iid, it[iid]["obj"].encode("utf-8"), it[iid]["name"], 0, None, kind="table")
        werk.remember("x1", b"2theta;I\n10;1\n", "probe.xy", 0, None, kind="xrd")
        inp = {**synth.CASES[1][1], "item": "e2"}
        werk.set_client({"items": {"e1": {"name": "CV", "kind": "table"}, "e2": {"name": "EIS", "kind": "table", "x": 1}},
                         "extra": {"tool": "elektrochemie", "inp": {"elektrochemie": inp, "korrosion": {"item": "e1"}},
                                   "view": {"elektrochemie": "bode"}}, "sel": 1})
        self.inp = inp
        self.werk_dir = werk.suite.project_dir(werk.project) / "env" / "werkstoffe"
        self.before = self.snapshot()

    def snapshot(self):
        return {str(p.relative_to(self.werk_dir)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(self.werk_dir.rglob("*")) if p.is_file()}

    def test_lists_and_takes_over(self):
        mine = ModuleEnvs(self.out, "elektrochemie")
        c = TK.candidates(mine)
        self.assertEqual(len(c), 1)
        self.assertEqual((c[0]["id"], c[0]["name"], c[0]["item"], c[0]["last_tool"]), (self.eid, "Versuch 3", "eis.DTA", True))
        self.assertEqual(sorted(c[0]["files"]), ["cv.mpt", "eis.DTA"])         # nicht die XRD-Datei
        out = TK.take(mine, self.eid, "")
        self.assertEqual(sorted(out["files"]), ["cv.mpt", "eis.DTA"])
        self.assertEqual(mine.eid, out["env"])
        self.assertEqual(sorted(mine.items), ["e1", "e2"])
        cl = mine.client
        self.assertEqual(cl["extra"]["inp"]["elektrochemie"], self.inp)
        self.assertEqual(cl["extra"]["view"], {"elektrochemie": "bode"})
        self.assertEqual(cl["extra"]["from"], {"module": "werkstoffe", "env": self.eid})
        self.assertEqual(cl["items"]["e2"], {"name": "EIS", "kind": "table"})
        self.assertEqual(self.snapshot(), self.before)                         # Werkstoffe unverändert

        loaded = {}

        def load(iid, raw, fname, _idx, _name, _extra):
            loaded[iid] = S.parse_item(raw, fname)[1]["kind"]
        _items, errors = mine.reload(load)
        self.assertEqual((loaded, errors), ({"e1": "cv", "e2": "eis"}, []))
        r = T.run("elektrochemie", dict(self.inp), T.Ctx({k: {"kind": "table", "name": n, "obj": synth.items()[k]["obj"]}
                                                          for k, n in (("e1", "cv.mpt"), ("e2", "eis.DTA"))}))
        self.assertAlmostEqual(r["params"]["R1"] / 300.0, 1.0, places=5)

    def test_bad_ids_and_environments_without_echem(self):
        mine = ModuleEnvs(self.out, "elektrochemie")
        from labproject import EnvError
        for bad in ("../x", "", None, "nope"):
            with self.assertRaises(EnvError):
                TK.take(mine, bad)
        werk = ModuleEnvs(self.out, "werkstoffe")
        werk.ensure()
        other = werk.create("Nur XRD")
        werk.remember("x2", b"2theta;I\n10;1\n", "probe2.xy", 0, None, kind="xrd")
        self.assertEqual([c["id"] for c in TK.candidates(mine)], [self.eid])
        with self.assertRaises(EnvError):
            TK.take(mine, other)


if __name__ == "__main__":
    unittest.main()
