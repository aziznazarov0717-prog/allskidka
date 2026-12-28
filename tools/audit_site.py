#!/usr/bin/env python3
"""Validate the generated AllSkidka site before publication. No network access."""
import argparse
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

ORIGIN = "https://allskidka.uz"
CATEGORIES = {"smartfon", "televizor", "muzlatgich", "konditsioner",
              "kir_yuvish", "noutbuk", "planshet"}
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
MODEL_ID = re.compile(r"[a-f0-9]{10}\Z")


class Page(HTMLParser):
    def __init__(self, path):
        super().__init__(convert_charrefs=True)
        self.canonical = None
        self.description = ""
        self.schema = []
        self.in_schema = False
        self.parts = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical = a.get("href")
        if tag == "meta" and a.get("name") == "description":
            self.description = a.get("content", "")
        if tag == "script" and a.get("type") == "application/ld+json":
            self.in_schema = True
            self.parts = []

    def handle_data(self, data):
        if self.in_schema:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.in_schema:
            self.in_schema = False
            value = json.loads("".join(self.parts))
            self.schema.extend(value if isinstance(value, list) else [value])


def audit(root, budget=1_000_000):
    root = Path(root)
    errors, warnings = [], []
    metrics = {}
    for name in ("index.html", "app/index.html", "qidiruv/index.html",
                 "search.json", "sitemap.xml", "robots.txt"):
        if not (root / name).is_file():
            errors.append(f"Missing required file: {name}")
    if errors:
        return {"errors": errors, "warnings": warnings, "metrics": metrics}
    for name in ("app/index.html", "qidiruv/index.html"):
        size = (root / name).stat().st_size
        metrics[name + " bytes"] = size
        if size > budget:
            warnings.append(f"{name}: {size:,} raw bytes exceed {budget:,} byte review budget")
    try:
        rows = json.loads((root / "search.json").read_text(encoding="utf-8"))
        if not isinstance(rows, list):
            raise ValueError("expected a JSON array")
    except (OSError, ValueError) as exc:
        errors.append(f"Invalid search.json: {exc}")
        return {"errors": errors, "warnings": warnings, "metrics": metrics}
    active, ids, categories = {}, set(), Counter()
    app_only = 0
    for i, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != 5:
            errors.append(f"search row {i}: expected five fields")
            continue
        name, cat, price, slug, model_id = row
        if (not isinstance(name, str) or not name.strip()
                or not isinstance(cat, str) or cat not in CATEGORIES
                or type(price) is not int or price <= 0
                or not isinstance(slug, str)
                or not isinstance(model_id, str) or not MODEL_ID.fullmatch(model_id)
                or (slug and not SLUG.fullmatch(slug))):
            errors.append(f"search row {i}: invalid name, category, price, slug or ID")
            continue
        categories[cat] += 1
        if model_id in ids:
            errors.append(f"Duplicate model ID: {model_id}")
        ids.add(model_id)
        if not slug:
            app_only += 1
            continue
        if slug in active:
            errors.append(f"Duplicate product slug: {slug}")
        active[slug] = price
    metrics.update(search_rows=len(rows), active_product_pages=len(active),
                   app_only_rows=app_only, categories=dict(categories))

    # Sitemap contains both current and retained product pages. Retention is a
    # product decision, so report rather than reject archived pages.
    try:
        xml = ET.parse(root / "sitemap.xml")
        urls = [x.text or "" for x in xml.findall(".//{*}loc")]
    except (OSError, ET.ParseError) as exc:
        errors.append(f"Invalid sitemap.xml: {exc}")
        urls = []
    if not urls:
        errors.append("Sitemap has no URLs")
    sitemap = set()
    for url in urls:
        p = urlsplit(url)
        if (p.scheme != "https" or p.netloc != "allskidka.uz" or p.query
                or p.fragment or not p.path.startswith("/") or not p.path.endswith("/")
                or ".." in p.path.split("/") or "%" in p.path):
            errors.append(f"Noncanonical sitemap URL: {url}")
            continue
        if p.path in sitemap:
            errors.append(f"Duplicate sitemap URL: {url}")
        sitemap.add(p.path)
        if not (root / p.path.strip("/") / "index.html").is_file():
            errors.append(f"Sitemap target missing: {p.path}")
    metrics["sitemap_urls"] = len(sitemap)
    archived = sorted(p for p in sitemap if re.fullmatch(r"/m/[^/]+/", p)
                      and p.strip("/").split("/")[1] not in active)
    metrics["retained_products_in_sitemap"] = len(archived)
    if archived:
        warnings.append(f"{len(archived)} sitemap product pages are absent from active search; review archive/freshness policy")
    for slug, price in active.items():
        rel = f"/m/{slug}/"
        path = root / "m" / slug / "index.html"
        if rel not in sitemap:
            errors.append(f"Active product absent from sitemap: {slug}")
        if not path.is_file():
            errors.append(f"Active product page missing: {slug}")
            continue
        try:
            page = Page(path)
            if page.canonical != ORIGIN + rel:
                errors.append(f"Canonical mismatch: {slug}")
            products = [x for x in page.schema if isinstance(x, dict)
                        and x.get("@type") == "Product"]
            if len(products) != 1:
                errors.append(f"Expected one Product JSON-LD: {slug}")
                continue
            offers = products[0].get("offers")
            if not isinstance(offers, dict):
                errors.append(f"Missing Product offers: {slug}")
                continue
            if (offers.get("@type") != "AggregateOffer"
                    or offers.get("priceCurrency") != "UZS"
                    or offers.get("lowPrice") != price
                    or type(offers.get("highPrice")) is not int
                    or offers["highPrice"] < price
                    or type(offers.get("offerCount")) is not int
                    or offers["offerCount"] < 1):
                errors.append(f"Invalid or inconsistent aggregate prices/offers: {slug}")
        except (OSError, ValueError) as exc:
            errors.append(f"Cannot parse {slug}: {exc}")

    # Count promises should agree across generated metadata.
    counts = {}
    for rel in ("index.html", "app/index.html", "qanday-ishlaymiz/index.html"):
        path = root / rel
        if not path.is_file():
            continue
        # Only metadata is required; avoid parsing embedded multi-MB datasets.
        with path.open(encoding="utf-8") as f:
            head = f.read(8192).split("</head>", 1)[0]
        match = re.search(r"\b(\d+)\s+ta\s+do['’‘]kon", head, re.I)
        if match:
            counts[rel] = int(match.group(1))
    metrics["metadata_retailer_counts"] = counts
    if len(set(counts.values())) > 1:
        warnings.append("Retailer counts differ across metadata: " + str(counts))
    return {"errors": errors, "warnings": warnings, "metrics": metrics}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", nargs="?", default=".", help="generated website directory")
    parser.add_argument("--byte-budget", type=int, default=1_000_000,
                        help="raw HTML size warning threshold (not a network measurement)")
    parser.add_argument("--strict-warnings", action="store_true")
    args = parser.parse_args()
    if args.byte_budget <= 0:
        parser.error("--byte-budget must be positive")
    report = audit(args.root, args.byte_budget)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(bool(report["errors"] or (args.strict_warnings and report["warnings"])))


if __name__ == "__main__":
    sys.exit(main())
