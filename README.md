# Semiconductor equipment trade analytics

A reproducible, deliberately narrow UN Comtrade study of Netherlands and Japan exports of HS 848620 to the World aggregate and China, 2018–2024. It demonstrates API ingestion, archived source evidence, Parquet, DuckDB, analytical SQL, quality gates, and a compact Streamlit report. It does **not** estimate company revenue, shipments, or global market share.

## Questions and scope

- How did reported export values for these two exporters change within the same HS revision?
- What share of each exporter's World value went to China?
- How does each exporter contribute to the **two-exporter selected universe**?

The scope is 2 reporters × 2 partners × 7 years × 1 product = **28 annual selections**. World (partner 0) is an aggregate, while China (156) is bilateral. HS 848620 covers semiconductor device / integrated-circuit manufacturing machinery. The source returned H5 for 2018–2021 and H6 for 2022–2024. The SQL leaves 2022 YoY growth null across that revision change. All values are nominal current USD.

The broader six-exporter, three-product idea is future work. The public preview endpoint and its limits make a smaller, count-verified panel easier to defend. See [methodology](docs/methodology.md) and [pilot history](docs/pilot_methodology.md).

## Architecture

```mermaid
flowchart LR
    A[UN Comtrade preview API] --> B[Immutable raw bodies + metadata + SHA-256]
    B --> C[Contract and count validation]
    C --> D[Curated Parquet fact_trade]
    D --> E[DuckDB SQL + quality gate]
    E --> F[Published sample + Streamlit]
```

The 28 successful raw selection snapshots are versioned in `data/raw/`. Each selection makes one trade request and a separate count-only request. A snapshot is selected by its query key and latest completed manifest; repeated downloads are versions, never additive observations. `data/published/` contains the complete 28-row portfolio dataset, coverage table, and quality report. Generated DuckDB databases remain local.

## Run from a fresh Windows clone

Install Python 3.11–3.14 (tested with 3.14.6), then in PowerShell:

```powershell
git clone https://github.com/denisilhan/semiconductor-trade-analytics.git
cd semiconductor-trade-analytics
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[app,dev]"
.\.venv\Scripts\python.exe -m semiconductor_intelligence.batch --config config/mvp.json
```

The last command is **offline by default**. It rebuilds Parquet and DuckDB from the committed raw snapshots. If `py -3.14` is unavailable, use an installed Python 3.11–3.14 executable for the venv. No API key or environment variable is required.

To run a SQL analysis against the newest regenerated batch:

```powershell
$batch = Get-ChildItem data/processed -Directory -Filter batch_* | Sort-Object Name | Select-Object -Last 1
.\.venv\Scripts\python.exe -m semiconductor_intelligence.pipeline query (Join-Path $batch.FullName "analysis.duckdb") --sql sql/annual_world.sql
.\.venv\Scripts\python.exe -m semiconductor_intelligence.pipeline query (Join-Path $batch.FullName "analysis.duckdb") --sql sql/china_exposure.sql
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The app reads the committed published dataset and never calls the API. To intentionally collect missing configured selections in a changed scope, run `batch` with `--max-new N --pause 3`. Each run reuses completed snapshots first. Do not add World totals to bilateral partners or sum repeated snapshots. A complete generated batch can be quality-gated with:

```powershell
.\.venv\Scripts\python.exe -m semiconductor_intelligence.publication $batch.FullName
```

Publication refuses missing selections, null trade values, duplicate business grain, and inconsistent bilateral/World pairs. It creates a new versioned folder rather than overwriting one.

## Analytical outputs

- `sql/annual_world.sql`: annual World values, share of selected exporters, same-revision YoY growth.
- `sql/china_exposure.sql`: China's share of matching World total for each reporter/year.
- `sql/quality_coverage.sql`: observed, unavailable, or not yet collected selection status.
- `app.py`: exporter comparison, China exposure, and methodology/quality views.

The business grain is reporter × partner × year × export flow × HS6, with actual classification revision retained. Auxiliary source dimensions are fixed to classic totals. `fact_trade` carries only analytical columns and source snapshot/hash/time identifiers; the exact 47-field source record remains archived. `dim_country`, `dim_product`, and `dim_time` are simple DuckDB views to make exploration easier.

The main limitation is the H5→H6 classification break. Source quality flags also differ: World rows are UNSD aggregates and not directly reported; China bilateral rows in this sample are directly reported. No independent national-source numerical reconciliation has been completed. Trade data measures customs value and is not comparable to ASML or other company revenue. Descriptive changes near policy or pandemic periods do not establish causality.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app.py src tests
.\.venv\Scripts\python.exe -m ruff format --check app.py src tests
.\.venv\Scripts\python.exe -m pip check
```

Tests use fictional fixtures and do not call the API. See [interview notes](docs/interview-notes.md), [decision log](docs/decisions.md), and [original pilot validation](docs/pilot_validation.md).

## Project layout

```text
config/          Pilot and 28-selection MVP scopes
data/raw/        Archived API responses and metadata
data/processed/  Local generated Parquet and DuckDB runs (ignored)
data/published/  Quality-gated portable MVP sample
docs/            Methodology, decisions, pilot evidence, interview notes
notebooks/       Original exploration and pilot replay notebook
sql/             Reusable analytical queries
src/             API client, validation, batch and publication pipeline
tests/           Offline contract and analysis tests
app.py           Read-only Streamlit report
```
