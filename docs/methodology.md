# MVP methodology

## Source, scope, and grain

Source: [UN Comtrade public preview API](https://comtradeapi.un.org/public/v1/preview/C/A/HS), annual merchandise trade. Each configured request selects one reporter, partner, year, six-digit commodity, Export (X), secondary partner 0, customs total C00, mode of transport total 0, and classic breakdown. The separate count-only request must agree with the returned record count and remain below the 500-record preview cap. There is no pagination or claim that preview is suitable for a global extraction.

The MVP config is `config/mvp.json`: 2018–2024, reporters Netherlands (528) and Japan (392), partners World (0) and China (156), HS 848620. Each of the 28 selections yielded one validated row. This is a selected panel, not a complete trade universe. The original Netherlands 2024 pilot and its tests remain intact.

The analytical business grain is **reporter × partner × year × export flow × HS6**. The actual returned HS revision is retained; the full source grain also includes type, frequency, secondary partner, customs procedure, mode of transport, and source-specific `mosCode`, all fixed by the request contract. The batch rejects duplicate business keys at publication. Multiple snapshots for the same selection are *versions*; the newest completed manifest is selected, not summed.

## Classification and measures

The URL's `HS` classification requests the source's as-reported HS series. It is a search mode, not a guarantee of one revision. This sample returned H5 for 2018–2021 and H6 for 2022–2024. The code `848620` should not be treated as a seamless time series across that break without an independent concordance check. Annual SQL emits null YoY growth at the break and labels charts by revision. Within a year, selected-exporter shares require both reporters and a common actual revision.

`primaryValue` is a nominal current-USD customs trade value. It is nullable; missing is never filled with zero. Zero quantities with `qtyUnitCode=-1` are not zero machine shipments. Negative or nonfinite values fail source validation. The publication gate requires all 28 trade values non-null. Values are represented as source-like floating-point numbers, not accounting-grade decimals.

World is already a Comtrade aggregate. China is a bilateral partner row and is never added to World. China exposure is China value divided by the matching reporter/year/product/flow/revision World value. All 14 pairs in this sample have matching revisions and China does not exceed World. The source flags show World rows as UNSD aggregates and not directly reported, while China rows are directly reported. These flags describe source processing, not independently verified accuracy.

`share_of_selected_exporters` uses **Netherlands + Japan World values for the same year and HS6** as its denominator. It is not global market share or company market share. Partner concentration or HHI is omitted because only China is in the bilateral subset; calling that a full partner distribution would be misleading. Product mix is omitted because the defensible sample contains one HS6 code.

## Missingness, deduplication, provenance

A missing configured selection is `not_collected`; a verified zero-row API response is `unavailable`; neither means zero trade. A selection is `observed` only after payload validation, a matching count-only response, a matching request, and a SHA-256 verified archive. The publication gate refuses non-observed selections. Source schema drift, selection mismatches, duplicate source grain, count disagreement, cap contact, malformed values, and failures remain explicit errors. No records are silently dropped or aggregated in Python.

Each attempt's response body and metadata are archived before parsing. Metadata includes exact URL and parameters, HTTP status, UTC time, and SHA-256. Transport errors retain metadata without inventing a body. Completed manifests identify the chosen trade and count responses. Raw evidence is small enough for this repository and is committed. `data/published/` contains a compact, versioned Parquet fact table, coverage table, and quality report. Generated DuckDB databases in `data/processed/` are local; they can be rebuilt offline from raw snapshots. A hash detects changed bytes but is not a third-party authenticity signature.

## Interpretation limits

The preview and count checks establish completeness only for each narrow returned selection. They do not prove national reporting completeness, absence of confidentiality adjustments, or agreement with national statistical offices. No independent portal or national-source numeric reconciliation has been completed. 2024 data can be revised by the source after the archived download.

Exports are attributed to a reporting economy and partner in trade statistics. They are not sales of a particular manufacturer, company shipments, installed capacity, or corporate revenue. ASML, Applied Materials, and other financial statements use different entities, consolidation boundaries, periods, and measurement rules. Do not divide company revenue by these customs values or call the result market share.

The 2018–2019 trade-restriction period, 2020–2021 pandemic period, and 2022–2024 export-control period can be used as context. The charts are descriptive; they cannot attribute the changes to those events. No inflation adjustment or causal design is included.

For source field definitions, product references, and pilot validation details, see [pilot methodology](pilot_methodology.md) and [pilot validation](pilot_validation.md).
