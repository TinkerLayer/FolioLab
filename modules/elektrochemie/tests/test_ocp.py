"""Open-circuit potential (0.9.24): an OCP record (e.g. an Autolab NOVA export) is recognised and evaluated, not refused.

Before 0.9.24 such a file was read as kind "ocp" but the tool knew no OCP mode and stopped with "Technik nicht
erkannt". Synthetic data only (labechem.synth.ocp_item)."""
import base64
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SDK = HERE.parents[2] / "sdk" / "python"
sys.path[:0] = [str(HERE.parent), str(SDK)]

from labechem import synth                       # noqa: E402

from echem import bundle as B                    # noqa: E402
from echem import server as S                    # noqa: E402
from echem import tools as T                     # noqa: E402


def ocp_ctx():
    it = synth.ocp_item()["e6"]
    text, info = S.parse_item(it["obj"].encode("utf-8"), it["name"])
    return T.Ctx({"e6": {"kind": "table", "name": it["name"], "obj": text, "info": info}}), info


class OcpToolTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx, cls.info = ocp_ctx()

    def test_file_is_an_ocp_record_and_evaluated_from_the_file(self):
        self.assertEqual(self.info["kind"], "ocp")
        r = T.run("elektrochemie", {"item": "e6"}, self.ctx)
        self.assertEqual(r["mode"], "ocp")
        o = r["ocp"]
        # E = -0.25 - 0.08 exp(-t/120): mean of the last 60 s and slope there (hand calculation)
        import numpy as np
        t = np.arange(840.0, 900.0 + 1e-9, 1.0)
        E = -0.25 - 0.08 * np.exp(-t / 120.0)
        self.assertAlmostEqual(o["E_end"], E.mean(), places=5)
        self.assertAlmostEqual(o["drift"], np.polyfit(t - t[0], E, 1)[0] * 6e4, places=3)
        self.assertTrue(o["stable"])
        self.assertEqual(o["shape"], "ennobling")
        self.assertEqual(sorted(r["views_info"]), ["ocp"])
        self.assertEqual({x["key"] for x in r["refs"]}, {"astmg59", "iso17475"})

    def test_window_limit_and_reference_are_used(self):
        r = T.run("elektrochemie", {"item": "e6", "ocp_window": 300, "drift_limit": 0.01, "ref": "agcl_sat"}, self.ctx)
        self.assertEqual(r["ocp"]["window_s"], 300)
        self.assertFalse(r["ocp"]["stable"])
        self.assertEqual(r["ocp"]["ref"], "agcl_sat")
        self.assertIsNone(T.run("elektrochemie", {"item": "e6", "ref": "nonsense"}, self.ctx)["ocp"]["ref"])

    def test_messages_follow_the_page_language(self):
        with self.assertRaisesRegex(T.ToolError, "columns missing"):
            T.run("elektrochemie", {"item": "e6", "mode": "eis", "lang": "en"}, self.ctx)
        with self.assertRaisesRegex(T.ToolError, "Spalten fehlen"):
            T.run("elektrochemie", {"item": "e6", "mode": "eis", "lang": "de"}, self.ctx)


class OcpReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ctx, _ = ocp_ctx()
        cls.b = {lang: B.build({"sections": [{"tool": "elektrochemie", "req": {"item": "e6", "ref": "agcl_sat"}}], "lang": lang},
                               cls.ctx, {}) for lang in ("de", "en")}

    def test_figure_data_text_and_values(self):
        for lang, b in self.b.items():
            ids = {it.get("id") for it in b["items"]}
            self.assertIn("elektrochemie-ocp", ids, lang)
            self.assertIn("elektrochemie-ocp-daten", ids, lang)
            vals = {v["key"]: v for it in b["items"] if it.get("kind") == "values" for v in it["values"]}
            self.assertLessEqual({"elektrochemie-ocpE", "elektrochemie-ocpDrift", "elektrochemie-ocpWindow", "elektrochemie-ocpLimit"}, set(vals))
            for k, v in vals.items():
                self.assertTrue(v.get("kind") or v.get("eq"), k)
            fig = next(it for it in b["items"] if it.get("id") == "elektrochemie-ocp")
            self.assertTrue(fig.get("parts"), "parts declared: Anpassen works")
            self.assertIn("astmg59", json.dumps(b))

    def test_texts_name_the_reference_and_are_latex_clean(self):
        for lang, b in self.b.items():
            tex = {k: base64.b64decode(v).decode("utf-8") if isinstance(v, str) else v.decode("utf-8")
                   for k, v in b["files"].items() if k.endswith(".tex")}
            body = "\n".join(re.sub(r"(?<!\\)%.*", "", x) for x in tex.values())
            self.assertNotRegex(body, "[°²³µ]", lang)
            self.assertNotIn("|", re.sub(r"\$[^$]*\$", "", body), lang)     # | only inside math
            self.assertIn("Ag\\textbar{}AgCl", tex["text-methodik.tex"], lang)


if __name__ == "__main__":
    unittest.main()
