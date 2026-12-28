# AllSkidka release-quality review and handoff

Baseline: published-site repository, main at `e06bc5867f30495adc4dd94455fb894a1f323a3f`, 2026-12-28.
Scope: generated HTML, Git tree, search index, sitemap and selected product pages. The
collector, normalization/matching logic, history store, Telegram bot backend and
deployment generator were not present in this tree. No claims about their internals.

## Verified observations

- Home page reports 15,155 price checks, 14 stores and 129 discounts.
  Search index has 5,535 rows across seven categories. 1,791 rows have
  dedicated product routes, and 3,744 link via the app. No duplicate IDs/slugs,
  nonpositive prices or missing nonempty slug targets in the inspected index.
- 1,862 product HTML files exist; 71 product pages are in the sitemap but not
  in current search. Three examined retained pages explicitly disclosed older
  checks. Retention may be intentional; do not delete archives without approval.
  Distinguish archived/partial quotes from current deals in metadata, structured
  data and visible content. Do not imply a stale price is purchasable today.
- App HTML is 4,552,185 raw bytes, and search-page HTML is 1,751,282 bytes.
  These are uncompressed file sizes, not measured transfer sizes or load times.
  App metadata says 13 stores while home and methodology say 14.
- Product pages include Product/AggregateOffer and BreadcrumbList JSON-LD,
  cash values in UZS, comparisons, price-history graphs and Telegram alerts.
  A sampled product labeled two stores had two individual third-party merchants
  on a single marketplace, so define the distinction between stores/platforms
  and actual sellers wherever counts are displayed.
- The current GitHub tree contains deployment output, not editable generator
  source. Updating output directly risks the next generated price release
  overwriting fixes. Recent commits indicate multiple sequential publishing
  steps for a single day's data.

## Proposed work, in order

| Priority | Work | Acceptance check |
| --- | --- | --- |
| P0 | Review stale/partial offer policy | Active offers have explicit checked timestamps; stale offers are separately labeled and excluded from live discount/cheapest calculations and live AggregateOffer data. Archive navigation remains available where intended. |
| P0 | Model/price normalization QA | Review same SKU/model/storage/color/condition, marketplace seller identity, stock, cash vs installment prices and currency. Use a manually labeled cross-store test corpus, track match precision and investigate high-price anomalies. |
| P0 | Atomic generated publish | Generate the entire release into staging, run audit there, publish one consistent version including search, sitemap and pages; retain last good deployment on failure. |
| P1 | Reduce app/search initial payload | Split catalog from UI, load a small initial category chunk, paginate or lazily fetch details; measure compressed bytes, LCP/INP and low-end Android behavior. Measure before setting final budgets. |
| P1 | Shared site facts | Derive category counts, retailer counts, dates and metadata from one build snapshot; verify consistency before publish. |
| P1 | Product trust and usability | Define distinct inter-store savings and historical reductions; show source, checked timestamp and seller/marketplace; keyboard and narrow-mobile tests on homepage, search, product and Telegram app. |
| P2 | Growth and retention | Track search-to-product, outbound retailer click and alert subscription events without sensitive payloads. Evaluate repeat usage and transparent monetization that never buys organic ranking. |

Do not alter current public ranking commitments or brand design without owner review.
Treat this as a proposal, not an approved product-strategy change.

## Release validation tool

Run in the generated website root (Python 3 standard library only):

```sh
python tools/audit_site.py .
python -m unittest discover -s tests -v
```

Use the script from this proposal against a separate generated output directory
as needed: `python tools/audit_site.py /path/to/generated-site`.

It reports invalid search rows, duplicate IDs/slugs, missing sitemap targets,
missing active product pages, wrong canonicals, invalid/inconsistent product
offer metadata, metadata store-count drift and oversized HTML. Archived sitemap
pages and byte budgets are warnings, not failures, because archive policy and
budgets still require review. `--strict-warnings` is opt-in. It is static QA:
it does not verify retailer offers, matching correctness, bot behavior, stock,
discount truth, network performance or browser interactions. The first full run
on an actual generated directory is required before using it as a release gate;
10 synthetic unit tests passed during preparation.

## Coordination / handoff for the source maintainer (including Claude)

1. Read this file and inspect the validation script/tests. Confirm the snapshot
   and existing project decisions, especially archive retention and discount rules.
2. Share the source tree/repository location, generation entry point, build/test
   commands, schema for current offers and price history, bot/deployment architecture,
   and any existing roadmap. Do not share credential values or personal data.
3. Map each proposal to the actual generator or collector module. Identify
   conflicts with existing decisions and mark what is already implemented.
4. Use separate feature branches and pull requests; one contributor implements
   each issue at a time, the other reviews tests and output. No direct pushes to
   production, speculative schema migrations or parallel edits to generated pages.
5. Record acceptance criteria, evidence and status in shared project documentation.
   Run the validation against the complete generated output and add failing tests
   before resolving verified issues. The owner approves changes affecting production,
   ranking, pricing policy, analytics or commercial arrangements.
