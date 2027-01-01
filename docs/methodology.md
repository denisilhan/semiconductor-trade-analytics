# Methodology

## Source and scope

Source: [UN Comtrade public preview API](https://comtradeapi.un.org/public/v1/preview/C/A/HS), annual merchandise trade, HS 848620, 2018–2025. `config/panel.json` holds two panels:

| Panel | Declared by | Partners | Selections |
|---|---|---|---|
| Exports | Netherlands 528, Japan 392, United States 842, Republic of Korea 410 | World and every destination | 32 |
| Imports | China 156 | World and every origin | 8 |

A selection is one reporter, year, product and flow. Secondary partner, customs procedure and transport mode are fixed to their totals. The request leaves out `partnerCode`, so the source returns one World row and every partner row. Row counts must match a separate count-only request and stay below the 500-record preview cap. This is a selected panel, not a complete trade universe.

One row is one **reporter × partner × year × flow × HS6** record with its actual HS revision. Repeated downloads are versions: the newest complete snapshot is used and versions are never added.

## Classification and values

- **HS revision:** the API is asked for data as reported. It returned H5 for 2018–2021 and H6 for 2022–2025. Growth is left empty across that break. The published [HS2022/HS2017 correlation table](https://www.customs.go.jp/roo/text/HS2022-HS2017.pdf) lists no change for 8486, which suggests a stable scope but is not treated as confirmation.
- **Value:** `primaryValue` is a nominal current-USD customs value with no inflation adjustment. A missing value stays missing and blocks publication.
- **Quantity:** `qtyUnitCode = -1` means that no usable unit exists. A zero there is not zero machines.
- **Exports and imports:** exports are valued FOB and name the last known destination. China's imports are valued CIF and name the **country of origin**. `china_mirror.sql` compares the two sides; they are never added.

## Measures

- **Selected-exporter share:** the denominator is the sum of the configured exporters' World values. It is empty for a year in which an exporter is missing or HS revisions differ; observed values stay visible. Adding an exporter lowers everyone's share without any real change in trade. It is not a global or company market share.
- **China share:** exports to China divided by the World value of the same reporter, year, product, flow and HS revision.
- **Concentration (HHI):** the sum of squared destination shares, from 0 (spread out) to 1 (one destination), for selections that requested every partner. Unspecified areas count as one destination.
- **Taiwan:** the source uses code 490, "Other Asia, nes", [for Taiwan](https://comtradewiki.azurewebsites.net/?p=284). The code can also hold Asian trade without a stated country.

## Quality checks

1. Every response body is archived before parsing, with its URL, parameters, time, HTTP status and SHA-256. Existing files are never overwritten.
2. Validation rejects schema changes, wrong selections, invalid types, negative or nonfinite values, duplicate rows and count mismatches.
3. Each configured selection is `observed`, `unavailable` (the source confirmed zero rows) or `not_collected`. None of these means zero trade.
4. Publication requires every selection to be observed, no missing values or duplicates, no partner larger than World, and partner rows that add up to World.

The last check tests completeness inside one source. It is not independent validation: no comparison with national statistics has been made. A hash detects changed bytes but is not proof of authenticity.

## Limits of interpretation

- Customs values are not company revenue, unit shipments or installed capacity.
- A rise in China's imports from Singapore or Malaysia points to production there. It is not evidence of rerouting.
- The two sides can disagree. For 2025, Dutch records show falling exports to China while Chinese records show rising imports from the Netherlands.
- `data/reference/export_controls.csv` lists the main equipment rules with their effective dates and sources, not every measure. Annual data cannot show that a rule caused a change.
- 2025 values are recent and may be revised by the source.

## Earlier versions

The project started as a one-selection pilot, which is kept in the Git history. The first published panel had 28 selections: the Netherlands and Japan, World and China, 2018–2024 (`config/mvp.json`). It can still be rebuilt from the raw archive.
