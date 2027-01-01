# Decision Log

## ADR-001: V1 local analytical stack

- **Status:** Accepted
- **Date:** 2026-08-18
- **Decision:** Use Python, Parquet, and DuckDB for V1. Do not introduce PostgreSQL, Spark, Airflow, Docker, Kubernetes, or a cloud warehouse unless data volume or an explicit requirement justifies it.
- **Rationale:** The selected stack supports reproducible API ingestion, analytical SQL, data-quality testing, and Power BI delivery without unnecessary infrastructure.

## ADR-002: Learning-oriented delivery model

- **Status:** Superseded by ADR-003
- **Date:** 2026-08-18
- **Decision:** Automate mechanical setup and repetitive work while keeping high-learning-value API, pandas, SQL, data-modeling, and analytical decisions learner-owned and reviewable.
- **Rationale:** The project must be explainable by its owner in interviews, not merely executable.


## ADR-003: Implementation-led learning workflow

- **Status:** Accepted; supersedes ADR-002 and conflicting teaching instructions in the original brief.
- **Date:** 2026-09-11
- **Decision:** The assistant implements most code and mechanical work. The owner learns by running completed components, examining significant decisions, and completing focused 15–20 minute exercises. Explain completed meaningful units in Turkish; keep code and portfolio documentation in professional English. Do not require the owner to type foundational code or approve routine implementation steps.
- **Rationale:** Explicitly requested working preference, preserving interview-level understanding without line-by-line bottlenecks.
- **Unchanged:** Research scope, provenance, methodology, quality requirements, careful causal language and company attribution restrictions. Material scope/interpretation changes still require consultation.

## ADR-004: Bounded preview pilot and explicit source grain

- **Status:** Accepted
- **Date:** 2026-09-11
- **Decision:** Keep annual Netherlands → World exports of HS 848620 in 2024 as the only live pilot. Use the public preview HS-as-reported endpoint with explicit classic totals. Require one validated row and a matching separate count-only response below the preview cap. Preserve the actual classification revision and all source quality flags.
- **Rationale:** Preview is not a complete-dataset guarantee; implicit auxiliary dimensions and mixed revisions can cause double counting. Explicit H6 querying returned no rows and is not substituted for the successful HS search.
- **Limit:** This establishes a bounded technical pilot, not independent statistical validation. No independent portal/national-source monetary reconciliation was completed; record this before broader analytical claims or extraction.

## ADR-005: Immutable evidence, replay and snapshot-specific SQL

- **Status:** Accepted
- **Date:** 2026-09-11
- **Decision:** Archive response bytes before parsing with exclusive writes, UTC/UUID directories, request metadata, and SHA-256. Retain failed HTTP responses. Use bounded retries for transient failures, strict source schema validation, explicitly typed Parquet, and a DuckDB view over one snapshot. Create a new processed run on every replay.
- **Rationale:** Revisions and repeated downloads must remain auditable without overwrites or summing multiple versions. A strict source contract exposes upstream changes.
- **Tradeoffs:** Fixed schema changes require review; absolute DuckDB view paths need replay after relocation. Float64 preserves the source's approximate numeric representation; no claim of accounting-grade decimal precision is made. File immutability is enforced by application behavior, not OS permissions.


## ADR-006: Portfolio MVP panel and publication gate

- **Status:** Accepted; narrows the earlier broader V1 research target for this milestone.
- **Date:** 2026-09-25
- **Decision:** Publish a 2018–2024, Netherlands/Japan, World/China, HS 848620 panel. Reuse the pilot's one-selection source contract and immutable archives. Commit the small raw evidence and a quality-gated Parquet/coverage sample; regenerate DuckDB locally. Use Streamlit as a read-only presentation layer.
- **Rationale:** All 28 narrowly partitioned selections passed independent count checks. This panel supports valid selected-exporter and China-exposure analyses without claiming a global matrix. It is reproducible on a fresh clone.
- **Methodological boundary:** H5 is returned through 2021 and H6 from 2022; suppress cross-revision YoY growth. World is an UNSD aggregate, China is bilateral. No full-partner HHI, product mix, company-revenue comparison, or causal attribution is claimed.
- **Future work:** Reconcile national values, verify H5/H6 concordance, and expand reporters/products/partners only with complete coverage and a suitable API access strategy.

## ADR-007: All-partner panel and per-year shares

- **Status:** Accepted; extends ADR-006.
- **Date:** 2026-12-30
- **Decision:** Collect every partner for the Netherlands, Japan, the United States and the Republic of Korea, 2018-2025, HS 848620 exports, with `config/panel.json`. One request without `partnerCode` returns the World row and all partner rows for one reporter and year. The 2018-2024 two-exporter panel stays in the repository and can still be rebuilt with `config/mvp.json`.
- **Rationale:** Two partners could not show where equipment goes. The full list needs the same two calls per reporter and year, and allows a stronger check: partner rows must add up to the World row or publication fails.
- **Shares:** A missing exporter blanks that year's share of selected exporters but keeps the observed values. Previously the whole year disappeared for every exporter.
- **Taiwan:** Comtrade uses code 490, "Other Asia, nes". It is shown as "Taiwan (Other Asia, nes)" because the code can also hold Asian trade without a stated country.
- **Unchanged:** Growth stays empty across H5 to H6. The published HS2022/HS2017 correlation table lists no change for 8486, which suggests the scope is stable, but this is not yet treated as confirmation.

## ADR-008: China's import records and export control dates

- **Status:** Accepted; extends ADR-007.
- **Date:** 2026-12-30
- **Decision:** Add China's HS 848620 imports from every origin, 2018-2025, as a second panel in `config/panel.json`. Exports and imports share one published batch and are separated by `flowCode`. Keep sourced export control dates in `data/reference/export_controls.csv`.
- **Rationale:** Export records from four countries cannot show what China buys elsewhere. China's own records can.
- **Boundary:** Comtrade metadata lists China's import partner as "Origin" (checked for 2018, 2020, 2022, 2024 and 2025). A rise from Singapore or Malaysia therefore points to production there. It is not evidence of rerouting.
- **Never add the two flows:** they describe the same trade from two sides. `china_mirror.sql` compares them. For 2025 the sides disagree on the Netherlands: Dutch records fall, Chinese records rise.

## ADR-009: Retire the one-selection pilot

- **Status:** Accepted; retires the pilot commands from ADR-004 and ADR-005.
- **Date:** 2026-12-31
- **Decision:** Remove the pilot commands (`run`, `replay`), configuration, SQL and documents. The batch covers the same path: it archives, validates and rebuilds every selection offline.
- **Unchanged:** Immutable raw evidence, count checks, checksums and strict validation. The raw pilot responses stay in `data/raw/`, and the removed files stay in the Git history.
