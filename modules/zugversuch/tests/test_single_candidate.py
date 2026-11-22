"""Report text of the material comparison says "the single material" for one candidate, not "the 1 materials". Synthetic data."""
import base64
import re
import unittest

import zvsynth as Z


class SingleCandidate(unittest.TestCase):
    def _texts(self, n, lang):
        from flps import bundle
        eps, sig = Z.steel(600)
        from flps import alloys as AL
        r = Z.run(eps, sig, "x", alloys=AL.load_alloys())
        self.assertGreater(len(r.alloys), 2)
        r.alloys = r.alloys[:n]
        bd = bundle.build([r], {}, {"items": [{"name": r.name, "config": {}}]}, lang=lang)
        return "".join(base64.b64decode(v).decode("utf-8", "replace") for v in bd["files"].values())

    def test_one_candidate_is_singular(self):
        de = self._texts(1, "de")
        en = self._texts(1, "en")
        self.assertIn("Verglichen wurde mit dem einen Werkstoff der Gruppe", de)
        self.assertIn("seine Spannungs-Dehnungs-Kurve ist", de)
        self.assertNotRegex(de, r"den 1 Werkstoffen")
        self.assertIn("compared with the single material of the group", en)
        self.assertIn("its stress--strain curve is", en)
        self.assertNotRegex(en, r"the 1 materials")

    def test_several_candidates_keep_the_plural(self):
        de = self._texts(3, "de")
        en = self._texts(3, "en")
        self.assertIn("Verglichen wurde mit den 3 Werkstoffen der Gruppe", de)
        self.assertIn("compared with the 3 materials of the group", en)


if __name__ == "__main__":
    unittest.main()
