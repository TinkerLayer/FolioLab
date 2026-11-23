"""The report bundle: valid, with parts, values and tables, and Refresh reproduces it. Datasets bind and publish."""
import base64
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import labcompose  # noqa: E402
import labdataset as DS  # noqa: E402
import labshare  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import helpers as H  # noqa: E402
from diagramme import bundle as B  # noqa: E402
from diagramme import datasets as DT  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import export as X  # noqa: E402
from diagramme import figure as F  # noqa: E402
from diagramme import server as V  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme.messages import DiagError, Notes  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = H.TempDir()
        self.dir = self.tmp.__enter__()
        self._suite = os.environ.get("FOLIO_SUITE_DIR")
        os.environ["FOLIO_SUITE_DIR"] = str(self.dir / "suite")
        V.setup(self.dir / "out")
        self.envs = V.STATE.envs
        self.store = V.STATE.store

    def tearDown(self):
        plt.close("all")
        if self._suite is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self._suite
        self.tmp.__exit__(None, None, None)

    def full_doc(self):
        raw = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear", "label": "Gerade"}],
                           notes=[{"id": "n1", "kind": "text", "x": 2, "y": 4, "text": "Notiz"}])
        raw["panels"][0]["layers"].append({"id": "l2", "type": "scatter", "table": "t1", "x": "x", "y": "z", "hidden": True, "label": "Aus"})
        return raw

    def publish_dataset(self, y=None, title="Messung"):
        n = 30
        x = np.linspace(0, 5, n)
        vals = 1 + 2 * x if y is None else y
        flags = [{"row": 3, "code": "excluded", "excluded": True, "reason": "Test"}]
        ds = DS.from_columns(title, [{"key": "x", "name": "Weg", "unit": "mm", "values": x}, {"key": "y", "name": "Kraft", "unit": "N", "values": vals}],
                             flags=flags)
        self.envs.ensure()
        box = labshare.Sharebox(self.envs.suite, self.envs.project)
        prod = {"module": "datenaufbereitung", "env": self.envs.eid, "env_name": "x", "item": None, "item_name": None, "module_version": "1", "raw": None}
        return box, prod, box.publish_dataset(prod, title, ds, ["diagramme"])

    def dataset_doc(self, sid, mode="live", version=None):
        return {"title": "Aus Datensatz", "tables": [{"id": "t1", "name": "D", "source": {"type": "dataset", "dataset": sid, "mode": mode, "version": version},
                                                      "derived": [{"key": "d", "name": "Doppelt", "unit": "N", "formula": "y * 2"}]}],
                "panels": [{"id": "p1", "layers": [{"id": "l1", "type": "scatter", "table": "t1", "x": "x", "y": "d"}],
                            "fits": [{"id": "f1", "layer": "l1", "model": "linear"}]}]}


class Bundle(Base):
    def test_valid_bundle(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "de"})
        self.assertEqual(b["module"], "diagramme")
        kinds = [i["kind"] for i in b["items"]]
        for k in ("figure", "table", "data", "text", "values"):
            self.assertIn(k, kinds)
        fig = next(i for i in b["items"] if i["kind"] == "figure")
        self.assertTrue(base64.b64decode(b["files"][fig["file"]]).startswith(b"%PDF"))
        self.assertTrue(base64.b64decode(b["files"][fig["preview"]]).startswith(b"\x89PNG"))
        json.dumps(b, allow_nan=False)

    def test_one_part_per_layer_fit_and_note(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc()})
        fig = next(i for i in b["items"] if i["kind"] == "figure")
        ids = {p["id"]: p for p in fig["parts"]}
        self.assertEqual(set(ids), {"layer:l1", "layer:l2", "fit:f1", "note:n1"})
        self.assertTrue(ids["layer:l2"].get("off"))            # hidden in the document: offered, not drawn
        self.assertFalse(ids["layer:l1"].get("off"))

    def test_parts_switch_the_figure(self):
        n = Notes()
        doc = D.normalise(self.full_doc(), n)
        tabs = T.resolve(doc, None, n)
        with F.style_context(doc, n):
            s = F.build(doc, tabs, "de", n, show={"layer:l2"}, dpi=60)
        P = s.panels[0]
        self.assertEqual(set(P.drawn), {"l2"})
        self.assertEqual(P.fit_drawn, {})
        self.assertEqual(P.note_drawn, {})

    def test_figure_draws_into_a_composed_panel(self):
        n = Notes()
        doc = D.normalise(self.full_doc(), n)
        tabs = T.resolve(doc, None, n)

        def draw(show=None, options=None):
            with F.style_context(doc, Notes()):
                return F.build(doc, tabs, "de", Notes(), show=show, dpi=60).fig
        fig = plt.figure(figsize=(6, 3))
        sub = fig.subfigures(1, 2)[0]
        out = labcompose.draw(draw, {"layer:l1"}, {}, target=sub)
        self.assertIs(out, sub)
        self.assertTrue(sub.axes)

    def test_values_have_group_symbol_equation(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc()})
        vals = {v["key"]: v for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        for k in ("fit-f1-a", "fit-f1-b", "fit-f1-a-u", "fit-f1-b-u", "fit-f1-r2", "fit-f1-rmse", "fit-f1-aic"):
            self.assertIn(k, vals)
        a = vals["fit-f1-b"]
        self.assertTrue(a["group"])
        self.assertEqual(a["sym"], "b")
        self.assertIn("eq", a)
        self.assertIsInstance(a["num"], float)

    def test_value_matches_the_fit(self):
        raw = self.full_doc()
        n = Notes()
        doc = D.normalise(raw, n)
        tabs = T.resolve(doc, None, n)
        res = F.render(doc, None, "de", "png", 60, n, tabs=tabs)["fits"]["f1"]
        b = B.build(doc, tabs, {}, Notes(), self.store)
        vals = {v["key"]: v for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        slope = next(p for p in res["params"] if p["name"] == "b")
        self.assertAlmostEqual(vals["fit-f1-b"]["num"], slope["value"], places=9)

    def test_csv_has_the_data(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc()})
        data = next(i for i in b["items"] if i["kind"] == "data")
        csv = base64.b64decode(b["files"][data["file"]]).decode("utf-8").splitlines()
        self.assertTrue(csv[0].startswith("x,y,z,u"))
        self.assertEqual(len(csv), 41)

    def test_methods_in_both_languages(self):
        for lang, word in (("de", "Datengrundlage"), ("en", "Data:")):
            b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": lang})
            text = base64.b64decode(b["files"]["text-methodik.tex"]).decode("utf-8")
            self.assertIn(word, text)

    def test_source_holds_the_document(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc(), "styles": {"plot": {"a": 1}}})
        req = b["source"]["request"]
        self.assertEqual(req["doc"]["schema"], D.SCHEMA)
        self.assertEqual(req["styles"], {"plot": {"a": 1}})       # passed on as received

    def test_refresh_reproduces(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "de"})
        again = B.rebuild(self.envs, self.store, json.loads(json.dumps({"source": b["source"]})))
        self.assertEqual([(i["kind"], i.get("id")) for i in again["items"]], [(i["kind"], i.get("id")) for i in b["items"]])
        self.assertEqual(again["files"]["fig/plot.png"], b["files"]["fig/plot.png"])
        va = {v["key"]: v["num"] for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        vb = {v["key"]: v["num"] for it in again["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertEqual(va, vb)
        self.assertEqual(again["source"]["request"]["doc"], b["source"]["request"]["doc"])

    def test_refresh_can_change_language(self):
        b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "de"})
        en = B.rebuild(self.envs, self.store, {"source": b["source"], "lang": "en"})
        self.assertEqual(en["lang"], "en")
        self.assertIn("Data:", base64.b64decode(en["files"]["text-methodik.tex"]).decode("utf-8"))

    def test_style_preview_keeps_working(self):
        """What the hub's Customise window does: styles and a preview for one figure."""
        b = B.make(self.envs, self.store, {"doc": self.full_doc()})
        req = {"source": b["source"], "styles": {"plot": {"parts": {"fit:f1": {"hidden": True}}}}, "describe_figures": True,
               "preview": {"item": "plot"}}
        out = B.rebuild(self.envs, self.store, json.loads(json.dumps(req)))
        fig = next(i for i in out["items"] if i["kind"] == "figure")
        self.assertIn("describe", fig)

    def test_empty_document_makes_a_bundle(self):
        b = B.make(self.envs, self.store, {"doc": {}})
        self.assertTrue(any(i["kind"] == "figure" for i in b["items"]))

    def test_env_default_report(self):
        self.assertEqual(V.env_default_report([], {"doc": {"title": "x"}}, "e"), {"doc": {"title": "x"}})
        self.assertIsNone(V.env_default_report([], {}, "e"))

    def test_fit_that_fails_does_not_stop_the_bundle(self):
        raw = H.simple_doc(fits=[{"id": "f1", "layer": "l1", "model": "linear", "range": [100, 200]}])
        b = B.make(self.envs, self.store, {"doc": raw})
        self.assertTrue(b["warnings"])


class Datasets(Base):
    def test_binding_uses_excluded_rows_and_units(self):
        _, _, env = self.publish_dataset()
        n = Notes()
        doc = D.normalise(self.dataset_doc(env["id"]), n)
        tabs = T.resolve(doc, DT.loader(self.envs, None, n), n)
        tab = tabs["t1"]
        self.assertEqual(n.items, [])
        self.assertEqual(tab.n, 30)
        self.assertFalse(tab.used[3])
        self.assertEqual(tab.col("y")["unit"], "N")
        f = T.frame(tab, doc["panels"][0]["layers"][0], n)
        self.assertEqual(f.n, 29)
        np.testing.assert_allclose(tab.values("d"), tab.values("y") * 2)

    def test_values_are_not_in_the_document(self):
        _, _, env = self.publish_dataset()
        doc = D.normalise(self.dataset_doc(env["id"]))
        self.assertNotIn("values", json.dumps(doc["tables"]))

    def test_live_follows_and_pin_stays(self):
        box, prod, env = self.publish_dataset()
        x = np.linspace(0, 5, 30)
        ds2 = DS.from_columns("Messung", [{"key": "x", "name": "Weg", "unit": "mm", "values": x}, {"key": "y", "name": "Kraft", "unit": "N", "values": 5 + x}])
        env2 = box.publish_dataset(prod, "Messung", ds2, ["diagramme"], share_id=env["id"])
        self.assertEqual(env2["version"], 2)
        n = Notes()
        live = D.normalise(self.dataset_doc(env["id"], "live"))
        self.assertEqual(T.resolve(live, DT.loader(self.envs, None, n), n)["t1"].info["version"], 2)
        n = Notes()
        pin = D.normalise(self.dataset_doc(env["id"], "pin", 1))
        tab = T.resolve(pin, DT.loader(self.envs, None, n), n)["t1"]
        self.assertEqual(tab.info["version"], 1)
        self.assertTrue(tab.info["newer"])
        self.assertTrue(any("newer" in x["en"] for x in n.items))

    def test_missing_dataset_is_a_warning(self):
        n = Notes()
        doc = D.normalise(self.dataset_doc("s-nothere"), n)
        tabs = T.resolve(doc, DT.loader(self.envs, None, n), n)
        self.assertEqual(tabs["t1"].n, 0)
        self.assertTrue(n.items)

    def test_refresh_follows_live_dataset(self):
        box, prod, env = self.publish_dataset()
        b = B.make(self.envs, self.store, {"doc": self.dataset_doc(env["id"])})
        v1 = {v["key"]: v["num"] for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        x = np.linspace(0, 5, 30)
        ds2 = DS.from_columns("Messung", [{"key": "x", "name": "Weg", "unit": "mm", "values": x}, {"key": "y", "name": "Kraft", "unit": "N", "values": 1 + 3 * x}])
        box.publish_dataset(prod, "Messung", ds2, ["diagramme"], share_id=env["id"])
        again = B.rebuild(self.envs, self.store, json.loads(json.dumps({"source": b["source"]})))
        v2 = {v["key"]: v["num"] for it in again["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertAlmostEqual(v1["fit-f1-b"], 4.0, places=6)
        self.assertAlmostEqual(v2["fit-f1-b"], 6.0, places=6)

    def test_refresh_uses_the_snapshot_when_the_share_is_gone(self):
        _, _, env = self.publish_dataset()
        b = B.make(self.envs, self.store, {"doc": self.dataset_doc(env["id"])})
        self.assertIn(DT.SNAPSHOT, b["source"]["files"])
        v1 = {v["key"]: v["num"] for it in b["items"] if it["kind"] == "values" for v in it["values"]}
        # another computer: an empty project
        other = H.TempDir()
        d2 = other.__enter__()
        try:
            os.environ["FOLIO_SUITE_DIR"] = str(d2 / "suite")
            V.setup(d2 / "out")
            again = B.rebuild(V.STATE.envs, V.STATE.store, json.loads(json.dumps({"source": b["source"]})))
        finally:
            os.environ["FOLIO_SUITE_DIR"] = str(self.dir / "suite")
            V.setup(self.dir / "out")
            other.__exit__(None, None, None)
        v2 = {v["key"]: v["num"] for it in again["items"] if it["kind"] == "values" for v in it["values"]}
        self.assertAlmostEqual(v1["fit-f1-b"], v2["fit-f1-b"], places=9)
        self.assertTrue(any("not readable" in w["msg"] or "nicht lesbar" in w["msg"] for w in again["warnings"]))

    def test_publish_derived_table(self):
        _, _, env = self.publish_dataset()
        n = Notes()
        doc = D.normalise(self.dataset_doc(env["id"]), n)
        tabs = T.resolve(doc, DT.loader(self.envs, None, n), n)
        out = DT.publish(self.envs, tabs["t1"], doc["tables"][0], "Abgeleitet", None, None, "0.1.0")
        self.assertEqual(out["rows"], 30)
        self.assertIn("d", out["columns"])
        ds, e, _ = labshare.open_dataset(self.envs, "diagramme", out["share"], "live", None)
        np.testing.assert_allclose(ds.values("d"), ds.values("y") * 2)
        self.assertFalse(ds.used_mask()[3])                              # the excluded row stays excluded
        prov = ds.header["provenance"]
        self.assertEqual(prov["derived_from"]["share"], env["id"])
        self.assertTrue(any(s.get("formula") == "y * 2" for s in prov["recipe"]))
        self.assertEqual(e["producer"]["module"], "diagramme")

    def test_publish_a_new_version(self):
        n = Notes()
        doc = D.normalise(H.simple_doc(), n)
        tabs = T.resolve(doc, None, n)
        first = DT.publish(self.envs, tabs["t1"], doc["tables"][0], "Tabelle")
        second = DT.publish(self.envs, tabs["t1"], doc["tables"][0], "Tabelle", share_id=first["share"])
        self.assertEqual((first["version"], second["version"]), (1, 2))
        self.assertEqual(first["share"], second["share"])

    def test_publish_chosen_columns(self):
        n = Notes()
        doc = D.normalise(H.simple_doc(), n)
        tabs = T.resolve(doc, None, n)
        out = DT.publish(self.envs, tabs["t1"], doc["tables"][0], "Teil", ["x", "z"])
        self.assertEqual(out["columns"], ["x", "z"])
        with self.assertRaises(DiagError):
            DT.publish(self.envs, tabs["t1"], doc["tables"][0], "Leer", ["nope"])

    def test_snapshot_round_trip(self):
        _, _, env = self.publish_dataset()
        n = Notes()
        doc = D.normalise(self.dataset_doc(env["id"]), n)
        tabs = T.resolve(doc, DT.loader(self.envs, None, n), n)
        snap = DT.read_snapshots(DT.snapshot_bytes(doc, tabs))
        cols, data, used, info = DT.from_snapshot(snap["t1"])
        self.assertEqual([c["key"] for c in cols], ["x", "y"])
        np.testing.assert_allclose(data["y"], tabs["t1"].values("y"))
        self.assertFalse(used[3])
        self.assertTrue(info["snapshot"])
        self.assertEqual(DT.read_snapshots(b"garbage"), {})


class Exports(Base):
    def test_image_formats(self):
        n = Notes()
        doc = D.normalise(self.full_doc(), n)
        tabs = T.resolve(doc, None, n)
        for fmt, magic in (("png", b"\x89PNG"), ("pdf", b"%PDF"), ("eps", b"%!PS"), ("svg", b"<?xml")):
            with self.subTest(fmt):
                data = X.export(doc, tabs, fmt, "de", 80, n, self.store)
                self.assertTrue(data.startswith(magic))

    def test_json_and_template(self):
        n = Notes()
        doc = D.normalise(self.full_doc(), n)
        back = json.loads(X.export(doc, {}, "json", "de", None, n, self.store))
        self.assertEqual(D.normalise(back), doc)
        tpl = json.loads(X.export(doc, {}, "template", "de", None, n, self.store))
        self.assertNotIn("values", tpl["tables"][0]["columns"][0])

    def test_unknown_format(self):
        with self.assertRaises(DiagError):
            X.export(D.normalise({}), {}, "exe", "de", None, Notes(), self.store)

    def test_file_names_are_safe(self):
        d = D.normalise({"title": "../../evil name?"})
        name = X.file_name(d, "pdf")
        self.assertNotIn("/", name)
        self.assertNotIn("..", name.replace(".pdf", ""))
        self.assertTrue(name.endswith(".pdf"))

    def _run_standalone(self, raw):
        n = Notes()
        doc = D.normalise(raw, n)
        tabs = T.resolve(doc, None, n)
        text = X.standalone(doc, tabs, "de", n, self.store)
        self.assertNotIn("diagramme", text.split('"""')[2])                # needs no Folio Lab module
        self.assertNotIn("labstyle", text)
        work = self.dir / "sa"
        work.mkdir(exist_ok=True)
        (work / "fig.py").write_text(text, encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", "-E", "fig.py"], cwd=work, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        self.assertTrue((work / "figure.pdf").read_bytes().startswith(b"%PDF"))
        self.assertTrue((work / "figure.png").read_bytes().startswith(b"\x89PNG"))
        return text

    def test_standalone_script_runs_without_folio_lab(self):
        raw = self.full_doc()
        raw["panels"][0]["axes"] = {"y": {"scale": "log", "ticks": {"format": "fixed"}}, "x": {"secondary": {"forward": "x + 1", "inverse": "x - 1"}}}
        raw["panels"][0]["legend"] = {"loc": "below"}
        self._run_standalone(raw)

    def test_standalone_for_every_layer_type(self):
        layers = [{"id": f"l{i}", "type": t, **spec} for i, (t, spec) in enumerate(H.LAYER_CASES.items())
                  if t not in D.LAYERS_3D + D.LAYERS_POLAR + D.LAYERS_TERNARY]
        raw = H.doc_with(layers)
        raw["figure"].update(width_mm=200, height_mm=200)
        text = self._run_standalone(raw)
        self.assertNotIn("not reproducible", text)

    def test_standalone_special_panels(self):
        raw = {"tables": [H.line_table(), H.grid_table()], "figure": {"grid": {"rows": 2, "cols": 2}, "width_mm": 160, "height_mm": 120, "letters": True},
               "panels": [{"id": "a", "at": {"row": 0, "col": 0}, "layers": [{"type": "surface", **H.G}]},
                          {"id": "b", "at": {"row": 0, "col": 1}, "layers": [{"type": "polar_line", **H.T}]},
                          {"id": "c", "at": {"row": 1, "col": 0}, "layers": [{"type": "ternary_scatter", **H.XYZ}]},
                          {"id": "d", "at": {"row": 1, "col": 1}, "axes": {"y": {"break": {"from": 4, "to": 5}}},
                           "layers": [{"type": "line", **H.T}], "notes": [{"kind": "rect", "x": 2, "y": 3, "x2": 3, "y2": 4}]}]}
        text = self._run_standalone(raw)
        self.assertNotIn("not reproducible", text)

    def test_standalone_keeps_an_approved_script(self):
        raw = self.full_doc()
        raw["script"] = {"mode": "after", "code": "results['v'] = len(tables['t1']['x'])\nprint('script', results['v'])"}
        self.store.approve(raw["script"]["code"])
        n = Notes()
        doc = D.normalise(raw, n)
        tabs = T.resolve(doc, None, n)
        text = X.standalone(doc, tabs, "de", n, self.store)
        work = self.dir / "sb"
        work.mkdir()
        (work / "fig.py").write_text(text, encoding="utf-8")
        p = subprocess.run([sys.executable, "-B", "-E", "fig.py"], cwd=work, capture_output=True, text=True, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        self.assertIn("script 40", p.stdout)


class ReportView(Base):
    """What `build({view})` of the report button forwards: the Values window and the switches of the send dialog."""
    VALUES = {"item": "@values", "svg": False, "dpi": 72}

    @staticmethod
    def values(b):
        return {v["key"]: v for it in b["items"] if it["kind"] == "values" for v in it["values"]}

    @staticmethod
    def kinds(b):
        return {i["kind"] for i in b["items"]}

    def test_values_view_holds_every_value_and_draws_nothing(self):
        full = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "en"})
        with mock.patch.object(F, "build", side_effect=AssertionError("the Values window must not draw")):
            view = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "en", "preview": dict(self.VALUES)})
        a, b = self.values(full), self.values(view)
        self.assertEqual(set(a), set(b))
        for k in ("fit-f1-a", "fit-f1-a-u", "fit-f1-b", "fit-f1-r2", "fit-f1-rmse", "fit-f1-aic", "fit-f1-stat-sse", "fit-f1-stat-n", "fit-f1-corr-a-b"):
            self.assertIn(k, b)
        for k in a:
            self.assertEqual((a[k].get("num"), a[k]["text"]), (b[k].get("num"), b[k]["text"]), k)
        # the figure stays listed, as in every preview of the SDK; its files are not written
        self.assertEqual([k for k in view["files"] if k.startswith("fig/")], [])

    def test_values_view_carries_the_values_of_an_approved_script(self):
        raw = self.full_doc()
        raw["script"] = {"mode": "after", "code": "results['Anzahl'] = len(tables['t1']['x'])"}
        self.store.approve(raw["script"]["code"])
        view = B.make(self.envs, self.store, {"doc": raw, "lang": "de", "preview": dict(self.VALUES)})
        got = [v for k, v in self.values(view).items() if k.startswith("script-")]
        self.assertEqual([v.get("num") for v in got], [40])
        self.assertEqual([k for k in view["files"] if k.startswith("fig/")], [])

    def test_values_view_never_runs_an_unapproved_script(self):
        mark = self.dir / "ran.txt"
        raw = self.full_doc()
        raw["script"] = {"mode": "after", "code": f"open({str(mark)!r}, 'w').write('x')\nresults['v'] = 1"}
        view = B.make(self.envs, self.store, {"doc": raw, "lang": "en", "preview": dict(self.VALUES)})
        self.assertFalse(mark.exists())
        self.assertFalse([k for k in self.values(view) if k.startswith("script-")])
        self.assertIn("fit-f1-a", self.values(view))

    def test_include_switches(self):
        for key, kind in (("figures", "figure"), ("values", "values"), ("data", "data"), ("text", "text"), ("tables", "table")):
            b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "en", "include": {key: False}})
            self.assertNotIn(kind, self.kinds(b), key)
        b = B.make(self.envs, self.store, {"doc": self.full_doc(), "lang": "en", "include": {"figures": True}})
        self.assertIn("figure", self.kinds(b))


if __name__ == "__main__":
    unittest.main()
