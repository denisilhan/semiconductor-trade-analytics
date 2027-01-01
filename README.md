# Chipmaking Equipment Trade

Where chip-making machines go, 2018–2025

**[Open the interactive 3D globe](https://denisilhan.github.io/semiconductor-trade-analytics/)** (runs in the browser, nothing to install)

Everyone talks about chips. This project follows the machines that make them, because they hint at where future chips can be made.

![Report overview: who bought and who sold chip-making machines](docs/images/report.png)

## What the data shows

- **China's share of these exports rose, then fell.** China took 23% of the four sellers' exports in 2022, 45% in 2024 and 35% in 2025.
- **Taiwan moved the other way.** Sales there fell from $16.9bn in 2022 to $7.7bn in 2024, then rose to $14.1bn in 2025.
- **China did not buy less overall.** The four sellers report $5.2bn less sold to China in 2025. China's own records show total imports going up, from $33.5bn to $34.7bn.
- **More of China's machines were made in Southeast Asia.** From 2024 to 2025, imports made in Malaysia rose from $1.6bn to $3.4bn, and those made in Singapore from $4.9bn to $5.7bn.

The four sellers are the Netherlands, Japan, the United States and South Korea. China records the country where goods were made, so the last point shows production in those countries, not machines being rerouted. None of this proves that export controls caused a change.

## What is counted

Machines that make chips, customs code HS 848620. Chips, spare parts and display-making machines are not included. The data covers the exports of the four sellers to every country, and China's imports from every country of origin. See the [project brief](docs/project_brief.md) for a plain explanation.

## How it works

```mermaid
flowchart LR
    A[UN Comtrade API] --> B[Raw responses + checksums]
    B --> C[Validation]
    C --> D[Parquet]
    D --> E[DuckDB SQL + quality checks]
    E --> F[Streamlit report and 3D page]
```

1. Download each country and year, and keep the original response with its SHA-256 checksum.
2. Check every row against the request and a separate row count.
3. Write clean tables to Parquet and analyse them with SQL in DuckDB.
4. Publish only if nothing is missing or duplicated and partner countries add up to the reported World total.
5. Show the published data in a Streamlit report and a 3D globe page. Neither calls the API.

## Run it

Python 3.11 or newer, in PowerShell:

```powershell
git clone https://github.com/denisilhan/semiconductor-trade-analytics.git
cd semiconductor-trade-analytics
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[app,dev]"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

The 3D page is [online](https://denisilhan.github.io/semiconductor-trade-analytics/). To open your own copy, double-click `web/index.html`.

To rebuild the data from the saved responses, without using the API:

```powershell
.\.venv\Scripts\python.exe -m semiconductor_intelligence.batch --config config/panel.json
```

It prints the new folder. Run any query in `sql/` on it, or pass it through the quality checks and publish it:

```powershell
.\.venv\Scripts\python.exe -m semiconductor_intelligence.pipeline query <folder>\analysis.duckdb --sql sql/partner_flows.sql
.\.venv\Scripts\python.exe -m semiconductor_intelligence.publication <folder>
```

To download selections that are missing, add `--max-new 5 --pause 3` to the batch command. No API key is needed.

Tests and style checks:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check app.py src tests
```

## Limits

- Customs values are not company revenue, machine counts or world market share.
- The product code has a new edition from 2022, so 2021 and 2022 are not compared.
- Exports and China's imports are two records of the same trade. They are never added, and they do not match exactly.
- Trade with Taiwan is published as "Other Asia, nes", which can also hold Asian trade without a stated country.
- The numbers have not been checked against national statistics, and 2025 may still be revised.

More in [methodology](docs/methodology.md), [decisions](docs/decisions.md) and [interview notes](docs/interview-notes.md).

## Folders

| Folder | Content |
|---|---|
| `config/` | Which countries, years and products to collect |
| `data/raw/` | Original API responses with checksums |
| `data/published/` | Checked datasets used by the report |
| `data/reference/` | Export control dates with sources |
| `src/` | Download, validation, batch and publication code |
| `sql/` | Analysis queries |
| `app.py` | Streamlit report |
| `web/` | 3D globe page |
| `notebooks/` | Early exploration, not part of the pipeline |
| `tests/` | Offline tests |
