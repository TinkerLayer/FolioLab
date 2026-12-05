"""docs/RULES.md, the parts a machine can check: a module cannot silently skip the shared connections."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
# Holds the shared library that the other modules read; it has no results of its own to report.
NO_REPORT = {"bibliothek"}


def ready_modules():
    out = []
    for p in sorted((ROOT / "modules").glob("*/module.json")):
        info = json.loads(p.read_text("utf-8"))
        if info.get("status") == "ready":
            out.append((info, p.parent))
    return out


def page_of(folder):
    pages = sorted(folder.rglob("static/index.html"))
    return pages[0].read_text("utf-8") if pages else ""


def code_of(folder):
    """The module's own code plus the shared section code it imports (labsection and SDK packages such as labechem): a
    module may hand its report sections to the SDK instead of keeping a copy (rule 2)."""
    own = "\n".join(p.read_text("utf-8", errors="ignore") for p in sorted(folder.rglob("*.py")) if "tests" not in p.parts)
    sdk = ROOT / "sdk" / "python"
    used = set(re.findall(r"^\s*(?:from|import)\s+(lab\w+)", own, re.M))
    files = [sdk / "labsection.py"] if "labsection" in used else []
    files += [p for m in sorted(used) if (sdk / m / "__init__.py").is_file() for p in sorted((sdk / m).glob("*.py"))]
    return "\n".join([own] + [p.read_text("utf-8", errors="ignore") for p in files])


class EveryModule(unittest.TestCase):
    def reporting(self):
        return [(m, d) for m, d in ready_modules() if m["id"] not in NO_REPORT]

    def test_there_are_modules_to_check(self):
        self.assertGreaterEqual(len(self.reporting()), 8)

    def test_it_speaks_both_languages(self):
        for m, _ in ready_modules():
            for key in ("name", "name_en", "description", "description_en"):
                self.assertTrue(str(m.get(key) or "").strip(), f"{m['id']}: {key}")

    def test_its_results_can_go_to_a_report_and_refresh(self):
        for m, folder in self.reporting():
            bundle = m.get("bundle") or {}
            self.assertTrue(bundle.get("build") and bundle.get("rebuild"), f"{m['id']}: bundle endpoints")
            self.assertIn("/lab/sdk.js", page_of(folder), f"{m['id']}: the page does not load the shared tools")

    def test_its_numbers_can_show_how_they_were_calculated(self):
        for m, folder in ready_modules():
            page = page_of(folder)
            self.assertTrue("/lab/sdk.js" in page or "/lab/disclose.mjs" in page, f"{m['id']}: no result disclosure on the page")

    def test_its_values_and_graphs_can_be_reached_from_the_module(self):
        for m, folder in self.reporting():
            page = page_of(folder)
            self.assertTrue('id="labBtn"' in page or "Lab.openValues" in page,
                            f"{m['id']}: no way to open the Values window from the module")

    def test_what_it_calculates_is_offered_as_values_with_a_group(self):
        for m, folder in self.reporting():
            code = code_of(folder)
            self.assertTrue("describe_values" in code or ".add_value(" in code, f"{m['id']}: no value catalogue")

    def test_its_figures_can_be_shown_in_the_module(self):
        for m, folder in self.reporting():
            if "add_figure(" not in code_of(folder):
                continue
            self.assertTrue(re.search(r"build:\s*(async\s*)?\(?\{[^}]*\bview\b", page_of(folder)),
                            f"{m['id']}: build() does not take the live view")


if __name__ == "__main__":
    unittest.main()
