# Pilot validation evidence — 2026-09-11

## Initial state verified from disk

No applicable AGENTS.md was found in the project or checked ancestor locations.
The repository had a pyproject, editable local environment, import smoke test,
and one exploratory notebook with saved preview output (one row, 47 fields).
data/raw and data/processed contained only .gitkeep; no reusable pipeline or SQL
existed. Git reported the project files as untracked. No commit or push was made.
The original notebook and its historical outputs were retained.

The terminal sandbox failed before process launch with
`helper_unknown_error: setup refresh had errors`. The same failure affected
the alternative Node file reader. Reviewed execution outside the broken sandbox
allowed project-scoped work; this was not a Python dependency failure. Existing
Python 3.14.6 and requests 2.34.2, pandas 3.0.5, PyArrow 25.0.1, DuckDB 1.5.5
imported successfully. No new infrastructure or dependency was installed.

## Live result

A successful end-to-end run produced:

- Processed run: `20260911T174610975335Z_b5edaefa3cfa`
- 1 annual row; ordinary count = 1; separate count-only count = 1.
- Reporter 528, partner 0, flow X, period 2024, product 848620.
- Actual classification H6; original classification flag true.
- primaryValue = fobvalue = **21,954,389,537.433 current USD**.
- netWgt = altQty = **3,620,921 kg**.
- qty = 0 with qtyUnitCode = -1 and label N/A.
- grossWgt = 0; cifvalue = NULL.
- isReported = false; isAggregate = true.
- All four quantity/weight estimation flags false.

Exact URLs, timestamps, hashes, and all fields are in the linked raw metadata,
Parquet and quality report. The earlier direct live request returned the same
primaryValue and netWgt. This is a repeatability check against the same provider,
not an independent economic validation.

A real count request hit HTTP 429; the pipeline archived it and succeeded on its
second attempt. An initial implementation's count-shape assumption failed closed
before publishing data; it was corrected against both the archived response and
the official Python client's use of the envelope count. Failed evidence is retained.

## Cross-check boundary

Official product, reporter, partner, flow and data-item reference files confirm
the selection meanings. A separate request with the path explicitly set to H6
returned HTTP 200 with zero rows, despite the HS-as-reported result carrying H6.
This is preserved under
`data/raw/crosscheck_20260911T174636850079Z_94b3a3a077b6`.
It does not establish zero exports and is not treated as an equivalent query.
The API distinguishes search classification from actual record classification.

No independent Comtrade web-table or national-source numeric reconciliation was
completed. The pipeline is validated for this exact HS preview selection and its
archival/transformation path; the monetary result is not independently certified.
Before expanding the study, reconcile equivalent selection/valuation metadata
in the official portal and design extraction beyond preview limitations.

## Reproducibility and tests

Automated tests use deliberately fictional monetary values (123.5 USD), never
presented as real trade. They cover transport retry exhaustion, 429 and Retry-After,
server and client failures, API error envelopes, invalid JSON, schema drift,
null/zero/flag preservation, wrong selections, invalid types, duplicates,
preview caps and counts, exclusive writes, tampered raw-body checksums,
raw-to-Parquet-to-DuckDB equality, offline replay, no repeated-snapshot summation,
and failure without processed publication.

See the final verification entry below for executed test and notebook checks.


## Final executed verification

- `python -m pytest -q`: **53 passed** (offline synthetic tests).
- `python -m ruff check src tests`: passed.
- `python -m ruff format --check src tests`: passed (six files).
- `python -m pip check`: no broken requirements.
- Live API-to-DuckDB run: passed, including one archived 429 followed by success.
- Successful raw snapshot: `data/raw/20260911T174609215933Z_de1e05fce28e`.
- Real-data offline replay: `data/processed/20260911T175120021032Z_71bbcc04eac1`.
- All 47 Parquet source fields compared equal to the actual archived response.
- DuckDB returned count=1, sum(primaryValue)=21954389537.433 and
  sum(netWgt)=3620921.0, matching raw values.
- The 02 notebook executed successfully using the project-local .venv kernel;
  the source notebook remains output-free and the executed copy is in outputs.
- Jupyter emitted Windows event-loop fallback and local TCP kernel warnings,
  but all cells completed. No external notebook server was deployed.
- The new kernel registration is under .venv/share/jupyter/kernels; no global
  Python or user-wide kernel installation was changed.
- Existing raw snapshots, failed attempts and the exploratory notebook were retained.
- No commit, push, publication, bulk extraction, Power BI or cloud setup occurred.
