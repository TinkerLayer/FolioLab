"""The measuring device chosen in the header is named in the report methods of a dataset (Refresh keeps the copy)."""
import base64
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python"), str(HERE)]

import labdevice as LD                           # noqa: E402
from daten import bundle as B                    # noqa: E402
from test_sweep import EnglishReport             # noqa: E402


class DeviceInReport(unittest.TestCase):
    def build(self, lang, device=None):
        ds = EnglishReport().ds()
        req = {"lang": lang, **({"device": device} if device else {})}
        return B.build(ds, {"share": "s1", "version": 2}, req, None)

    def test_device_sentence_in_the_methods_and_in_the_source(self):
        dev = LD.report_copy({"id": "d1", "name": "Hausmikrometer", "manufacturer": "Testbau", "model": "M-1",
                              "serial": "NOT-IN-REPORT", "cal_date": "2026-01-15"})
        for lang, lead in (("de", "Gemessen wurde mit"), ("en", "Measured with")):
            b = self.build(lang, dev)
            text = base64.b64decode(b["files"]["text-methodik.tex"]).decode("utf-8")
            self.assertIn(lead, text)
            self.assertIn("Testbau M-1", text)
            self.assertNotIn("NOT-IN-REPORT", text)
            self.assertEqual(b["source"]["request"]["device"]["model"], "M-1")

    def test_without_a_device_nothing_changes(self):
        text = base64.b64decode(self.build("en")["files"]["text-methodik.tex"]).decode("utf-8")
        self.assertNotIn("Measured with", text)


if __name__ == "__main__":
    unittest.main()
