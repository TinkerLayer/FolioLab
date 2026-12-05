"""labsection: inputs of a tool, text, shared sources, the section, values and figure parts (lifted from Werkstoffe 0.9.14)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import labsection as LS  # noqa: E402
from labbundle import Bundle  # noqa: E402


def _bundle(lang="de"):
    return Bundle(module="test", module_name="Test", title="T", lang=lang, slug="t", summary="")


class FieldTest(unittest.TestCase):
    def test_default_range_and_errors(self):
        self.assertEqual(LS.field("", "x", 0, 1, 0.5), 0.5)
        self.assertEqual(LS.field("0.25", "x", 0, 1), 0.25)
        for v, word in ((None, "fehlt"), ("abc", "keine Zahl"), ("2", "ausserhalb"), (float("nan"), "ausserhalb")):
            with self.assertRaises(LS.ToolError) as e:
                LS.field(v, "x", 0, 1)
            self.assertIn(word, str(e.exception))
        self.assertTrue(issubclass(LS.ToolError, ValueError))

    def test_thin_keeps_spikes(self):
        x = list(range(100))
        self.assertEqual(LS.thin(x, x, n=200)[0], [float(v) for v in x])
        y = [0.0] * 10000
        y[5003] = 9.0
        tx_, ty = LS.thin(list(range(10000)), y, n=100)
        self.assertLessEqual(len(tx_), 100)
        self.assertIn(9.0, ty)
        self.assertIn(5003.0, tx_)


class TextTest(unittest.TestCase):
    def test_tx_uni_sci(self):
        self.assertEqual(LS.tx("η ½"), r"$\eta$ $\frac{1}{2}$")
        self.assertIn(r"\mu", LS.uni("5 µm and $x$"))
        self.assertEqual(LS.uni("$µ$"), "$µ$")                # inside math nothing changes
        self.assertEqual(LS.sci(1.5e-7, "de"), r"1,50\,$\cdot$\,10$^{-7}$")
        self.assertEqual(LS.sci(0.0123, "en"), "0.012")         # three decimals for 10^-2: places = max(nd, 1 - e)
        self.assertEqual(LS.sci(None, "de"), "--")


class SourcesTest(unittest.TestCase):
    def test_shared_sources(self):
        self.assertTrue(LS.ref_known("bard"))
        self.assertFalse(LS.ref_known("no-such-source"))
        li = LS.ref_listing(["kim1995", "no-such-source"], "en")
        self.assertEqual([r["key"] for r in li], ["kim1995"])
        self.assertTrue(li[0]["unchecked"])                    # its note says "not checked against the original"
        b = _bundle()
        self.assertEqual(LS.ref_cite(b, ["bard", "bard", "no-such-source"]), ["bard"])
        self.assertTrue(any("bard" in e for e in b.bib))


class SectionTest(unittest.TestCase):
    def test_sec_cat_and_finish(self):
        b = _bundle("de")
        s = LS.Sec(b, "de", {"figures": False}, "probe", None)
        ref = s.val("A", "Fläche", 1.25, 2, "cm²")
        self.assertIn(r"\labval{t}{probe-A}", ref)
        self.assertEqual(s.c(["bard"]), "~\\cite{bard}")
        s.m.append("η")
        s.finish()
        self.assertEqual(s.m, [r"$\eta$"])

        class C(LS.Cat):
            groups = {**LS.GROUPS, "g": ("Gruppe", "Group")}
            tool_names = {"probe": ("Probe", "Sample")}

        c = C(s)
        c.use("g")
        self.assertTrue(c.add("D", "Diffusion", 1.2e-5, 3, "cm²/s", sym="D", eq="D = x", eqn=c.f("D = # - #", 2.5, -1.0)))
        self.assertFalse(c.add("D", "again", 1.0))                  # one key, one value
        self.assertEqual(c.f("y = #", None), "")                    # a missing number: no equation with numbers
        self.assertEqual(c.f("y = # + #", 1.0, -2.0), "y = 1{,}000 + (-2{,}000)")
        c.finish("probe")
        info = {v["key"]: v for v in b.values}
        self.assertEqual(info["probe-D"]["group"], "Gruppe")
        self.assertEqual(info["probe-A"]["group"], "Probe")          # written by Sec.val, grouped by finish
        self.assertEqual(info["probe-D"]["eqn"], "D = 2{,}500 - (-1{,}000)")

    def test_parts(self):
        p = LS.Parts("en", "probe")
        p.add("kurve", "Kurve", "Curve", "d", calc=False)
        p.key("k.x", "x", "x", have=False)
        p.key("k.y", "y", "y")
        spec = p.spec(name="N", options=None)
        self.assertEqual([q["id"] for q in spec["parts"]], ["kurve", "k.y"])
        self.assertEqual(spec["parts"][0]["group"], "Data")
        self.assertEqual(spec["parts"][0]["steps"], [])
        self.assertTrue(spec["parts"][1]["off"])
        self.assertNotIn("options", spec)


if __name__ == "__main__":
    unittest.main()
