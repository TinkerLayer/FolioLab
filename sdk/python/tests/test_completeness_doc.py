"""docs/COMPLETENESS.md holds the feature completeness checklists (graphs, calculations, imports, report sections), the
addenda that grow them with every correction that fits more than one feature, and the CP tickets. This test keeps its
structure sound and checks the items a machine can check."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOC = ROOT / "docs" / "COMPLETENESS.md"
ITEM = re.compile(r"\b([GCIR])-(\d+)\b")


def section(text: str, n: int) -> str:
    part = text.split(f"\n## {n}.", 1)[1]
    return part.split("\n## ", 1)[0]


def cells(line: str) -> list[str]:
    """Cells of a table row; an escaped \\| belongs to the cell."""
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def rows(sec: str, first: str) -> list[list[str]]:
    return [cells(l) for l in sec.splitlines() if re.match(rf"^\| {first} \|", l)]


class CompletenessDoc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOC.read_text(encoding="utf-8")
        cls.items = rows(section(cls.text, 3), r"[GCIR]-\d+")

    def test_items_are_complete_and_numbered_without_gaps(self):
        self.assertTrue(self.items)
        ids = [r[0] for r in self.items]
        self.assertEqual(len(ids), len(set(ids)), "an item id is used twice")
        for cls_ in "GCIR":
            nums = sorted(int(i.split("-")[1]) for i in ids if i[0] == cls_)
            self.assertEqual(nums, list(range(1, len(nums) + 1)), f"{cls_} items are not numbered 1..n")
        for r in self.items:
            with self.subTest(item=r[0]):
                self.assertEqual(len(r), 4, "ID | Requirement | Origin | How it is checked")
                self.assertTrue(all(r), "every cell is filled: requirement, origin and how it is checked")

    def test_addenda_name_existing_items_and_what_was_checked(self):
        have = {r[0] for r in self.items}
        add = rows(section(self.text, 4), r"\d{4}-\d{2}-\d{2}")
        self.assertTrue(add)
        for r in add:
            with self.subTest(addendum=r[1][:40]):
                self.assertEqual(len(r), 5, "Date | Correction | Origin | Item | Existing features checked")
                self.assertTrue(all(r))
                named = {f"{a}-{b}" for a, b in ITEM.findall(r[3])}
                self.assertTrue(named, "an addendum adds or names a checklist item")
                self.assertEqual(sorted(named - have), [])

    def test_tickets_are_unique_and_done_entries_exist(self):
        open_ = [r[0] for r in rows(section(self.text, 5), r"CP-\d+")]
        self.assertEqual(len(open_), len(set(open_)))
        done = [r[0] for r in rows(section(self.text, 6), r"CP-\d+")]
        self.assertEqual(sorted(set(done) - set(open_)), [], "every done entry names a ticket of section 5")

    def test_every_module_with_figures_proves_its_figure_data(self):
        """G-8: a module that produces figures has tests/test_figure_data.py (or a test named test_every_..figure_has_its..
        in another test file), or an open CP ticket names the gap."""
        done = {r[0] for r in rows(section(self.text, 6), r"CP-\d+")}
        waived = " ".join(" ".join(r) for r in rows(section(self.text, 5), r"CP-\d+")
                          if r[0] not in done and "test_figure_data" in r[1])
        for mj in sorted((ROOT / "modules").glob("*/module.json")):
            if "figure" not in (json.loads(mj.read_text(encoding="utf-8")).get("produces") or []):
                continue
            mid = mj.parent.name
            with self.subTest(module=mid):
                tests = mj.parent / "tests"
                proven = (tests / "test_figure_data.py").exists() or any(
                    re.search(r"def test_every_(plotted_)?figure_has_its", p.read_text(encoding="utf-8", errors="replace"))
                    for p in tests.glob("test_*.py"))
                if not proven:
                    self.assertIn(mid, re.findall(r"[a-z]+", waived), f"{mid}: add tests/test_figure_data.py (G-8) or a CP ticket")

    def test_rules_point_here(self):
        self.assertIn("docs/COMPLETENESS.md", (ROOT / "docs" / "RULES.md").read_text(encoding="utf-8"))
        self.assertIn("COMPLETENESS.md", (ROOT / "docs" / "INTEGRATION.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
