"""English wording of German messages from the shared calculation code (used in the English report)."""
import unittest

from elementrechner.bundle import srv_en


class ServerMessagesInEnglish(unittest.TestCase):
    def test_german_report_keeps_text(self):
        self.assertEqual(srv_en("Hinreaktion (Q < K)", "de"), "Hinreaktion (Q < K)")

    def test_direction_and_limit(self):
        self.assertEqual(srv_en("Hinreaktion (Q < K)", "en"), "forward reaction (Q < K)")
        self.assertEqual(srv_en("Rückreaktion (Q > K)", "en"), "reverse reaction (Q > K)")
        self.assertEqual(srv_en("Gleichgewicht", "en"), "equilibrium")
        self.assertEqual(srv_en("Hinreaktion vollständig bis zum begrenzenden Stoff", "en"),
                         "forward reaction to completion, up to the limiting substance")

    def test_phase_note(self):
        de = ("H₂O: Phase nicht angegeben: (l) angenommen, die bei 298,15 K und 1 bar stabile Phase "
              "(kleinstes ΔfG° unter (l), (g))")
        self.assertEqual(srv_en(de, "en"),
                         "H₂O: phase not given: (l) assumed, the phase stable at 298.15 K and 1 bar "
                         "(smallest ΔfG° among (l), (g))")

    def test_errors(self):
        self.assertEqual(srv_en("„Quatsch“ ist weder Formel noch Stoff der Sammlung", "en"),
                         "“Quatsch” is neither a formula nor a substance of the collection")
        self.assertEqual(srv_en("„Qq2“: unbekanntes Element „Qq“", "en"), "“Qq2”: unknown element “Qq”")

    def test_unknown_text_is_untouched(self):
        self.assertEqual(srv_en("Something else 1,5", "en"), "Something else 1,5")


if __name__ == "__main__":
    unittest.main()
