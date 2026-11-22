"""Die persönliche Bibliothek: Typen, Sichten, frühere Dateien und gleichzeitiges Schreiben mehrerer Prozesse."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import lablib as LB                              # noqa: E402

WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
import lablib as LB
lib = LB.Library(sys.argv[2])
for i in range(int(sys.argv[4])):
    lib.put("material", {"name": f"{sys.argv[3]}-{i}"})
"""


class LibraryCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "suite"
        self.lib = LB.Library(self.root)

    def tearDown(self):
        self.tmp.cleanup()

    def test_entries_are_typed(self):
        a = self.lib.put("material", {"name": "S235"})
        self.lib.put("substance", {"name": "Wasser"})
        self.assertEqual([x["name"] for x in self.lib.items("material")], ["S235"])
        self.assertEqual(self.lib.counts()["substance"], 1)
        self.assertEqual(self.lib.get(a["id"])["ltype"], "material")
        with self.assertRaises(LB.LibraryError):
            self.lib.put("nonsense", {"name": "x"})

    def test_an_id_cannot_change_its_type(self):
        a = self.lib.put("material", {"name": "S235"})
        with self.assertRaises(LB.LibraryError):
            self.lib.put("device", {"id": a["id"], "name": "x"})

    def test_update_keeps_id_and_scope(self):
        a = self.lib.put("equation", {"sym": "CI"}, module="ftir")
        b = self.lib.put("equation", {"id": a["id"], "sym": "CI2"}, module="tga")
        self.assertEqual(b["modules"], ["ftir"])
        self.assertEqual(len(self.lib.items("equation")), 1)

    def test_equations_start_in_their_module(self):
        ftir = self.lib.view("equation", "ftir")
        tga = self.lib.view("equation", "tga")
        ftir.put({"sym": "CI"})
        self.assertEqual(len(ftir.items()), 1)
        self.assertEqual(tga.items(), [])
        x = self.lib.items("equation")[0]
        self.lib.put("equation", {**x, "modules": ["*"]})
        self.assertEqual(len(tga.items()), 1)

    def test_other_types_are_visible_everywhere(self):
        self.lib.view("material", "zugversuch").put({"name": "S235"})
        self.assertEqual(len(self.lib.view("material", "rechner").items()), 1)

    def test_view_hides_library_fields(self):
        v = self.lib.view("material", "zugversuch")
        saved = v.put({"name": "S235"})
        self.assertNotIn("ltype", saved)
        self.assertNotIn("modules", v.items()[0])

    def test_view_delete_stays_in_its_type(self):
        a = self.lib.put("device", {"name": "x"})
        self.assertFalse(self.lib.view("material").delete(a["id"]))
        self.assertTrue(self.lib.view("device").delete(a["id"]))

    def test_old_file_is_read_once_and_left_untouched(self):
        old = Path(self.tmp.name) / "eigene_werkstoffe.json"
        content = json.dumps({"format": "folio-werkstoffe/1", "items": [{"id": "abc", "name": "Alt"}]})
        old.write_text(content, encoding="utf-8")
        v = self.lib.view("material", "zugversuch", legacy=old)
        self.assertEqual(v.items()[0]["id"], "abc")
        self.assertEqual(old.read_text(encoding="utf-8"), content)
        v.delete("abc")
        again = LB.Library(self.root).view("material", "zugversuch", legacy=old)
        self.assertEqual(again.items(), [], "ein gelöschter Eintrag kommt nicht aus der alten Datei zurück")

    def test_import_gives_new_ids_on_collision(self):
        a = self.lib.put("material", {"name": "A"})
        n = self.lib.import_(self.lib.export("material"), "material")
        self.assertEqual(n, 1)
        ids = {x["id"] for x in self.lib.items("material")}
        self.assertEqual(len(ids), 2)
        self.assertIn(a["id"], ids)

    def test_unreadable_file_is_never_overwritten(self):
        self.root.mkdir(parents=True)
        (self.root / LB.FILE).write_text("{kaputt", encoding="utf-8")
        with self.assertRaises(LB.LibraryError):
            self.lib.put("material", {"name": "x"})
        self.assertEqual((self.root / LB.FILE).read_text(encoding="utf-8"), "{kaputt")

    def test_threads_lose_nothing(self):
        def run(k):
            for i in range(25):
                self.lib.put("material", {"name": f"{k}-{i}"})
        ts = [threading.Thread(target=run, args=(k,)) for k in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(len(self.lib.items("material")), 100)

    def test_processes_lose_nothing(self):
        sdk = str(HERE.parent)
        ps = [subprocess.Popen([sys.executable, "-c", WRITER, sdk, str(self.root), f"p{k}", "20"],
                               env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}) for k in range(4)]
        for p in ps:
            self.assertEqual(p.wait(timeout=60), 0)
        names = {x["name"] for x in LB.Library(self.root).items("material")}
        self.assertEqual(len(names), 80)
        self.assertEqual([f.name for f in self.root.iterdir() if f.name != LB.FILE], [], "keine Sperr- oder Temp-Datei bleibt liegen")


if __name__ == "__main__":
    unittest.main()
