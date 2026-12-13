"""labfs: atomic writes, corrupt-file quarantine, file lock, safe names; labcite.is_web_asset."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path

import labcite
import labfs


class AtomicTest(unittest.TestCase):
    def test_write_and_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "sub" / "a.json"
            labfs.atomic_write_json(p, {"x": [1, 2], "ä": "ö"})
            self.assertEqual(json.loads(p.read_text(encoding="utf-8")), {"x": [1, 2], "ä": "ö"})
            labfs.atomic_write_text(p, "neu")
            self.assertEqual(p.read_text(encoding="utf-8"), "neu")
            self.assertEqual([x.name for x in p.parent.iterdir()], ["a.json"])      # no temp files left

    def test_nan_refused_and_old_file_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            labfs.atomic_write_json(p, {"x": 1})
            with self.assertRaises(ValueError):
                labfs.atomic_write_json(p, {"x": float("nan")})
            self.assertEqual(json.loads(p.read_text()), {"x": 1})
            self.assertEqual(len(list(Path(d).iterdir())), 1)

    def test_threads_never_see_half_a_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            labfs.atomic_write_json(p, {"n": 0, "pad": "x" * 5000})
            stop, bad = [], []

            def reader():
                while not stop:
                    try:
                        json.loads(p.read_text(encoding="utf-8"))
                    except PermissionError:
                        pass
                    except ValueError:
                        bad.append(1)
            th = threading.Thread(target=reader, daemon=True)
            th.start()
            try:
                for i in range(60):
                    labfs.atomic_write_json(p, {"n": i, "pad": "x" * 5000})
            finally:                       # a failed write must not leave the reader running (it kept the process alive)
                stop.append(1)
                th.join()
            self.assertEqual(bad, [])


class ReadJsonTest(unittest.TestCase):
    def test_missing_gives_default_copy(self):
        with tempfile.TemporaryDirectory() as d:
            dflt = {"a": []}
            r = labfs.read_json(Path(d) / "no.json", dflt)
            self.assertEqual(r, dflt)
            r["a"].append(1)
            self.assertEqual(dflt, {"a": []})

    def test_corrupt_is_moved_aside(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "suite.json"
            p.write_text('{"projects": [1, 2', encoding="utf-8")
            self.assertEqual(labfs.read_json(p, {"projects": []}), {"projects": []})
            self.assertFalse(p.exists())
            saved = [x for x in Path(d).iterdir() if ".corrupt-" in x.name]
            self.assertEqual(len(saved), 1)
            self.assertEqual(saved[0].read_text(encoding="utf-8"), '{"projects": [1, 2')

    def test_raise_and_default_modes_touch_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            p.write_text("{oops", encoding="utf-8")
            with self.assertRaises(labfs.CorruptFileError):
                labfs.read_json(p, {}, on_corrupt="raise")
            self.assertEqual(labfs.read_json(p, {"d": 1}, on_corrupt="default"), {"d": 1})
            self.assertEqual(p.read_text(encoding="utf-8"), "{oops")
            with self.assertRaises(ValueError):
                labfs.read_json(p, {}, on_corrupt="bogus")

    def test_bom_and_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "b.json"
            p.write_bytes(b"\xef\xbb\xbf" + json.dumps({"k": 1}).encode())
            self.assertEqual(labfs.read_json(p), {"k": 1})

    def test_repeated_corruption_numbers_the_copies(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "x.json"
            for _ in range(3):
                p.write_text("{", encoding="utf-8")
                labfs.read_json(p, {})
            self.assertEqual(len([x for x in Path(d).iterdir() if ".corrupt-" in x.name]), 3)


class LockTest(unittest.TestCase):
    def test_exclusive_and_reentrant(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.json"
            with labfs.file_lock(p):
                self.assertTrue((Path(d) / "f.json.lock").exists())
                with labfs.file_lock(p):
                    pass
                self.assertTrue((Path(d) / "f.json.lock").exists())
            self.assertFalse((Path(d) / "f.json.lock").exists())

    def test_foreign_lock_times_out_and_stale_is_broken(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.json"
            lock = Path(d) / "f.json.lock"
            lock.write_text("")
            with self.assertRaises(labfs.LockTimeout):
                with labfs.file_lock(p, wait_s=0.2, stale_s=60):
                    pass
            old = time.time() - 120
            os.utime(lock, (old, old))
            with labfs.file_lock(p, wait_s=1, stale_s=60):
                pass

    def test_threads_serialise(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "f.json"
            box = {"n": 0, "max": 0, "in": 0}

            def work():
                for _ in range(20):
                    with labfs.file_lock(p, wait_s=10):
                        box["in"] += 1
                        box["max"] = max(box["max"], box["in"])
                        box["n"] += 1
                        box["in"] -= 1
            ts = [threading.Thread(target=work) for _ in range(4)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual((box["n"], box["max"]), (80, 1))


class SafeNameTest(unittest.TestCase):
    def test_cases(self):
        cases = {"Probe 1": "Probe_1", "..": "datei", ".": "datei", "": "datei", None: "datei", "a/b/c.csv": "c_csv",
                 "..\\..\\x": "x", "CON": "_CON", "nul": "_nul", "com3": "_com3", "Ärger & Öl": "Ärger_Öl",
                 "  x  ": "x", "---": "datei", "a" * 100: "a" * 60}
        for s, want in cases.items():
            self.assertEqual(labfs.safe_name(s), want, repr(s))
        self.assertEqual(labfs.safe_name("", default="x"), "x")
        self.assertEqual(labfs.safe_name("con.txt"), "con_txt")      # dots become "_": no device name left

    def test_never_a_path(self):
        for s in ("../x", "a:b", "x\0y", "C:\\Windows", "~/x"):
            n = labfs.safe_name(s)
            self.assertFalse(set(n) & set("/\\:\0"), n)
            self.assertNotIn("..", n)


class WebAssetTest(unittest.TestCase):
    def test_known_assets(self):
        for n in ("labref.js", "labenv.js", "labui.js", "labunc.js", "labindex.js"):
            self.assertIn(n, labcite.web_assets())
            self.assertTrue(labcite.is_web_asset("/" + n))
            self.assertGreater(len(labcite.web_asset(n)), 100)

    def test_refused(self):
        for p in ("/x.js", "labui.js", "/../labui.js", "/a/labui.js", "/labui.js/", "/labnone.js", "/lab.css", "",
                  "/labui.js\\", "/LABUI.JS", None, "/labui.jsx"):
            self.assertFalse(labcite.is_web_asset(p), repr(p))

    def test_only_lab_scripts_listed(self):
        for n in labcite.web_assets():
            self.assertRegex(n, r"^lab[a-z0-9_]*\.js$")


if __name__ == "__main__":
    unittest.main()
