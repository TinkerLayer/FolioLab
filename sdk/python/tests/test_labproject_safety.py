"""labproject: a corrupt file is kept, never overwritten; raw files are written atomically and repaired."""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

import labproject as P


def corrupt_copies(folder):
    return sorted(x.name for x in Path(folder).rglob("*") if ".corrupt-" in x.name)


class SuiteCorruptTest(unittest.TestCase):
    def setUp(self):
        self._old = os.environ.pop("FOLIO_SUITE_DIR", None)

    def tearDown(self):
        if self._old is not None:
            os.environ["FOLIO_SUITE_DIR"] = self._old

    def test_truncated_suite_json_is_quarantined_not_destroyed(self):
        with tempfile.TemporaryDirectory() as d:
            s = P.Suite(d)
            reg = s.registry
            reg["projects"].append({"id": "p2", "name": "Zweites", "reports": [], "created": "x"})
            (Path(d) / "suite.json").write_text(json.dumps(reg)[:-15], encoding="utf-8")       # truncated file
            again = s.registry
            self.assertEqual([p["id"] for p in again["projects"]], ["standard"])              # usable default
            saved = corrupt_copies(d)
            self.assertEqual(len(saved), 1)
            self.assertIn("p2", (Path(d) / saved[0]).read_text(encoding="utf-8"))            # nothing lost

    def test_wrong_shape_is_quarantined(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "suite.json").write_text("[1, 2]", encoding="utf-8")
            self.assertEqual(P.Suite(d).active(), "standard")
            self.assertEqual(len(corrupt_copies(d)), 1)

    def test_read_json_flags(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text("{x", encoding="utf-8")
            self.assertEqual(P.read_json(p, {"k": 1}, quarantine=False), {"k": 1})
            self.assertTrue(p.exists())
            self.assertEqual(P.read_json(p, {"k": 2}), {"k": 2})
            self.assertFalse(p.exists())
            self.assertEqual(len(corrupt_copies(d)), 1)

    def test_strict_read(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.json"
            p.write_text("{x", encoding="utf-8")
            self.assertEqual(P._read(p, {"d": 1}), {"d": 1})                 # lenient default unchanged
            with self.assertRaises(P.EnvError):
                P._read(p, {"d": 1}, strict=True)
            self.assertEqual(P._read(Path(d) / "missing.json", 5, strict=True), 5)


class EnvironmentCorruptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.envs = P.Environments(P.Suite(self.tmp.name), "tga")

    def test_corrupt_state_is_kept(self):
        self.envs.list()
        self.envs.save_state("standard", {"items": {"a": 1}})
        sp = self.envs._dir("standard") / "state.json"
        sp.write_text('{"items": {', encoding="utf-8")
        self.assertEqual(self.envs.load_state("standard", {}), {})
        self.assertEqual(len(corrupt_copies(self.tmp.name)), 1)
        self.envs.save_state("standard", {"items": {}})                       # new save does not touch the copy
        self.assertEqual(len(corrupt_copies(self.tmp.name)), 1)

    def test_corrupt_manifest_environment_stays_in_list(self):
        rid = self.envs.add_raw("standard", "probe.csv", b"x,y\n1,2\n")
        mp = self.envs._dir("standard") / "manifest.json"
        mp.write_text("{broken", encoding="utf-8")
        listed = self.envs.list()
        self.assertEqual([m["id"] for m in listed], ["standard"])
        self.assertIn(rid, listed[0]["raw"])
        self.assertEqual(listed[0]["raw"][rid]["bytes"], 8)
        self.assertEqual(len(corrupt_copies(self.tmp.name)), 1)
        self.assertEqual(self.envs.manifest("standard")["id"], "standard")

    def test_corrupt_manifest_does_not_break_rename_or_save(self):
        self.envs.list()
        (self.envs._dir("standard") / "manifest.json").write_text("nope", encoding="utf-8")
        self.envs.save_state("standard", {"x": 1})
        self.assertEqual(self.envs.load_state("standard"), {"x": 1})


class RawTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.envs = P.Environments(P.Suite(self.tmp.name), "ftir")

    def test_truncated_raw_is_repaired_on_next_add(self):
        full = b"x,y\n1,2\n3,4\n5,6\n"
        rid = self.envs.add_raw("standard", "a.csv", full)
        p = self.envs._dir("standard") / "raw" / rid
        p.write_bytes(full[:7])                                               # crash left a truncated file
        self.assertEqual(self.envs.add_raw("standard", "a.csv", full), rid)
        self.assertEqual(self.envs.raw("standard", rid), full)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), hashlib.sha256(full).hexdigest())

    def test_same_content_stored_once_and_no_temp_files(self):
        r1 = self.envs.add_raw("standard", "a.csv", b"1,2\n")
        r2 = self.envs.add_raw("standard", "a.csv", b"1,2\n")
        self.assertEqual(r1, r2)
        names = [x.name for x in (self.envs._dir("standard") / "raw").iterdir()]
        self.assertEqual(names, [r1])

    def test_nan_in_state_still_saves(self):
        self.envs.list()
        self.envs.save_state("standard", {"v": float("nan")})                 # kept as before (allow_nan)
        self.assertIn("v", self.envs.load_state("standard"))


if __name__ == "__main__":
    unittest.main()
