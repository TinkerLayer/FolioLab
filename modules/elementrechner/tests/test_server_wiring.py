"""Shared wiring in the Elementrechner: library sync status in meta, the shared substance records, the measuring device in
the report, the full stop after the limit sentence, and the English wording of the calculation messages from labmsg."""
import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labdevice as LD                            # noqa: E402
import labentry as LE                             # noqa: E402
import lablib as LB                               # noqa: E402
import labmsg                                     # noqa: E402
from elementrechner import bundle as B            # noqa: E402
from elementrechner import server as ER           # noqa: E402
from labcalc import units as U                    # noqa: E402

COMPLETE = {"equation": "H2 + Cl2 -> 2 HCl", "T": 300, "p": 1}          # K is so large that the reaction runs to completion


def _text(bundle: dict, name: str) -> str:
    return base64.b64decode(bundle["files"][name]).decode("utf-8")


class ServerWiring(unittest.TestCase):
    def setUp(self):
        self.env = os.environ.get("FOLIO_SUITE_DIR")
        self.tmp = tempfile.TemporaryDirectory()
        self.old = ER.STATE
        os.environ["FOLIO_SUITE_DIR"] = str(Path(self.tmp.name) / "suite")
        self.lib = LB.Library.at(Path(self.tmp.name) / "suite")
        ER.STATE = ER.State(Path(self.tmp.name) / "er")
        self.addCleanup(U.set_custom)
        self.addCleanup(setattr, LB, "_synced", (None, object()))

    def tearDown(self):
        ER.STATE = self.old
        if self.env is None:
            os.environ.pop("FOLIO_SUITE_DIR", None)
        else:
            os.environ["FOLIO_SUITE_DIR"] = self.env
        self.tmp.cleanup()

    def test_meta_has_the_sync_status(self):
        self.assertIsNone(ER.meta_payload()["library_sync"])
        self.lib.put("unit", {"name": "zz", "symbol": "zz", "base": "nonsense", "values": {"factor": [{"v": 2}]}})
        s = ER.meta_payload()["library_sync"]
        self.assertEqual([i["name"] for i in s["items"]], ["zz"])
        self.assertEqual(s["items"][0]["en"], "base unit unknown")

    def test_own_records_are_the_shared_ones_and_have_the_old_fields(self):
        self.lib.put("substance", LE.clean("substance", {
            "name": "Testol", "name_en": "Testolen", "formula": "C2H6O", "description": "kept", "synonyms": ["T-ol"],
            "values": {"density": {"v": "789", "u": "kg/m^3"}, "Ka": {"v": "1e-5"}}}))
        ER.STATE.refresh()
        recs = ER.STATE.own_records()
        self.assertEqual(recs, LB.substance_records(ER.STATE.own.lib))
        (key, rec), = recs.items()
        self.assertTrue(key.startswith("own:"))
        self.assertEqual((rec["own"], rec["name"], rec["en"], rec["de"], rec["formula"], rec["kind"]),
                         (True, "Testol", "Testolen", "Testol", "C2H6O", "mixture"))      # no SMILES: a mixture, as before
        self.assertEqual((rec["syn_de"], rec["note"]), (["T-ol"], "kept"))
        self.assertEqual(rec["classes"][0], "Eigene Stoffe | Own substances")
        self.assertAlmostEqual(rec["values"]["density"][0]["v"], 0.789, places=6)       # g/mL, converted as before


class ReportWiring(unittest.TestCase):
    def test_limit_sentence_ends_with_a_full_stop_in_both_languages(self):
        de = _text(B.build({"state": {"equilibrium": COMPLETE}}, lang="de"), "text-gleichgewicht.tex")
        en = _text(B.build({"state": {"equilibrium": COMPLETE}}, lang="en"), "text-gleichgewicht.tex")
        self.assertIn("Hinreaktion vollständig bis zum begrenzenden Stoff.", de)
        self.assertIn("Forward reaction to completion, up to the limiting substance.", en)
        self.assertNotIn("Hinreaktion", en)

    def test_english_report_has_no_german_calculation_message(self):
        en = _text(B.build({"state": {"equilibrium": COMPLETE}}, lang="en"), "text-gleichgewicht.tex")
        for w in ("Ideales Verhalten", "Rückreaktion", "angenommen", "Hinreaktion (Q"):
            self.assertNotIn(w, en)
        self.assertIn("Ideal behaviour is assumed", en)

    def test_german_report_keeps_the_german_note(self):
        de = _text(B.build({"state": {"equilibrium": COMPLETE}}, lang="de"), "text-gleichgewicht.tex")
        self.assertIn("Ideales Verhalten angenommen", de)

    def test_srv_en_is_the_shared_table_plus_the_collection_messages(self):
        self.assertEqual(B.srv_en("Hinreaktion (Q < K)", "en"), labmsg.calc_en("Hinreaktion (Q < K)"))
        self.assertEqual(B.srv_en("Dichte fehlt", "en"), "density missing")
        self.assertEqual(B.srv_en("Phase nicht angegeben: (l) angenommen, die bei 298,15 K und 1 bar stabile Phase "
                                  "(kleinstes ΔfG° unter (l), (g))", "en"),
                         "phase not given: (l) assumed, the phase stable at 298.15 K and 1 bar (smallest ΔfG° among (l), (g))")
        self.assertEqual(B.srv_en("Hinreaktion (Q < K)", "de"), "Hinreaktion (Q < K)")

    def test_device_is_named_in_the_methods_and_kept_for_refresh(self):
        dev = LD.report_copy({"id": "d1", "name": "Hauswaage", "manufacturer": "Testbau", "model": "W-9", "serial": "NOT-IN-REPORT"})
        for lang, lead in (("de", "Gemessen wurde mit"), ("en", "Measured with")):
            d = B.build({"state": {"equation": "H2 + O2 -> H2O"}, "device": dev}, lang=lang)
            text = _text(d, "text-methodik.tex")
            self.assertIn(lead, text)
            self.assertIn("Testbau W-9", text)
            self.assertNotIn("NOT-IN-REPORT", text)
            self.assertEqual(d["source"]["request"]["device"]["model"], "W-9")
            again = B.build(d["source"]["request"], lang=lang)                       # Refresh builds from the saved request
            self.assertIn("Testbau W-9", _text(again, "text-methodik.tex"))

    def test_without_a_device_nothing_changes(self):
        d = B.build({"state": {"equation": "H2 + O2 -> H2O"}}, lang="de")
        self.assertNotIn("text-methodik.tex", d["files"])
        self.assertNotIn("device", d["source"]["request"])


if __name__ == "__main__":
    unittest.main()
