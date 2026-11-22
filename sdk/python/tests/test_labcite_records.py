"""labcite.cite_record, shared records and key aliases."""
import re
import unittest

import labbundle as LB
import labcite


def bundle(module="tga"):
    return LB.Bundle(module, module.upper(), "Probe", lang="en")


class SharedRecordsTest(unittest.TestCase):
    def test_shared_records_are_valid_and_complete(self):
        for k, rec in labcite.SHARED.items():
            self.assertEqual(labcite.errors(rec), [], k)
            self.assertTrue(rec.get("doi"), k)

    def test_savitzky_facts(self):
        r = labcite.SHARED["savitzky1964"]
        self.assertEqual((r["doi"], r["year"], r["volume"], r["pages"], r["container"]),
                         ("10.1021/ac60214a047", "1964", "36", "1627-1639", "Analytical Chemistry"))

    def test_aliases_point_to_known_records(self):
        for old, canon in labcite.ALIASES.items():
            self.assertIsNotNone(labcite.record(canon), (old, canon))
        for old in labcite.ALIAS_SCOPE:
            self.assertIn(old, labcite.ALIASES)


class CiteRecordTest(unittest.TestCase):
    def test_shared_key_and_sources_fallback(self):
        b = bundle("ftir")
        self.assertEqual(labcite.cite_record(b, "savitzky1964"), "savitzky1964")
        self.assertEqual(labcite.cite_record(b, "codata2022"), "codata2022")        # from labcalc.sources.REFS
        self.assertEqual([c["key"] for c in b.items if c["kind"] == "citation"], ["savitzky1964", "codata2022"])
        self.assertIn("10.1021/ac60214a047", b.bib[0])

    def test_same_output_from_every_module(self):
        bibs = []
        for m in ("ftir", "tga", "werkstoffe", "datenaufbereitung"):
            b = bundle(m)
            labcite.cite_record(b, "savitzky1964")
            bibs.append(b.bib[0])
        self.assertEqual(len(set(bibs)), 1)

    def test_old_key_resolves_to_canonical_entry(self):
        b = bundle("tga")
        self.assertEqual(labcite.cite_record(b, "savgol"), "savitzky1964")          # old short name
        self.assertEqual(labcite.cite_record(b, "tga-savgol"), "savitzky1964")      # old full key

    def test_alias_entry_written_for_the_module_that_used_it(self):
        b = bundle("tga")
        labcite.cite_record(b, "savitzky1964")
        keys = re.findall(r"^@\w+\{([^,]+),", "\n".join(b.bib), re.M)
        self.assertEqual(keys, ["savitzky1964", "tga-savgol"])
        self.assertEqual([c["key"] for c in b.items if c["kind"] == "citation"], ["savitzky1964"])   # listed once
        a, c = b.bib
        self.assertEqual(a.split("\n", 1)[1], c.split("\n", 1)[1])                  # same fields
        d = b.to_dict()
        self.assertIn("tga-savgol", __import__("base64").b64decode(d["files"]["refs.bib"]).decode())

    def test_no_alias_for_other_modules(self):
        b = bundle("ftir")
        labcite.cite_record(b, "savitzky1964")
        self.assertEqual(len(b.bib), 1)
        b = bundle("elementrechner")
        labcite.cite_record(b, "ciaaw2021")
        self.assertEqual(len(b.bib), 2)
        self.assertIn("{er-ciaaw2021,", b.bib[1])

    def test_citing_twice_is_harmless(self):
        b = bundle("tga")
        labcite.cite_record(b, "savitzky1964")
        labcite.cite_record(b, "savitzky1964")
        self.assertEqual(len(b.bib), 2)
        self.assertEqual(b.warnings, [])

    def test_own_table_and_prefix(self):
        refs = {"iso-x": {"type": "standard", "title": "ISO X", "container": "ISO", "year": "2020"}}
        b = bundle("tga")
        self.assertEqual(labcite.cite_record(b, "iso-x", refs=refs, prefix="tga-"), "tga-iso-x")
        self.assertIn("ISO X", b.bib[0])

    def test_record_dict_gets_stable_key(self):
        rec = {"type": "article", "authors": "Doe, J.", "title": "T", "container": "J", "year": "2020"}
        b1, b2 = bundle(), bundle()
        k1, k2 = labcite.cite_record(b1, rec, prefix="lib"), labcite.cite_record(b2, dict(rec), prefix="lib")
        self.assertEqual(k1, k2)
        self.assertTrue(k1.startswith("lib-doe-2020-"))
        self.assertEqual(labcite.cite_record(b1, rec), labcite.key_for("src", rec))

    def test_unknown_key(self):
        with self.assertRaises(KeyError):
            labcite.cite_record(bundle(), "no-such-source")

    def test_shared_record_beats_an_older_local_copy(self):
        refs = {"codata2022": {"type": "web", "title": "local", "url": "https://example.org/x"}}
        b = bundle("rechner")
        labcite.cite_record(b, "codata2022", refs=refs)
        self.assertNotIn("local", b.bib[0])        # canonical key: the shared record is the source of truth


class BibAliasTest(unittest.TestCase):
    def test_unknown_key_or_taken_name(self):
        b = bundle()
        b.add_citation("a", "misc", title="A")
        b.add_citation("b", "misc", title="B")
        self.assertFalse(b.add_bib_alias("x", "nope"))
        self.assertFalse(b.add_bib_alias("b", "a"))
        self.assertFalse(b.add_bib_alias("a", "a"))
        self.assertTrue(b.add_bib_alias("c", "a"))
        self.assertIn("@misc{c,", b.bib[-1])


if __name__ == "__main__":
    unittest.main()
