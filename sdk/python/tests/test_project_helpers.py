"""F helpers: ensure_own, method_settings, ModuleEnvs.reload, open_dataset, labmeta, labtaken, labroutes."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import labdataset as DS
import labmeta
import labproject as LP
import labroutes
import labshare as SH
import labtaken
import labunc
from labcalc import uncertainty as UN

RAW = b"Zeit;Konz\nmin;mmol/L\n0;10\n5;8,1\n10;6,6\n"


class MethodSettingsTest(unittest.TestCase):
    def test_defaults_and_both_state_keys(self):
        self.assertEqual(labunc.method_settings({}), {"method": "gum", "p": 0.95, "k": None})
        self.assertEqual(labunc.method_settings(None), {"method": "gum", "p": 0.95, "k": None})
        s = {"unc_method": {"method": "mc", "p": 0.9, "k": 2}}
        self.assertEqual(labunc.method_settings(s), {"method": "mc", "p": 0.9, "k": 2.0})
        self.assertEqual(labunc.method_settings({"unc": {"method": "worst"}})["method"], "worst")
        self.assertEqual(labunc.method_settings({"method": "gauss", "p": 0.8})["p"], 0.8)        # the dict itself

    def test_unknown_method_and_unreadable_values(self):
        r = labunc.method_settings({"unc_method": {"method": "zauber", "p": "x", "k": "y"}})
        self.assertEqual(r, {"method": "gum", "p": 0.95, "k": None})
        for k in ("", 0, None):
            self.assertIsNone(labunc.method_settings({"unc_method": {"k": k}})["k"])

    def test_strict_refuses_like_the_calculation_does(self):
        for p in (0.4, 1, 1.5, -1):
            with self.assertRaisesRegex(UN.UncError, "50 und 99,9"):
                labunc.method_settings({"unc_method": {"p": p}})
        with self.assertRaises(UN.UncError):
            labunc.method_settings({"unc_method": {"k": -2}})
        self.assertEqual(labunc.method_settings({"unc_method": {"p": 0.5}})["p"], 0.5)           # lower bound is allowed

    def test_lenient_clamps_as_zugversuch_and_mikroskopie_did(self):
        self.assertEqual(labunc.method_settings({"unc_method": {"p": 1.0}}, strict=False)["p"], 0.999)
        self.assertEqual(labunc.method_settings({"unc_method": {"p": 0.2}}, strict=False)["p"], 0.5)
        self.assertEqual(labunc.method_settings({"unc_method": {"p": 0.9995}}, strict=False)["p"], 0.999)
        self.assertIsNone(labunc.method_settings({"unc_method": {"k": -3}}, strict=False)["k"])


class EnsureOwnTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop("FOLIO_SUITE_DIR", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.envs = LP.ModuleEnvs(Path(self.tmp.name), "tga")

    def tearDown(self):
        if self._old is not None:
            os.environ["FOLIO_SUITE_DIR"] = self._old
        UN.set_own_instruments([])

    def test_ok_returns_none(self):
        self.assertIsNone(labunc.ensure_own(self.envs))
        self.assertEqual(labunc.load_own(self.envs), [])

    def test_corrupt_library_is_reported_not_swallowed(self):
        self.envs.ensure()
        (self.envs.suite.root / "bibliothek.json").write_text("{kaputt", encoding="utf-8")
        import lablib
        lablib.Library.at(self.envs.suite.root)._cache = None
        msg = labunc.ensure_own(self.envs)
        self.assertIsInstance(msg, str)
        self.assertIn("bibliothek.json", msg)
        self.assertEqual(labunc.load_own(self.envs), [])               # the old function still returns a list


class ReloadTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop("FOLIO_SUITE_DIR", None)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.me = LP.ModuleEnvs(Path(self.tmp.name), "ftir")
        self.me.remember("a", b"1,2\n3,4\n", "a.csv", 0, "Probe A")
        self.me.remember("b", b"broken", "b.csv")
        self.me.remember("c", b"5,6\n", "c.csv", 2, extra_k=1)

    def tearDown(self):
        if self._old is not None:
            os.environ["FOLIO_SUITE_DIR"] = self._old

    def loader(self, iid, raw, fname, idx, name, extra):
        if raw == b"broken":
            raise ValueError("kein CSV")
        return (iid, fname, idx, name, extra)

    def test_items_and_errors(self):
        items, errors = self.me.reload(self.loader)
        self.assertEqual([i[0] for i in items], ["a", "c"])
        self.assertEqual(items[0][1:4], ("a.csv", 0, "Probe A"))
        self.assertEqual(errors, ["b.csv: kein CSV"])

    def test_missing_raw_file_is_an_error_line(self):
        rid = self.me.items["a"]["raw"]
        (self.me.envs._dir(self.me.eid) / "raw" / rid).unlink()
        items, errors = self.me.reload(self.loader)
        self.assertEqual([i[0] for i in items], ["c"])
        self.assertIn("Probe A: Rohdatei fehlt", errors)

    def test_other_exceptions_propagate_and_catch_is_configurable(self):
        def bad(*a):
            raise KeyError("x")
        with self.assertRaises(KeyError):
            self.me.reload(bad)
        items, errors = self.me.reload(bad, catch=(KeyError,))
        self.assertEqual((items, len(errors)), ([], 3))

    def test_a_restarted_process_sees_the_same(self):
        me2 = LP.ModuleEnvs(Path(self.tmp.name), "ftir")
        items, errors = me2.reload(self.loader)
        self.assertEqual(([i[0] for i in items], len(errors)), (["a", "c"], 1))


class OpenDatasetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name)
        suite = LP.Suite(t / "projects" / "_suite")
        suite.root.mkdir(parents=True)
        (suite.root / "suite.json").write_text(json.dumps(
            {"version": 1, "active": "p1", "projects": [{"id": "p1", "name": "P", "reports": [], "created": ""}]}))
        self.me = LP.ModuleEnvs(t / "out", "datenaufbereitung")
        self.me.suite = suite
        eid = self.me.create("Kinetik")
        self.me.remember("i1", RAW, "kinetik.csv")
        self.box = SH.Sharebox(suite, "p1")
        prod = {"module": "datenaufbereitung", "env": eid, "env_name": "Kinetik", "item": "i1", "item_name": "kinetik.csv"}

        def ds(vals):
            return DS.from_columns("K", [{"key": "t", "name": "Zeit", "unit": "min", "role": "x", "values": vals}],
                                   provenance={"files": [{"name": "kinetik.csv", "raw": self.me.items["i1"]["raw"],
                                                          "sha256": hashlib.sha256(RAW).hexdigest(), "ranges": ["A3:B5"]}]})
        self.e1 = self.box.publish_dataset(prod, "K", ds([0, 5, 10]), ["tga"])
        self.box.publish_dataset(prod, "K", ds([0, 5, 10, 15]), ["tga"], share_id=self.e1["id"])

    def test_live_pin_and_failure(self):
        ds, env, latest = SH.open_dataset(self.me, "tga", self.e1["id"])
        self.assertEqual((ds.rows, env["version"], latest), (4, 2, 2))
        ds, env, latest = SH.open_dataset(self.me, "tga", self.e1["id"], "pin", 1)
        self.assertEqual((ds.rows, env["version"], latest), (3, 1, 2))
        ds, env, _ = SH.open_dataset(self.me, "tga", self.e1["id"], "anything-else")
        self.assertEqual(env["version"], 2)                       # unknown mode = live
        with self.assertRaises(LP.EnvError):
            SH.open_dataset(self.me, "tga", "no-such-share")


class LabmetaTest(unittest.TestCase):
    def test_versions_come_from_module_json(self):
        root = Path(__file__).resolve().parents[3] / "modules"
        for m in ("tga", "ftir", "zugversuch"):
            want = json.loads((root / m / "module.json").read_text(encoding="utf-8"))["version"]
            self.assertEqual(labmeta.version(m), want)
        self.assertEqual(labmeta.version("nope"), "0.0.0")
        self.assertEqual(labmeta.version("nope", default="?"), "?")
        self.assertEqual(labmeta.name("nope"), "nope")
        self.assertTrue(labmeta.name("tga"))


class LabtakenTest(unittest.TestCase):
    def test_identical_to_the_module_copies_and_guards_units(self):
        root = Path(__file__).resolve().parents[3] / "modules"
        copies = [root / "ftir" / "ftir" / "taken.py", root / "tga" / "tga" / "taken.py"]
        mine = Path(labtaken.__file__).read_text(encoding="utf-8").split("MARK = ", 1)[1]
        for c in copies:
            if c.exists():                                       # the module copies go once the modules have migrated
                self.assertEqual(c.read_text(encoding="utf-8").split("MARK = ", 1)[1], mine, c)

    def test_mixing_gpa_and_mpa_is_refused(self):
        variables = {"E_idx": {"value": 70.0, "unit": "GPa", "ext": True, "from": "Projektindex Zugversuch"},
                     "s": {"value": 200.0, "unit": "MPa"}}
        rows = [{"sym": "r", "expr": "E_idx + s", "value": 270.0, "unit": ""}]
        out = labtaken.guard(rows, variables)
        self.assertIsNone(out[0]["value"])
        self.assertIn("convert", out[0]["error"])
        ok = [{"sym": "r", "expr": "convert(E_idx, \"GPa\", \"MPa\") + s", "value": 70200.0, "unit": "MPa"}]
        self.assertEqual(labtaken.guard(ok, variables)[0]["value"], 70200.0)


class EquationsRouteTest(unittest.TestCase):
    def setUp(self):
        import lablib
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.view = lablib.Library(Path(self.tmp.name)).view("equation", "tga")

    def test_save_list_delete_export(self):
        r = labroutes.equations(self.view, "save", {"item": {"sym": "ratio", "expr": "a / b", "label": "Verhältnis"}},
                                reserved=("a", "b"))
        self.assertEqual(r["item"]["sym"], "ratio")
        iid = r["item"]["id"]
        self.assertEqual(len(labroutes.equations(self.view, "list", {})["items"]), 1)
        out = labroutes.equations(self.view, "save", {"item": {"id": iid, "sym": "ratio", "expr": "a * b"}}, reserved=())
        self.assertEqual(out["items"][0]["expr"], "a * b")
        self.assertEqual(len(out["items"]), 1)
        ex = labroutes.equations(self.view, "export", {})
        self.assertEqual(ex["filename"], "eigene_gleichungen.json")
        self.assertEqual(json.loads(ex["text"])["items"][0]["sym"], "ratio")
        self.assertEqual(labroutes.equations(self.view, "delete", {"id": iid})["items"], [])

    def test_refusals_and_error_class(self):
        class MyErr(Exception):
            pass
        for item, frag in (({}, "leer"), ({"sym": "A", "expr": "1"}, "Messwert"), ({"sym": "pi", "expr": "1"}, "Konstante"),
                           ({"sym": "x", "expr": "1", "source": {"type": "article", "doi": "bad"}}, "Quelle")):
            with self.assertRaisesRegex(ValueError, frag):
                labroutes.equations(self.view, "save", {"item": item}, reserved=("A",))
            with self.assertRaisesRegex(MyErr, frag):
                labroutes.equations(self.view, "save", {"item": item}, reserved=("A",), error=MyErr)
        with self.assertRaises(LookupError):
            labroutes.equations(self.view, "bogus", {})

    def test_import_applies_the_same_checks(self):
        rows = [{"sym": "good", "expr": "1 + 1"}, {"sym": "A", "expr": "2"}, {"sym": "pi", "expr": "3"},
                {"sym": "s2", "expr": "4", "source": {"type": "article", "doi": "bad"}},
                {"sym": "with_src", "expr": "5", "source": {"type": "article", "title": "T", "container": "J"}}]
        r = labroutes.equations(self.view, "import", {"data": {"items": rows}}, reserved=("A",))
        self.assertEqual(r["added"], 2)
        self.assertEqual(sorted(x["sym"] for x in r["items"]), ["good", "with_src"])
        self.assertEqual(len(r["skipped"]), 3)
        self.assertTrue(any(s.startswith("A: ") and "Messwert" in s for s in r["skipped"]))
        self.assertTrue(any("Quelle" in s for s in r["skipped"]))

    def test_own_import_generic(self):
        import lablib
        view = lablib.Library(Path(self.tmp.name) / "b").view("unit")
        called = []

        def check(x):
            if not x.get("symbol"):
                raise ValueError("Symbol fehlt")
            return x
        r = labroutes.own_import(view, {"data": [{"symbol": "q"}, {"name": "n"}]}, validate=check,
                                 rebuild=lambda: called.append(1))
        self.assertEqual((r["added"], r["skipped"], called), (1, ["n: Symbol fehlt"], [1]))
        with self.assertRaises(ValueError):
            labroutes.own_import(view, {"data": "text"}, validate=check)


if __name__ == "__main__":
    unittest.main()
