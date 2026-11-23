"""Zusammengesetzte Abbildungen: ein Teil, der erst auf Wunsch erscheint, und eine zweite Abbildung daneben."""
import base64
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT.parents[1] / "sdk" / "python"))

import matplotlib  # noqa: E402

matplotlib.use("Agg")

from tga import bundle as B  # noqa: E402
from tga import synth as SY  # noqa: E402

T5 = r"$T_{5\%}$"


class Composed(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name = SY.make("oxalat")[0]

    def _tg(self, spec=None, describe=False):
        req = {"items": [{"name": self.name}]}
        probe = B.build([(self.raw, self.name, None, {})], req, lang="de")
        fid = next(i["id"] for i in probe["items"] if i.get("kind") == "figure" and i["id"].startswith("tg"))
        if spec is not None:
            req["styles"] = {fid: spec}
        if describe:
            req["describe_figures"] = True
        b = B.build([(self.raw, self.name, None, {})], req, lang="de")
        return b, next(i for i in b["items"] if i.get("id") == fid)

    def test_off_part_appears_when_chosen_and_leaves_the_caption(self):
        _, plain = self._tg()
        self.assertNotIn(T5, plain["caption"])
        self.assertFalse(next(p for p in plain["parts"] if p["id"] == "t5")["shown"])
        _, on = self._tg({"parts": {"t5": {"hidden": False}}}, describe=True)
        self.assertIn(T5, on["caption"])
        self.assertTrue(next(p for p in on["parts"] if p["id"] == "t5").get("shown", True))
        self.assertTrue(any(e.get("part") == "t5" for e in on["describe"]["elements"]))
        _, off = self._tg({"parts": {"t5": {"hidden": True}}})
        self.assertEqual(off["caption"], plain["caption"])

    def test_second_panel_is_drawn_as_vector_graphics(self):
        _, plain = self._tg()
        b, it = self._tg({"combine": {"figure": "dtg" + plain["id"][2:], "layout": "side"}})   # gleiche Laufkennung
        self.assertIn("(a)", it["caption"])
        self.assertIn("(b)", it["caption"])
        self.assertNotIn(b"/Subtype /Image", base64.b64decode(b["files"][it["file"]]))


if __name__ == "__main__":
    unittest.main()
