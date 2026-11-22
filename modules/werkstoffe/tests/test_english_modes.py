"""Defects found checking the real page: failure modes and own materials in English. Synthetic data only."""
import unittest


class LaminateModes(unittest.TestCase):
    def test_modes_follow_the_language(self):
        from werk import laminate as LM
        self.assertEqual(LM.mode_name("Matrix Zug", "en"), "Matrix tension")
        self.assertEqual(LM.mode_name("Faser Druck", "en"), "Fibre compression")
        self.assertEqual(LM.mode_name("Matrix Zug", "de"), "Matrix Zug")
        self.assertEqual(LM.mode_name("", "en"), "")
        self.assertEqual(LM.mode_name("unknown", "en"), "unknown")

    def test_every_hashin_mode_has_a_translation(self):
        import re
        from pathlib import Path
        from werk import laminate as LM
        src = Path(LM.__file__).read_text(encoding="utf-8")
        modes = set(re.findall(r'modes\.append\(\(.*?, "([^"]+)"\)\)', src))
        self.assertTrue(modes)
        self.assertEqual(modes - set(LM.MODES_EN), set())


class OwnMaterialGroup(unittest.TestCase):
    def test_entry_without_class_gets_a_label_in_both_languages(self):
        from werk import kompendium as K
        r = {"klasse": None, "familie": "Eigene Werkstoffe"}
        self.assertEqual(K._material_group(r, "de"), ("Werkstoffe · Eigene Werkstoffe", "Eigene Werkstoffe"))
        self.assertEqual(K._material_group(r, "en"), ("Materials · Own materials", "Own materials"))
        r2 = {"klasse": None, "familie": "Steel"}
        self.assertEqual(K._material_group(r2, "en")[1], "Steel")

    def test_known_class_is_unchanged(self):
        from werk import kompendium as K
        g = K._material_group({"klasse": "polymer", "familie": ""}, "en")
        self.assertEqual(g[0], "Materials · Polymers")


if __name__ == "__main__":
    unittest.main()
