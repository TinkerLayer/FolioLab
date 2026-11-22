"""Defects found checking the real page: English texts that stayed German, a doubly escaped name in the series table, and the
specimen label of a shape without width. Synthetic data only."""
import base64
import unittest

import numpy as np

import zvsynth as Z


class EnglishTexts(unittest.TestCase):
    def test_threshold_note_says_of_not_von(self):
        from flps import warn_en
        de = ("Elastisch und plastisch sind ausgelegt: die Grenze stammt aus einer gesetzten Schwelle von 2 % von Rm "
              "auf der Kraftkurve, nicht aus einer Dehnungsmessung. Die Schwelle ist eine Festlegung, keine Norm; "
              "der Wert ist keine Rp0,2.")
        en = warn_en.translate(de, "en")
        self.assertIn("threshold of 2 % of Rm on the force curve", en)
        self.assertNotIn(" von ", en)
        self.assertIn("of Fmax on", warn_en.translate(de.replace("Rm", "Fmax"), "en"))

    def test_work_to_fracture_note_is_translated_as_a_whole(self):
        from flps import warn_en
        for de, part in (("Arbeit bis zum Bruch (aus der gemessenen Verlängerung, ∫F dL)", "from the measured extension"),
                         ("Arbeit bis zum Bruch (aus dem Traversenweg v·(t − t0))", "from the crosshead travel")):
            en = warn_en.translate_label(de, "en")
            self.assertTrue(en.startswith("Work to fracture ("), en)
            self.assertIn(part, en)
            self.assertNotIn("aus ", en)

    def test_source_notes_follow_the_language(self):
        from flps import iso6892, uncertainty
        for key in iso6892.SOURCES:
            self.assertIn("nicht am Original", iso6892.source(key, "de")["note"])
            note = iso6892.source(key, "en")["note"]
            self.assertIn("not checked against the original", note)
            self.assertNotRegex(note, r"\b(nicht|Verfahren|Angaben)\b")
        for key in uncertainty.SOURCES:
            self.assertIn("nicht am Original", uncertainty.source(key, "de")["note"])
            self.assertIn("not checked against the original", uncertainty.source(key, "en")["note"])
        self.assertEqual(iso6892.SOURCES["grubbs1969"]["note"], iso6892.source("grubbs1969")["note"])   # stored records unchanged


class SpecimenLabel(unittest.TestCase):
    def _run(self, **cfg):
        eps, sig = Z.steel(600)
        return Z.run(eps, sig, "x", cfgkw=cfg)

    def test_labels_in_both_languages(self):
        from flps.analyse import specimen_label
        r = self._run(specimen_mode="manuell", section="rechteckig", width_mm=10.0, thickness_mm=2.0)
        de = specimen_label(r)
        self.assertTrue(de.startswith("Manuell, b = 10"), de)
        self.assertIn("Dicke 2", de)
        en = specimen_label(r, "en")
        self.assertTrue(en.startswith("Manual, b = "), en)
        self.assertIn("thickness", en)
        self.assertNotIn("Dicke", en)
        self.assertIn("b = 10.00 mm", en)                    # decimal point in English
        self.assertIn("thickness 2.00 mm", en)

    def test_shape_without_width_has_no_empty_fields(self):
        from flps.analyse import specimen_label
        r = self._run(specimen_mode="norm", shape="Only S0", section="rechteckig", a0_mm2=20.0)
        for lang in ("de", "en"):
            lab = specimen_label(r, lang)
            self.assertEqual(lab, "Only S0")
            self.assertNotIn("b =", lab)


class SeriesOutlierName(unittest.TestCase):
    def test_flagged_name_is_escaped_once(self):
        from flps import bundle
        eps, sig = Z.steel(600)
        scales = (1.0, 1.01, 0.99, 1.0, 1.8)
        results = [Z.run(eps, sig * s, f"s_{i}") for i, s in enumerate(scales)]
        for lang in ("de", "en"):
            bd = bundle.build(results, {}, {"items": [{"name": r.name, "config": {}} for r in results]}, lang=lang)
            text = "".join(base64.b64decode(v).decode("utf-8", "replace") for v in bd["files"].values())
            flag = "Ausreisser (Grubbs)" if lang == "de" else "outlier (Grubbs)"
            self.assertIn(flag, text)
            self.assertIn(flag + ": s\\_4", text)
            self.assertNotIn("textbackslash", text.split(flag)[1][:40])


if __name__ == "__main__":
    unittest.main()
