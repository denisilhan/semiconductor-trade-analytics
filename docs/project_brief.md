# Project brief

**Question:** Where are chip-making machines going, and how have China's purchases changed since export controls tightened?

## What the data covers

The project follows the **machines that make chips**. It does not follow the chips themselves or spare parts for the machines.

| In a bakery | In the chip industry | In this project? |
|---|---|---|
| Bread | Chips in phones, cars and computers | No |
| **Oven** | **Machines that make chips, customs code HS 848620** | **Yes** |
| Oven spare part | Parts and accessories, HS 848690 | No |

These machines print circuit patterns on silicon wafers, add thin layers of material and etch away what is not needed. Equipment makers such as ASML, Applied Materials, Lam Research and Tokyo Electron work in this field. The data shows countries, not companies.

## Scope

- **Exports:** Netherlands, Japan, United States and South Korea, to every reported destination.
- **Imports:** China, by the country where the machines were made.
- **Period and unit:** 2018–2025, yearly, in current US dollars.
- **Source:** UN Comtrade.

## How the data travels

1. Download each country and year from UN Comtrade.
2. Archive the original response with a checksum.
3. Check the records, including that partner countries add up to the World total.
4. Store clean tables in Parquet and query them with DuckDB SQL.
5. Publish only if every quality check passes, then show the result in the Streamlit report and on the 3D globe page.

## What it does not claim

- No company revenue, machine counts or global market share.
- A missing record is not treated as zero.
- Exports and imports are never added together. The two sides can report different values for the same trade.
- China records imports by country of origin. Growth from Singapore or Malaysia does not show that machines were rerouted.
- The product classification changed between 2021 and 2022, so growth across those years is left empty.
- A change that follows an export control was not necessarily caused by it.

See [methodology](methodology.md) for the details and [decisions](decisions.md) for the reasons behind them.
