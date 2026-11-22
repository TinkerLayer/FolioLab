"""The method sentences of the uncertainty report are LaTeX: a bare % would start a comment and swallow the rest of the line."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from labcalc import uncertainty as UN  # noqa: E402


class PercentSign(unittest.TestCase):
    def test_every_percent_is_escaped(self):
        for lang, texts in UN.TX.items():
            for key in ("gum", "mc"):
                self.assertIsNone(re.search(r"(?<!\\)%", texts[key]), f"{lang}/{key}: {texts[key]}")
                self.assertIn("\\%", texts[key])

    def test_sentence_still_formats(self):
        s = UN.TX["en"]["gum"].format(ys="F", c1="[1]", k="2", p="95", dof="")
        self.assertIn("about 95\\,\\%.", s)


if __name__ == "__main__":
    unittest.main()
