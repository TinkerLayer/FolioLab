"""docs/INTEGRATION.md holds the integration protocol of every module: a new module, or a change of what a module takes
or gives (module.json accepts / produces), fails here until the protocol and the cross-module check are updated."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs" / "INTEGRATION.md"


def rows():
    """module id -> (takes cell, gives cell) from the table of section 1."""
    out = {}
    sec = DOC.read_text(encoding="utf-8").split("## 1.", 1)[1].split("## 2.", 1)[0]
    for line in sec.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 6 and re.fullmatch(r"[a-z]+", cells[0]):
            out[cells[0]] = (cells[2], cells[3])
    return out


class IntegrationProtocol(unittest.TestCase):
    def test_every_module_has_a_current_row(self):
        have = rows()
        for mj in sorted((ROOT / "modules").glob("*/module.json")):
            m = json.loads(mj.read_text(encoding="utf-8"))
            mid = mj.parent.name
            with self.subTest(module=mid):
                self.assertIn(mid, have, f"{mid}: add its row to docs/INTEGRATION.md section 1 and run the check of section 3")
                takes, gives = have[mid]
                for ext in m.get("accepts") or []:
                    if re.fullmatch(r"\.\d", ext):             # the numbered OPUS extensions are written as .0–.9
                        continue
                    self.assertIn(ext, takes.replace("`", " ").split(), f"{mid}: accepts {ext} is not in its 'Takes' cell; redo the integration check")
                for kind in m.get("produces") or []:
                    self.assertIn(kind, gives, f"{mid}: produces {kind} is not in its 'Gives' cell; redo the integration check")

    def test_no_row_for_a_module_that_is_gone(self):
        ids = {p.parent.name for p in (ROOT / "modules").glob("*/module.json")}
        self.assertEqual(sorted(set(rows()) - ids), [])

    def test_tickets_have_ids(self):
        text = DOC.read_text(encoding="utf-8")
        sec = text.split("## 4.", 1)[1].split("\n## ", 1)[0]          # the ticket list only, not section 5 (done)
        ids = re.findall(r"^\| (IN-\d+) \|", sec, re.M)
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        done = re.findall(r"^\| (IN-\d+) \|", text.split("## 5.", 1)[1], re.M) if "## 5." in text else []
        self.assertEqual(sorted(set(done) - set(ids)), [])              # every done entry names a ticket of section 4


if __name__ == "__main__":
    unittest.main()
