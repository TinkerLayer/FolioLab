"""A report from a test with free geometry (no width, no diameter) has no specimen sketch: the sketch would only read
"b = ?". With a known width the figure stays. Synthetic data."""
import unittest

import zvsynth as Z


class FreeGeometrySketch(unittest.TestCase):
    def _items(self, lang, cfgkw=None):
        from flps import alloys as AL
        from flps import bundle
        eps, sig = Z.steel(600)
        r = Z.run(eps, sig, "x", alloys=AL.load_alloys(), cfgkw=cfgkw)
        bd = bundle.build([r], {}, {"items": [{"name": r.name, "config": {}}]}, lang=lang)
        return r, bd

    def test_no_sketch_without_width(self):
        for lang in ("de", "en"):
            r, bd = self._items(lang)
            self.assertFalse(r.config.width_mm)
            self.assertNotIn("probe", [i.get("id") for i in bd["items"]])
            self.assertFalse([k for k in bd["files"] if k.startswith("probe")], list(bd["files"]))

    def test_sketch_with_width(self):
        r, bd = self._items("en", {"width_mm": 10.0})
        self.assertIn("probe", [i.get("id") for i in bd["items"]])


if __name__ == "__main__":
    unittest.main()
