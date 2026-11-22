"""Own specimen shapes from the shared library sit next to the standard shapes and never replace them."""
import base64
import sys
import unittest
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[2] / "sdk" / "python"), str(HERE)]

import labdevice as LD                           # noqa: E402
import labentry as LE                            # noqa: E402
from _input import measurement                   # noqa: E402
from flps import analyse as AN                   # noqa: E402
from flps import bundle as BU                    # noqa: E402
from flps.parser import parse_bytes              # noqa: E402


class ChosenDevice(unittest.TestCase):
    """The file's force gauge is replaced in the methods by the device chosen on the page."""

    @classmethod
    def setUpClass(cls):
        cls.raw, cls.name, _ = measurement()
        cls.cfg = AN.Config(shape="ISO 527-2 Typ 5B", width_mm=2, thickness_mm=0.1, l0_mm=10, speed_mm_min=1,
                            displacement_source="traverse")
        cls.res = AN.run(parse_bytes(cls.raw, cls.name), cls.cfg)
        cls.device = LD.report_copy({"id": "d1", "name": "House frame", "manufacturer": "Test maker", "model": "TF-10",
                                     "serial": "NOT-IN-REPORT", "cert": "C-12", "cal_date": "2026-01-15",
                                     "source": {"type": "datasheet", "title": "TF-10 data sheet", "year": "2024"}})

    def build(self, lang, device=None):
        req = {"items": [{"name": self.name, "config": self.cfg.to_dict()}]}
        if device:
            req["device"] = device
        b = BU.build([self.res], {self.name: self.raw}, req, lang=lang)
        return b, base64.b64decode(b["files"]["text-methodik.tex"]).decode("utf-8")

    def test_device_replaces_the_one_from_the_file(self):
        for lang in ("de", "en"):
            b, text = self.build(lang, self.device)
            self.assertTrue("Test maker TF-10" in text and "C-12" in text)
            self.assertFalse("IMADA" in text or "SN " in text or "NOT-IN-REPORT" in text)
            self.assertEqual(text.count("TF-10"), 1)
            self.assertTrue("TF-10 data sheet" in base64.b64decode(b["files"]["refs.bib"]).decode("utf-8"))

    def test_the_choice_is_kept_for_refresh(self):
        b, _ = self.build("en", self.device)
        self.assertEqual(b["source"]["request"]["device"]["model"], "TF-10")
        self.assertFalse("serial" in b["source"]["request"]["device"])

    def file_result(self):
        """A result as from a logger file: the file names its own instrument."""
        return replace(self.res, device={**self.res.device, "origin": None, "model": "FG-1", "serial": "FILE-SERIAL",
                                         "start": "2026-01-01 10:00:00", "end": "2026-01-01 10:05:00", "date": "01.01.2026"})

    def file_build(self, lang, device=None):
        r = self.file_result()
        req = {"items": [{"name": self.name, "config": self.cfg.to_dict()}]}
        if device:
            req["device"] = device
        b = BU.build([r], {self.name: self.raw}, req, lang=lang)
        return (base64.b64decode(b["files"]["text-methodik.tex"]).decode("utf-8"),
                base64.b64decode(b["files"]["refs.bib"]).decode("utf-8"))

    def test_without_a_choice_the_file_names_its_device(self):
        text, bib = self.file_build("en")
        self.assertTrue("IMADA FG-1" in text and "FILE-SERIAL" in bib)

    def test_a_chosen_device_replaces_it_in_text_and_bibliography(self):
        for lang in ("de", "en"):
            text, bib = self.file_build(lang, self.device)
            self.assertTrue("Test maker TF-10" in text and "Test maker TF-10" in bib)
            self.assertEqual(text.count("Test maker TF-10"), 1)
            for leak in ("IMADA", "FG-1", "FILE-SERIAL", "NOT-IN-REPORT"):
                self.assertFalse(leak in text or leak in bib, leak)

    def test_own_exports_show_the_chosen_device(self):
        r = self.file_result()
        self.assertEqual(AN.device_label(r), "FG-1, SN FILE-SERIAL")
        r.device = {**r.device, "chosen": LD.clean_copy(self.device)}
        label = AN.device_label(r)
        self.assertTrue(label.startswith("Test maker TF-10") and "C-12" in label)
        self.assertFalse("FILE-SERIAL" in label)


class OwnSpecimens(unittest.TestCase):
    def tearDown(self):
        AN.set_own_shapes([])

    def shape(self, name="Own round"):
        return LE.specimen_shape(LE.clean("specimen", {"name": name, "shape": "round", "standard": "House",
                                                       "values": {"d0": {"v": 6}, "L0": {"v": 30}}}))

    def test_shape_is_added_and_removed(self):
        n = len(AN.SHAPES)
        AN.set_own_shapes([self.shape()])
        got = AN.SHAPES["Own round"]
        self.assertEqual((got["d"], got["L0"], got["section"], got["gruppe"]), (6, 30, "rund", "Eigene Probenformen"))
        AN.set_own_shapes([])
        self.assertNotIn("Own round", AN.SHAPES)
        self.assertEqual(len(AN.SHAPES), n)

    def test_a_standard_shape_is_not_overwritten(self):
        name = next(iter(AN.SHAPES))
        before = dict(AN.SHAPES[name])
        AN.set_own_shapes([self.shape(name)])
        self.assertEqual(AN.SHAPES[name], before)


if __name__ == "__main__":
    unittest.main()
