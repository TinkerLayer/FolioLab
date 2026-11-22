"""lablib: import validation hook, sync_quiet, lock and write through labfs."""
import json
import os
import tempfile
import unittest
from pathlib import Path

import lablib


def lib_in(d):
    return lablib.Library(Path(d))


class ImportValidateTest(unittest.TestCase):
    def test_validate_refuses_and_reports(self):
        with tempfile.TemporaryDirectory() as d:
            v = lib_in(d).view("equation", "tga")

            def check(x):
                if not x.get("name"):
                    raise ValueError("Name fehlt")
                if x["name"] == "pi":
                    raise ValueError("reservierter Name")
                x["name"] = x["name"].strip()
                return x
            n = v.import_([{"name": " a "}, {"name": "pi"}, {"x": 1}, {"name": "b"}], validate=check)
            self.assertEqual(n, 2)
            self.assertEqual(sorted(x["name"] for x in v.items()), ["a", "b"])
            self.assertEqual([(s["index"], s["reason"]) for s in v.last_import["skipped"]],
                             [(1, "reservierter Name"), (2, "Name fehlt")])
            self.assertEqual(v.last_import["imported"], 2)

    def test_none_refuses_item(self):
        with tempfile.TemporaryDirectory() as d:
            v = lib_in(d).view("unit")
            self.assertEqual(v.import_([{"symbol": "x"}, {"symbol": "y"}], validate=lambda x: None if x["symbol"] == "x" else x), 1)
            self.assertEqual(v.last_import["skipped"][0]["reason"], "abgelehnt")

    def test_without_validate_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            v = lib_in(d).view("unit")
            self.assertEqual(v.import_({"items": [{"symbol": "x"}, {"symbol": "y"}]}), 2)
            self.assertEqual(v.last_import["skipped"], [])

    def test_replace_mode_reports_truncation(self):
        with tempfile.TemporaryDirectory() as d:
            v = lib_in(d).view("unit", max_items=3)
            n = v.import_([{"symbol": str(i)} for i in range(5)], replace=True)
            self.assertEqual(n, 3)
            self.assertEqual(v.last_import["truncated"], 2)
            self.assertEqual(len(v.items()), 3)

    def test_library_level_validate(self):
        with tempfile.TemporaryDirectory() as d:
            lib = lib_in(d)
            n = lib.import_([{"ltype": "unit", "symbol": "x"}, {"ltype": "unit", "symbol": "bad"}],
                            validate=lambda x: x if x["symbol"] != "bad" else (_ for _ in ()).throw(ValueError("nein")))
            self.assertEqual(n, 1)
            self.assertEqual(lib.last_import["skipped"][0]["reason"], "nein")


class SyncQuietTest(unittest.TestCase):
    def test_ok_and_corrupt(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.pop("FOLIO_SUITE_DIR", None)
            try:
                self.assertIsNone(lablib.sync_quiet(d))
                lib = lablib.Library.at(Path(d) / "suite")
                lib.put("unit", {"symbol": "Zq", "base": "m", "values": {"factor": [{"v": 2.0}]}})
                (Path(d) / "suite" / lablib.FILE).write_text("{kaputt", encoding="utf-8")
                lib._cache = None
                msg = lablib.sync_quiet(d)
                self.assertIsInstance(msg, str)
                self.assertIn(lablib.FILE, msg)
            finally:
                if old is not None:
                    os.environ["FOLIO_SUITE_DIR"] = old


class LockTest(unittest.TestCase):
    def test_lock_file_removed_and_write_valid(self):
        with tempfile.TemporaryDirectory() as d:
            lib = lib_in(d)
            lib.put("unit", {"symbol": "a"})
            names = sorted(x.name for x in Path(d).iterdir())
            self.assertEqual(names, [lablib.FILE])
            self.assertEqual(json.loads((Path(d) / lablib.FILE).read_text(encoding="utf-8"))["items"][0]["symbol"], "a")

    def test_foreign_lock_gives_library_error(self):
        with tempfile.TemporaryDirectory() as d:
            lib = lib_in(d)
            (Path(d) / (lablib.FILE + ".lock")).write_text("")
            old = lablib.LOCK_WAIT_S
            lablib.LOCK_WAIT_S = 0.2
            try:
                with self.assertRaises(lablib.LibraryError):
                    lib.put("unit", {"symbol": "a"})
            finally:
                lablib.LOCK_WAIT_S = old


if __name__ == "__main__":
    unittest.main()
