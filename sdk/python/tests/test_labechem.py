"""labechem: the electrochemistry tool, its report section and values on synthetic files (no measurement data)."""
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np  # noqa: E402

import labsection as LS  # noqa: E402
from labbundle import Bundle  # noqa: E402
from labechem import report as ER  # noqa: E402
from labechem import tool as ET  # noqa: E402
from labechem import values as EV  # noqa: E402
from labechem import views as EW  # noqa: E402


class Ctx:
    def __init__(self, items):
        self.items = items

    def get(self, iid, kind=None):
        it = self.items[iid]
        if kind and it["kind"] != kind:
            raise LS.ToolError("wrong kind")
        return it


def _ctx():
    from labcalc import voltammetry as VO
    tt = np.arange(0.01, 10.0, 0.01)
    ca = ["Nov. 5, 2026", "Chronoamperometry", "", "Time/sec, Current/A", ""] + \
        [f"{a:.3f}, {b:.6e}" for a, b in zip(tt, VO.cottrell(1, 0.0707, 1e-5, 1e-3, tt))]
    jf = np.linspace(0.0, 1.4, 57)                                  # fuel cell after Kim et al. (1995), 5 cm²
    Uf = np.where(jf > 0, 0.98 - 0.06 * np.log10(np.maximum(jf, 1e-9)) - 0.18 * jf - 2e-4 * np.exp(5.5 * jf), 1.0)
    fc = "E (V);I (A)\n" + "\n".join(f"{u:.7f};{x * 5:.7f}" for u, x in zip(Uf, jf)) + "\n"
    return Ctx({"ca": {"kind": "table", "name": "ca.txt", "obj": "\n".join(ca) + "\n"},
                "fc": {"kind": "table", "name": "fc.csv", "obj": fc}})


class Cat(LS.Cat):
    groups = {**LS.GROUPS, **EV.GROUPS}
    tool_names = {"elektrochemie": ("Elektrochemie", "Electrochemistry")}


class ToolTest(unittest.TestCase):
    def test_cottrell_and_errors(self):
        ctx = _ctx()
        r = ET.elektrochemie({"item": "ca", "n": 1, "area": 0.0707, "C": 0.001, "t_min": 0.1, "t_max": 8}, ctx)
        self.assertEqual(r["mode"], "ca")
        self.assertAlmostEqual(r["cottrell"]["D"] / 1e-5, 1.0, places=3)
        self.assertEqual([x["key"] for x in r["refs"]], ["bard"])
        self.assertIs(ET.run, ET.elektrochemie)
        for req in ({}, {"item": "ca", "mode": "eis"}, {"item": "ca", "mode": "nonsense"}, {"item": "ca", "area": -1}):
            with self.assertRaises(LS.ToolError):
                ET.elektrochemie(req, ctx)

    def test_views_cover_every_mode(self):
        self.assertEqual(set(EW.EC_VIEWS), set(ET.MODES))
        self.assertLessEqual({v for vs in EW.EC_VIEWS.values() for v in vs}, set(EW.V))


class ReportTest(unittest.TestCase):
    def test_section_values_and_figures(self):
        ctx = _ctx()
        for lang in ("de", "en"):
            req = {"item": "fc", "mode": "polar", "device": "fuelcell", "area": 5, "T": 80, "lang": lang}
            res = ET.elektrochemie(req, ctx)
            b = Bundle(module="test", module_name="Test", title="T", lang=lang, slug="t", summary="")
            s = LS.Sec(b, lang, {}, "elektrochemie", ctx)
            ER.w_elektrochemie(s, res, req)
            s.finish()
            c = Cat(s)
            EV._elektrochemie(c, res, req)
            c.finish("elektrochemie")
            d = b.to_dict()
            ids = {it.get("id") for it in d["items"]}
            self.assertLessEqual({"elektrochemie-polar", "elektrochemie-leistung"}, ids)
            vals = {v["key"]: v for v in b.values}
            for k in ("elektrochemie-polB", "elektrochemie-polErev", "elektrochemie-polPmax"):
                self.assertIn(k, vals)
                self.assertTrue(vals[k].get("group"))
                self.assertTrue(vals[k].get("eq") or vals[k].get("kind"), k)
            text = json.dumps(d, ensure_ascii=False)
            for key in ("kim1995", "cox1989", "data-fc-csv"):
                self.assertIn(key, text)


if __name__ == "__main__":
    unittest.main()
