# UN Comtrade pilot: contract, provenance, and limitations

## Verified scope

The configured selection is Netherlands (528) → World (0), Export (X), 2024,
HS 848620, annual merchandise trade. This is a technical pilot, not the full
2007–2024 research dataset. No country/year loops, company attribution, market
shares, or causal claims are supported by this extract.

HS 848620 covers machinery principally or solely used to manufacture semiconductor
devices or electronic integrated circuits. It does not identify a manufacturer,
brand, or individual technology. Wafer/boule machinery, flat-panel machinery, and
parts have other subheadings. The official H6 product reference confirms the pilot
description; H6 identifies HS 2022. Requesting HS means "as reported"; always
retain the actual returned classificationCode.

## Request contract

Endpoint: `https://comtradeapi.un.org/public/v1/preview/C/A/HS`

| Parameter | Pilot | Meaning |
| --- | --- | --- |
| typeCode / freqCode (path) | C / A | Merchandise / annual |
| clCode (path) | HS | As-reported HS; actual revision retained in the row |
| reporterCode | 528 | Netherlands, reporting economy |
| partnerCode | 0 | World aggregate, not a bilateral country |
| flowCode | X | Export |
| period | 2024 | Calendar year |
| cmdCode | 848620 | One six-digit product code, kept as text |
| partner2Code | 0 | Secondary partner total |
| customsCode | C00 | Total customs/statistical procedures |
| motCode | 0 | Total modes of transport |
| breakdownMode | classic | Partner/product breakdown; no extended subdivisions |
| includeDesc | true | Request labels; labels remain nullable |
| maxRecords | 500 | Public preview cap, not pagination |
| countOnly | false / true | Records first, a separate matching count request second |

The source selection is restricted to one annual HS6 record. Configuration accepts
one reporter, partner, flow, and year at a time; comma lists, wildcards and oversized
caps are rejected. Alternate configurations are not thereby analytically validated.

The public preview is unauthenticated and capped at 500 records. A response's
ordinary `count` is not proof of a complete dataset. Publication requires: one
valid classic-grain row, response count equal to row count, fewer rows than the
configured cap, and the count-only envelope's count equal to row count. The
count-only `data` is a placeholder object, not a trade observation. This matches
the official Python client's interpretation.

These checks establish coverage of this narrowly defined returned selection,
not statistical coverage of all Dutch exports, bilateral partners, or confidential
trade. Preview count calls themselves are limited. A zero-row answer is not zero
trade. Revisions can occur between two calls; count equality does not detect
same-count value revisions. There is no pagination or automatic fallback to a
different endpoint. Broader extraction needs a separate design and approval.

## Data grain and schema

One row per source snapshot represents:

`typeCode × freqCode × period × reporterCode × partnerCode × flowCode ×
classificationCode × cmdCode × partner2Code × customsCode × motCode × mosCode`.

For this pilot the auxiliary dimensions are fixed totals and annual merchandise
trade, reducing the business grain to reporter × partner × year × flow × HS6,
with the actual HS revision explicitly retained. World is already aggregated;
adding World to bilateral rows would double count. Multiple snapshots are
versions of an observation, not additional trade.

All 47 observed source fields are preserved in Parquet, with explicit Arrow types.
Source camelCase identifiers remain stable for traceability; the SQL example uses
readable snake_case aliases. Four provenance columns link every row to its raw
snapshot, UTC download time, SHA-256, and endpoint. No missing values are filled,
no flags are changed, no units are inferred, and no duplicates are dropped.

| Fields | Interpretation and handling |
| --- | --- |
| typeCode, freqCode, period, refYear, refMonth, refPeriodId | Observation period; annual refMonth=52 is a source convention, not an invalid month to replace |
| reporterCode, partnerCode, partner2Code | Reporting and partner dimensions; ISO/Desc fields are descriptive labels |
| classificationCode, classificationSearchCode | Actual revision versus search classification |
| isOriginalClassification | Whether the country originally reported in this classification |
| cmdCode, cmdDesc, aggrLevel, isLeaf | Product identity, level and leaf indicator; require HS6 level 6 and leaf=true |
| customsCode, motCode, mosCode and descriptions | Statistical procedure, transport, supply dimensions; supply pertains to services; preserve merchandise placeholder |
| primaryValue | Selected trade value, in current USD; retain missing as NULL |
| fobvalue, cifvalue | FOB and CIF valuations; pilot primaryValue equals fobvalue |
| qty, qtyUnitCode, qtyUnitAbbr | Primary quantity and its unit; -1/N/A does not support a count of machines |
| altQty, altQtyUnitCode, altQtyUnitAbbr | Alternative quantity and unit; pilot unit 8 is kilograms |
| netWgt, grossWgt | Net/gross weight in kilograms; zeros are preserved and flagged |
| isQtyEstimated, isAltQtyEstimated, isNetWgtEstimated, isGrossWgtEstimated | Source estimation flags; false alone does not establish overall data accuracy |
| isReported | Whether the record was reported by the country; false does not itself prove mirror estimation |
| isAggregate | Whether UNSD aggregated the record |
| legacyEstimationFlag | Legacy quantity estimation indicator, preserved without recoding |

Validation rejects missing/unexpected columns, wrong types, nonfinite/negative
measures, selection mismatches, missing critical flags, duplicates, empty
responses, and unverified preview completeness. Missing measures remain nullable
and are counted in the quality report. primaryValue missing, unavailable quantity
units, aggregation, conversion, estimation, zero quantities/weights, and valuation
differences generate explicit notes. A valid schema is not a certificate of
economic accuracy.

## Storage and failures

`run` creates a UTC/UUID directory under data/raw. Each HTTP attempt stores
`*.body` as the unmodified response bytes exposed by requests (after normal HTTP
content decoding), plus JSON metadata. JSON is never reserialized over the raw
body. Metadata includes source URL, request parameters, time, status, digest and
retry information. Transport failures have metadata but no invented response body.

Exclusive file creation prevents overwrites. Each successful download manifest
identifies the final trade and count responses. Failures remain inspectable.
SHA-256 detects accidental body changes on replay; it is not a cryptographic
signature authenticating a third party. Files are immutable by application
convention, not filesystem access control.

Default connect/read timeouts are 10/45 seconds, with three attempts. Timeout,
connection failures, 408, 429, 500, 502, 503 and 504 can be retried with bounded
backoff. Retry-After supports seconds and HTTP dates; a delay above 60 seconds
stops the run. Other HTTP failures, API errors inside HTTP 200, invalid JSON and
contract failures stop immediately. Redirects are rejected. No API key is needed,
read, or logged. Failed runs do not produce a validated table.

Processed runs create a separate folder with trade.parquet, pilot.duckdb,
quality_report.json and query_result.csv. The DuckDB view reads that one Parquet
file using an absolute path. Moving the project can break an old view: replay its
raw snapshot to regenerate paths. Do not glob all processed snapshots into a SUM.
Only output folders with quality_report.json are completed outputs; an interrupted
write can leave an incomplete folder. SQL contains no fill-zero aggregation.

## Official sources (checked 2026-09-11)

- [API surfaces](https://uncomtrade.org/docs/un-comtrade-api/)
- [Preview limitations](https://uncomtrade.org/docs/what-is-data-preview/)
- [Official Python client, parameters and count handling](https://github.com/uncomtrade/comtradeapicall/blob/main/src/comtradeapicall/PreviewGet.py)
- [Source data-item definitions](https://comtradeapi.un.org/files/v1/app/reference/TradeDataItems.json)
- [HS 2022 product reference](https://comtradeapi.un.org/files/v1/app/reference/H6.json)
- [Reporter reference](https://comtradeapi.un.org/files/v1/app/reference/Reporters.json)
- [Partner reference](https://comtradeapi.un.org/files/v1/app/reference/partnerAreas.json)
- [Trade-flow reference](https://comtradeapi.un.org/files/v1/app/reference/tradeRegimes.json)
- [Classification access and as-reported HS](https://uncomtrade.org/docs/why-are-some-converted-datasets-not-accessible-in-the-ui/)
- [Current USD and conversion](https://uncomtrade.org/docs/conversion-factors-and-current-constant-value/)
- [Valuation](https://uncomtrade.org/docs/trade-valuation/)
- [Quantity units and kilograms](https://uncomtrade.org/docs/supplementary-quantity-units/)

Local reference and verification response copies are under data/raw/reference_*,
verification_*, and crosscheck_*. These are evidence, not pipeline manifests.
Unsuccessful reference URL probes (404) are also preserved and are not source
definitions. See pilot_validation.md for observed results and cross-check limits.
