import json
import tempfile
import unittest
from pathlib import Path
from tools.audit_site import audit


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.slug = "smartfon-example"
        self.model = ["Example", "smartfon", 100, self.slug, "123456789a"]
        for p in ("app/index.html", "qidiruv/index.html", "index.html"):
            self.write(p, "<html><head><meta name='description' content=\"14 ta do'kon\"></head></html>")
        self.write("robots.txt", "User-agent: *")
        self.search([self.model])
        self.page()
        self.sitemap(["/", "/m/" + self.slug + "/"])

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, path, content):
        p = self.root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def search(self, rows):
        self.write("search.json", json.dumps(rows))

    def sitemap(self, paths):
        self.write("sitemap.xml", '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' +
                   "".join(f"<url><loc>https://allskidka.uz{x}</loc></url>" for x in paths) + "</urlset>")

    def page(self, price=100, canonical=None):
        product = {"@type": "Product", "offers": {"@type": "AggregateOffer",
                   "priceCurrency": "UZS", "lowPrice": price, "highPrice": 200, "offerCount": 2}}
        url = canonical or "https://allskidka.uz/m/" + self.slug + "/"
        self.write(f"m/{self.slug}/index.html", f'<link rel="canonical" href="{url}">' +
                   '<script type="application/ld+json">' + json.dumps([product]) + "</script>")

    def test_clean(self):
        self.assertEqual(audit(self.root)["errors"], [])

    def test_bad_price(self):
        self.page(price=99)
        self.assertTrue(any("inconsistent" in x for x in audit(self.root)["errors"]))

    def test_not_in_sitemap(self):
        self.sitemap(["/"])
        self.assertTrue(any("absent from sitemap" in x for x in audit(self.root)["errors"]))

    def test_missing_page(self):
        (self.root / f"m/{self.slug}/index.html").unlink()
        self.assertTrue(any("page missing" in x for x in audit(self.root)["errors"]))

    def test_duplicate_ids(self):
        self.search([self.model, ["Another", "smartfon", 200, "", self.model[4]]])
        self.assertTrue(any("Duplicate model ID" in x for x in audit(self.root)["errors"]))

    def test_bad_slug(self):
        self.search([["Example", "smartfon", 100, "../escape", "123456789a"]])
        self.assertTrue(any("invalid" in x for x in audit(self.root)["errors"]))

    def test_archive_warning(self):
        self.write("m/archived/index.html", "<html></html>")
        self.sitemap(["/", "/m/" + self.slug + "/", "/m/archived/"])
        self.assertFalse(audit(self.root)["errors"])
        self.assertEqual(audit(self.root)["metrics"]["retained_products_in_sitemap"], 1)

    def test_metadata_warning(self):
        self.write("app/index.html", "<meta content=\"13 ta do'kon\">")
        self.assertTrue(any("counts differ" in x for x in audit(self.root)["warnings"]))

    def test_canonical_mismatch(self):
        self.page(canonical="https://allskidka.uz/m/wrong/")
        self.assertTrue(any("Canonical mismatch" in x for x in audit(self.root)["errors"]))

    def test_invalid_sitemap(self):
        self.write("sitemap.xml", "not xml")
        self.assertTrue(any("Invalid sitemap" in x for x in audit(self.root)["errors"]))


if __name__ == "__main__":
    unittest.main()
