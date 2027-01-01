# Interview notes

**Why Parquet?** Typed, compressed, portable columnar storage for the curated fact table. It is easy to inspect with DuckDB and recreate from archived API responses.

**Why DuckDB?** This is a small local analytical panel. DuckDB runs SQL directly on Parquet without a server, user management, or warehouse deployment.

**What is the grain?** One reporter × partner × year × flow × HS6 record at fixed classic totals, retaining the actual HS revision. Source snapshots are versions, not extra observations.

**How are rate limits handled?** Each narrow selection has bounded retries, exponential backoff, explicit 429 handling and Retry-After support. Batch collection has a configurable pause and `--max-new`; completed archives are reused offline.

**Why not compare company revenue to trade value?** Customs values cover goods crossing borders under reporting rules. Company revenue covers consolidated sales under financial accounting rules. Their populations and timing differ.

**How are aggregations valid?** World values are taken directly as source aggregates, never summed with bilateral rows. Selected-exporter shares require every configured exporter and a common revision in that year. China share joins on reporter, year, product, flow, and revision. Partner HHI is reported only where every partner was requested and the rows add up to World.

**What does missing mean?** `not_collected` means no archived request; `unavailable` means a verified zero-row response. Neither is zero trade. Null `primaryValue` is preserved and blocks publication.

**What are Comtrade limitations here?** Preview caps, possible source revisions and confidential adjustments, classification breaks, aggregate processing, and no independent national-source numeric reconciliation.

**Why this scope?** The project started with a 28-selection panel and grew to four exporters with every partner once one request was shown to return the full partner list. The original six-exporter/three-product scope would multiply API calls and comparability checks without improving this milestone's validity.

**What comes next in production?** Independently reconcile values, verify the H5/H6 product concordance, adopt a supported full-data API access strategy, add more exporters/products only when coverage is complete, and automate scheduled refresh with immutable versioning.
