"""Search: spelling variants of one word find the same entries (Zellulose / Cellulose, Aluminium / Aluminum)."""
import unittest


def ids(q, lang="de", kinds=None):
    from werk import finder
    r = finder.search(q, lang, limit=500, kinds=kinds)
    return {it["id"] for g in r["groups"] for it in g["items"]}


class SpellingVariants(unittest.TestCase):
    def test_variants_of_a_word(self):
        from werk import finder
        self.assertEqual(finder.variants("zellulose"), ["zellulose", "cellulose"])
        self.assertEqual(finder.variants("cellulosefaser"), ["cellulosefaser", "zellulosefaser"])
        self.assertEqual(finder.variants("aluminum"), ["aluminum", "aluminium"])
        self.assertEqual(finder.variants("stahl"), ["stahl"])
        self.assertEqual(finder.alternatives("zellulose faser"), ["zellulose faser", "cellulose faser"])

    def test_zellulose_finds_what_cellulose_finds(self):
        cel = ids("Cellulose")
        self.assertTrue(cel)
        zel = ids("Zellulose")
        self.assertTrue(cel <= zel, sorted(cel - zel)[:5])
        self.assertTrue(ids("Zellulose", "en"))

    def test_aluminum_finds_aluminium(self):
        self.assertTrue(ids("Aluminium"))
        self.assertTrue(ids("Aluminium") <= ids("Aluminum"))

    def test_plain_queries_are_unchanged(self):
        self.assertEqual(ids("Poisson"), ids("poisson"))
        self.assertFalse(ids("qqqzzz"))


if __name__ == "__main__":
    unittest.main()
