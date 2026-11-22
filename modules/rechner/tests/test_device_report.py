"""The measuring device chosen in the header is named in the methods of a Rechner report."""
import base64
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python")]

import labdevice as LD                           # noqa: E402
from rechner import bundle as B                  # noqa: E402


class DeviceInReport(unittest.TestCase):
    REQ = {"envs": [{"id": "e1", "name": "W", "items": [{"id": "l1", "type": "calc", "src": "2+3"}]}], "values": [],
           "angle": "rad"}

    def test_device_in_methods_and_source(self):
        dev = LD.report_copy({"id": "d1", "name": "Hauswaage", "manufacturer": "Testbau", "model": "W-9",
                              "serial": "NOT-IN-REPORT"})
        for lang, lead in (("de", "Gemessen wurde mit"), ("en", "Measured with")):
            d = B.build({**self.REQ, "device": dev}, lang=lang, include={"plots": False})
            text = base64.b64decode(d["files"]["text-methodik.tex"]).decode("utf-8")
            self.assertIn(lead, text)
            self.assertIn("Testbau W-9", text)
            self.assertNotIn("NOT-IN-REPORT", text)
            self.assertEqual(d["source"]["request"]["device"]["model"], "W-9")


if __name__ == "__main__":
    unittest.main()
