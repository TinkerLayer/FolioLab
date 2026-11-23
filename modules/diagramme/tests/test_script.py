"""Scripts run only with approval. The proof is a marker file the script would write: it must not appear."""
import base64
import json
import os
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import helpers as H  # noqa: E402
from diagramme import bundle as B  # noqa: E402
from diagramme import doc as D  # noqa: E402
from diagramme import export as X  # noqa: E402
from diagramme import script as SC  # noqa: E402
from diagramme import server as V  # noqa: E402
from diagramme import tables as T  # noqa: E402
from diagramme.messages import Notes, ScriptError  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = H.TempDir()
        self.dir = self.tmp.__enter__()
        self._suite = os.environ.get("FOLIO_SUITE_DIR")
        os.environ["FOLIO_SUITE_DIR"] = str(self.dir / "suite")
        V.setup(self.dir / "out")
        self.store = V.STATE.store
        self.marker = self.dir / "ran.txt"
        SC._CACHE.clear()

    def tearDown(self):
        if self._suite is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self._suite
        self.tmp.__exit__(None, None, None)

    def code(self, extra=""):
        return f"open({str(self.marker)!r}, 'w').write('x')\nresults['n'] = 42\n{extra}"

    def doc(self, code=None, mode="after"):
        raw = H.simple_doc()
        raw["script"] = {"mode": mode, "code": code if code is not None else self.code()}
        n = Notes()
        d = D.normalise(raw, n)
        return d, T.resolve(d, None, n)

    def assertNotRun(self):
        self.assertFalse(self.marker.exists(), "the unapproved script ran")


class Store(Base):
    def test_digest_ignores_line_endings_only(self):
        self.assertEqual(SC.digest("a\r\nb"), SC.digest("a\nb"))
        self.assertNotEqual(SC.digest("a"), SC.digest("a "))

    def test_approve_and_revoke(self):
        self.assertFalse(self.store.approved("x = 1"))
        self.store.approve("x = 1")
        self.assertTrue(self.store.approved("x = 1"))
        self.assertFalse(self.store.approved("x = 2"))
        self.assertTrue(SC.Store(self.dir / "out").approved("x = 1"))     # survives a restart
        self.store.revoke("x = 1")
        self.assertFalse(self.store.approved("x = 1"))

    def test_store_lies_in_the_module_folder_not_in_a_project(self):
        self.store.approve("x = 1")
        self.assertEqual(self.store.path.parent, self.dir / "out")
        self.assertTrue(self.store.path.exists())

    def test_empty_script_cannot_be_approved(self):
        with self.assertRaises(ScriptError):
            self.store.approve("   ")
        self.assertFalse(self.store.approved(""))

    def test_broken_store_means_nothing_approved(self):
        self.store.approve("x = 1")
        self.store.path.write_text("{not json", encoding="utf-8")
        self.assertFalse(self.store.approved("x = 1"))

    def test_check_only_parses(self):
        out = SC.check(self.store, "import os\nos.system('nothing')")
        self.assertTrue(out["syntax"]["ok"])
        self.assertFalse(out["approved"])
        out = SC.check(self.store, "def (:")
        self.assertFalse(out["syntax"]["ok"])
        out = SC.check(self.store, self.code())
        self.assertNotRun()


class Unapproved(Base):
    def test_run_refuses(self):
        d, tabs = self.doc()
        with self.assertRaises(ScriptError):
            SC.run(self.store, d, tabs)
        self.assertNotRun()

    def test_a_document_cannot_bring_its_own_approval(self):
        raw = H.simple_doc()
        code = self.code()
        raw["script"] = {"mode": "after", "code": code, "approved": True, "sha256": SC.digest(code)}
        raw["approved_scripts"] = [SC.digest(code)]
        d = D.normalise(raw)
        self.assertEqual(set(d["script"]), {"mode", "code"})
        self.assertFalse(self.store.approved(code))

    def test_changed_text_needs_a_new_approval(self):
        code = self.code()
        self.store.approve(code + "# ok")
        d, tabs = self.doc(code)
        with self.assertRaises(ScriptError):
            SC.run(self.store, d, tabs)
        self.assertNotRun()

    def test_render_route(self):
        for mode in ("after", "only"):
            with self.subTest(mode):
                d, _ = self.doc(mode=mode)
                out = V.render_route({"doc": d})
                self.assertNotRun()
                self.assertEqual(out["script"]["state"], "refused")
                self.assertTrue(any("not approved" in w["en"] for w in out["warnings"]))
                self.assertTrue(base64.b64decode(out["image"]).startswith(b"\x89PNG"))

    def test_script_route_run(self):
        d, _ = self.doc()
        out = V.script_route("run", {"doc": d})
        self.assertFalse(out["ok"])
        self.assertFalse(out["approved"])
        self.assertNotRun()

    def test_export_every_format(self):
        d, tabs = self.doc()
        for fmt in X.MIME:
            with self.subTest(fmt):
                n = Notes()
                X.export(d, tabs, fmt, "de", 60, n, self.store)
                self.assertNotRun()

    def test_standalone_script_leaves_it_out(self):
        d, tabs = self.doc()
        text = X.standalone(d, tabs, "de", Notes(), self.store)
        self.assertNotIn(str(self.marker), text)
        self.assertIn("not approved", text)

    def test_bundle(self):
        d, tabs = self.doc()
        n = Notes()
        b = B.build(d, tabs, {"doc": d}, n, self.store)
        self.assertNotRun()
        self.assertTrue(any("not approved" in w["msg"].lower() or "nicht freigegeben" in w["msg"] for w in b["warnings"]))
        self.assertIn("fig/plot.pdf", b["files"])

    def test_bundle_of_stored_environment(self):
        d, _ = self.doc()
        b = V.STATE.envs.env_bundle([], {"doc": d}, "de")
        self.assertNotRun()
        self.assertTrue(b["warnings"])

    def test_rebuild_keeps_the_stored_figure_with_a_warning(self):
        code = self.code("import matplotlib.pyplot as plt\nfig.axes[0].set_title('FROM SCRIPT')")
        self.store.approve(code)
        d, tabs = self.doc(code)
        first = B.build(d, tabs, {"doc": d, "lang": "en"}, Notes(), self.store)
        self.assertTrue(self.marker.exists())               # approved here
        self.marker.unlink()
        stored_pdf = first["files"]["fig/plot.pdf"]
        stored_png = first["files"]["fig/plot.png"]
        # on another machine, or after the approval was withdrawn
        self.store.revoke(code)
        SC._CACHE.clear()
        again = B.rebuild(V.STATE.envs, self.store, json.loads(json.dumps({"source": first["source"], "lang": "en"})))
        self.assertNotRun()
        self.assertEqual(again["files"]["fig/plot.pdf"], stored_pdf)
        self.assertEqual(again["files"]["fig/plot.png"], stored_png)
        self.assertTrue(any("not approved" in w["msg"] for w in again["warnings"]))
        self.assertTrue(any("drawn last" in w["msg"] for w in again["warnings"]))
        # and the figure is still there on the next Refresh, with the script's numbers
        third = B.rebuild(V.STATE.envs, self.store, json.loads(json.dumps({"source": again["source"], "lang": "en"})))
        self.assertNotRun()
        self.assertEqual(third["files"]["fig/plot.pdf"], stored_pdf)
        keys = [v["key"] for it in third["items"] if it["kind"] == "values" for v in it["values"]]
        self.assertIn("script-n", keys)

    def test_rebuild_of_a_foreign_bundle_without_stored_figure(self):
        d, tabs = self.doc()
        src = {"request": {"doc": d}, "files": {}}
        out = B.rebuild(V.STATE.envs, self.store, {"source": src})
        self.assertNotRun()
        self.assertIn("fig/plot.pdf", out["files"])
        self.assertTrue(any("without the script" in w["msg"] or "ohne Skript" in w["msg"] for w in out["warnings"]))


class Approved(Base):
    def test_runs_and_returns_values(self):
        code = self.code("results['arr'] = np.arange(3)\nresults['t'] = 'ok'\nprint('hallo')")
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs, formats=("png", "pdf", "svg"))
        self.assertTrue(out["ok"], out["error"] + out["traceback"])
        self.assertTrue(self.marker.exists())
        self.assertEqual(out["values"]["n"], 42)
        self.assertEqual(out["values"]["arr"], [0, 1, 2])
        self.assertEqual(out["values"]["t"], "ok")
        self.assertIn("hallo", out["stdout"])
        self.assertTrue(out["files"]["png"].startswith(b"\x89PNG"))
        self.assertTrue(out["files"]["pdf"].startswith(b"%PDF"))
        self.assertIn(b"<svg", out["files"]["svg"][:2000])

    def test_after_gets_the_figure_and_tables(self):
        code = ("results['n_axes'] = len(axes)\nax = axes['p1']\nresults['xlabel'] = ax.get_xlabel()\n"
                "results['rows'] = len(tables['t1']['x'])\nresults['lines'] = len(ax.lines)\nax.axhline(3)\n")
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertTrue(out["ok"], out["traceback"])
        self.assertEqual(out["values"], {"n_axes": 1, "xlabel": "Zeit [s]", "rows": 40, "lines": 1})

    def test_only_mode_starts_empty(self):
        code = "results['axes'] = len(fig.axes)\nax = fig.add_subplot()\nax.plot(tables['t1']['x'], tables['t1']['y'])\n"
        self.store.approve(code)
        d, tabs = self.doc(code, "only")
        out = SC.run(self.store, d, tabs)
        self.assertTrue(out["ok"], out["traceback"])
        self.assertEqual(out["values"]["axes"], 0)

    def test_timeout_kills_it(self):
        code = "import time\ntime.sleep(60)\n"
        self.store.approve(code)
        d, tabs = self.doc(code)
        t0 = time.time()
        out = SC.run(self.store, d, tabs, timeout=2.0)
        self.assertTrue(out["timed_out"])
        self.assertFalse(out["ok"])
        self.assertLess(time.time() - t0, 25)

    def test_error_comes_back(self):
        code = "raise RuntimeError('kaputt')"
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertFalse(out["ok"])
        self.assertIn("kaputt", out["error"])
        self.assertIn("RuntimeError", out["traceback"])

    def test_sys_exit_is_a_failure_not_a_hang(self):
        code = "import sys\nsys.exit(3)"
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertFalse(out["ok"])

    def test_working_folder_is_empty_and_temporary(self):
        code = "import os\nresults['cwd'] = os.getcwd()\nresults['files'] = os.listdir('.')\n"
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertTrue(out["ok"], out["traceback"])
        self.assertEqual(out["values"]["files"], [])
        self.assertFalse(Path(out["values"]["cwd"]).exists())          # removed afterwards

    def test_output_is_capped(self):
        code = "print('y' * 5000000)"
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertLessEqual(len(out["stdout"]), SC.MAX_OUTPUT)

    def test_only_json_values_come_back(self):
        code = "class A: pass\nresults['obj'] = A()\nresults['big'] = float('inf')\nresults['d'] = {'k': [1, 2]}\n"
        self.store.approve(code)
        d, tabs = self.doc(code)
        out = SC.run(self.store, d, tabs)
        self.assertTrue(out["ok"], out["traceback"])
        self.assertIsInstance(out["values"]["obj"], str)
        self.assertIsNone(out["values"]["big"])
        self.assertEqual(out["values"]["d"], {"k": [1, 2]})

    def test_run_button_approves_that_text(self):
        d, _ = self.doc()
        out = V.script_route("run", {"doc": d, "approve": True})
        self.assertTrue(out["ok"], out.get("traceback"))
        self.assertTrue(out["approved"])
        self.assertTrue(self.store.approved(d["script"]["code"]))
        self.assertTrue(base64.b64decode(out["image"]).startswith(b"\x89PNG"))

    def test_render_route_uses_the_script(self):
        code = "results['v'] = 7\nfig.axes[0].set_facecolor('red')"
        self.store.approve(code)
        d, _ = self.doc(code)
        out = V.render_route({"doc": d})
        self.assertEqual(out["script"]["state"], "ran")
        self.assertEqual(out["script"]["values"], {"v": 7})

    def test_revoked_script_is_not_served_from_the_cache(self):
        code = self.code()
        self.store.approve(code)
        d, tabs = self.doc(code)
        self.assertTrue(SC.run(self.store, d, tabs)["ok"])
        self.marker.unlink()
        self.store.revoke(code)
        with self.assertRaises(ScriptError):
            SC.run(self.store, d, tabs)
        self.assertNotRun()

    def test_hit_map_validity(self):
        for code, valid in (("results['a'] = 1", True), ("axes['p1'].axhline(3)", True), ("axes['p1'].set_xlim(0, 100)", False),
                            ("fig.add_axes([.6, .6, .2, .2])", False)):
            with self.subTest(code):
                self.store.approve(code)
                d, _ = self.doc(code)
                out = V.render_route({"doc": d})
                self.assertEqual(out["script"]["state"], "ran", out["script"].get("error"))
                self.assertEqual(out["script"]["hitmap_valid"], valid)

    def test_title_from_a_script_stays_on_the_image_with_a_legend_below(self):
        import io

        import matplotlib.image as mi
        import numpy as np
        code = "axes['p1'].set_title('Titel', color='#ff0000', fontsize=14)"
        self.store.approve(code)
        raw = H.simple_doc(legend={"loc": "below"})
        raw["script"] = {"mode": "after", "code": code}
        n = Notes()
        d = D.normalise(raw, n)
        out = SC.run(self.store, d, T.resolve(d, None, n), dpi=100)
        self.assertTrue(out["ok"], out["traceback"])
        img = mi.imread(io.BytesIO(out["files"]["png"]), format="png")
        red = (img[..., 0] > 0.9) & (img[..., 1] < 0.2) & (img[..., 2] < 0.2)
        rows = np.flatnonzero(red.any(axis=1))
        self.assertGreater(rows.size, 5)
        self.assertGreater(int(rows[0]), 0)                     # the top of the letters is on the image

    def test_failed_script_keeps_the_document_figure(self):
        code = "1 / 0"
        self.store.approve(code)
        d, _ = self.doc(code)
        out = V.render_route({"doc": d})
        self.assertEqual(out["script"]["state"], "failed")
        self.assertTrue(base64.b64decode(out["image"]).startswith(b"\x89PNG"))

    def test_bundle_holds_script_figure_and_values(self):
        code = "results['slope'] = 2.5\nfig.axes[0].set_title('S')"
        self.store.approve(code)
        d, tabs = self.doc(code)
        b = B.build(d, tabs, {"doc": d}, Notes(), self.store)
        keys = [v["key"] for it in b["items"] if it["kind"] == "values" for v in it["values"]]
        self.assertIn("script-slope", keys)
        self.assertIn(B.STORED_PDF, b["source"]["files"])


if __name__ == "__main__":
    unittest.main()
