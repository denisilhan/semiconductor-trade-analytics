"""Turn a published batch into web/assets/trade.js, the only data file the 3D page reads.

Usage (from the project root):  python web/build_data.py [batch folder]
Reads data/published and data/reference; writes nothing outside web/assets.
"""

import csv
import json
import sys
from pathlib import Path

import duckdb

WEB = Path(__file__).resolve().parent
DATA = WEB.parent / "data"
HS_CODE = "848620"
CHINA = 156
WORLD = 0
NO_COUNTRY = 899  # "Areas, nes": cannot be placed on a map but counts in the total check
TOLERANCE = 1e-6  # accepted relative gap between the partner sum and the World row


def latest_batch() -> Path:
    """Newest batch with exports to every buyer and China's imports from every origin."""
    for folder in sorted((DATA / "published").glob("batch_*"), reverse=True):
        exports, imports = duckdb.execute(
            """
            SELECT count(DISTINCT partnerCode) FILTER (flowCode = 'X'),
                   count(DISTINCT partnerCode) FILTER (flowCode = 'M' AND reporterCode = ?)
            FROM read_parquet(?)
            """,
            [CHINA, str(folder / "fact_trade.parquet")],
        ).fetchone()
        if min(exports, imports) > 2:  # the first batches only had World and China
            return folder
    raise SystemExit("No published batch has both all export partners and China's imports.")


def load_rows(batch: Path) -> list[dict]:
    result = duckdb.execute(
        """
        SELECT flowCode AS flow, refYear AS year, reporterISO AS reporter,
               partnerCode AS code, trim(partnerISO) AS partner,
               primaryValue AS usd, classificationCode AS revision
        FROM read_parquet(?)
        WHERE cmdCode = ? AND primaryValue IS NOT NULL
          AND (flowCode = 'X' OR (flowCode = 'M' AND reporterCode = ?))
        ORDER BY ALL
        """,
        [str(batch / "fact_trade.parquet"), HS_CODE, CHINA],
    )
    columns = [column[0] for column in result.description]
    return [dict(zip(columns, row, strict=True)) for row in result.fetchall()]


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def check_totals(totals: list[dict], partners: list[dict]) -> None:
    """World is a separate source row, so the partners must add up to it."""
    for total in totals:
        key = (total["flow"], total["year"], total["reporter"])
        found = sum(r["usd"] for r in partners if (r["flow"], r["year"], r["reporter"]) == key)
        if abs(found - total["usd"]) > total["usd"] * TOLERANCE:
            raise SystemExit(f"{key}: partners {found:.0f}, World {total['usd']:.0f}")


def build(batch: Path) -> dict:
    rows = load_rows(batch)
    totals = [r for r in rows if r["code"] == WORLD]
    partners = [r for r in rows if r["code"] != WORLD]
    check_totals(totals, partners)

    places = {int(p["partner_code"]): p for p in read_csv(WEB / "countries.csv")}
    mapped = [r for r in partners if r["code"] != NO_COUNTRY]
    if missing := {r["partner"] for r in mapped if r["code"] not in places}:
        raise SystemExit(f"Add these countries to web/countries.csv: {sorted(missing)}")

    def pick(source: list[dict], flow: str, *fields: str) -> list[list]:
        return [[*(r[f] for f in fields), round(r["usd"])] for r in source if r["flow"] == flow]

    # Exports and imports stay in separate lists: one machine can be in both.
    return {
        "meta": {"batch": batch.name, "revision": {r["year"]: r["revision"] for r in rows}},
        "years": sorted({r["year"] for r in rows}),
        "exporters": sorted({r["reporter"] for r in rows if r["flow"] == "X"}),
        "countries": {
            r["partner"]: {
                "name": places[r["code"]]["name"],
                "lat": float(places[r["code"]]["lat"]),
                "lon": float(places[r["code"]]["lon"]),
            }
            for r in mapped
        },
        "world": pick(totals, "X", "year", "reporter"),
        "exports": pick(mapped, "X", "year", "reporter", "partner"),
        "import_world": pick(totals, "M", "year"),
        "imports": pick(mapped, "M", "year", "partner"),
        "controls": [
            {field: rule[field] for field in ("date", "country", "title", "summary", "source_url")}
            for rule in read_csv(DATA / "reference" / "export_controls.csv")
        ],
    }


def main() -> None:
    data = build(Path(sys.argv[1]) if len(sys.argv) > 1 else latest_batch())
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (WEB / "assets" / "trade.js").write_text(f"window.TRADE={text};\n", encoding="utf-8")
    print(
        f"trade.js: {len(data['exports'])} export rows, {len(data['imports'])} import rows, "
        f"{len(data['controls'])} rules, {data['meta']['batch']}"
    )


if __name__ == "__main__":
    main()
