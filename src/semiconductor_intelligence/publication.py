"""Publish one complete validated batch as a small, portable portfolio dataset."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import duckdb

from .comtrade import PipelineError, write_json
from .pipeline import ROOT

# Partner rows must add up to the World row; the margin only absorbs float rounding.
PARTNER_SUM_TOLERANCE = 1e-6


def publish(batch_dir, *, root=ROOT):
    batch_dir = Path(batch_dir)
    coverage = json.loads((batch_dir / "coverage.json").read_text(encoding="utf-8"))
    if (
        coverage["not_collected"]
        or coverage["unavailable"]
        or coverage["observed"] != coverage["expected_selections"]
    ):
        raise PipelineError("Publication requires every configured selection to be observed")
    parquet = batch_dir / "fact_trade.parquet"
    coverage_parquet = batch_dir / "selection_coverage.parquet"
    with duckdb.connect() as con:
        con.execute("CREATE TABLE fact_trade AS SELECT * FROM read_parquet(?)", [str(parquet)])
        con.execute(
            "CREATE TABLE selection_coverage AS SELECT * FROM read_parquet(?)",
            [str(coverage_parquet)],
        )
        row_count, null_values, duplicates = con.execute("""
            SELECT count(*) AS rows,
                   count(*) FILTER (WHERE primaryValue IS NULL) AS null_trade_values,
                   count(*) - count(DISTINCT
                       (refYear, reporterCode, partnerCode, flowCode, cmdCode))
                       AS duplicate_business_grain
            FROM fact_trade
        """).fetchone()
        unmatched = con.execute("""
            SELECT count(*) FROM fact_trade b
            LEFT JOIN fact_trade w
              ON b.refYear = w.refYear AND b.reporterCode = w.reporterCode
             AND b.cmdCode = w.cmdCode AND b.flowCode = w.flowCode
             AND w.partnerCode = 0
            WHERE b.partnerCode <> 0 AND
                  (w.reporterCode IS NULL
                   OR b.classificationCode <> w.classificationCode
                   OR b.primaryValue > w.primaryValue)
        """).fetchone()[0]
        partner_gap = con.execute("""
            WITH totals AS (
                SELECT f.refYear, f.reporterCode, f.cmdCode, f.flowCode,
                       sum(primaryValue) FILTER (WHERE partnerCode = 0) AS world,
                       sum(primaryValue) FILTER (WHERE partnerCode <> 0) AS partners
                FROM fact_trade f
                JOIN selection_coverage c
                  ON c.partner_code IS NULL AND c.year = f.refYear
                 AND c.reporter_code = f.reporterCode AND c.hs_code = f.cmdCode
                 AND c.flow_code = f.flowCode
                GROUP BY ALL
            )
            SELECT max(abs(partners / nullif(world, 0) - 1)) FROM totals
        """).fetchone()[0]
        not_reported = con.execute(
            "SELECT count(*) FROM fact_trade WHERE partnerCode <> 0 AND NOT isReported"
        ).fetchone()[0]
        reporters, products = con.execute("""
            SELECT string_agg(DISTINCT reporterDesc, ', ' ORDER BY reporterDesc),
                   string_agg(DISTINCT cmdCode, ', ' ORDER BY cmdCode)
            FROM fact_trade WHERE flowCode = 'X'
        """).fetchone()
        revisions = con.execute("""
            SELECT refYear, string_agg(DISTINCT classificationCode, ',')
            FROM fact_trade GROUP BY refYear ORDER BY refYear
        """).fetchall()
    report = {
        "selection_count": coverage["expected_selections"],
        "row_count": row_count,
        "null_trade_values": null_values,
        "duplicate_business_grain": duplicates,
        "unmatched_or_inconsistent_bilateral_rows": unmatched,
        "max_partner_sum_gap": partner_gap,
        "bilateral_rows_not_directly_reported": not_reported,
        "revision_by_year": {str(year): revision for year, revision in revisions},
        "limitations": [
            f"Selected exporters ({reporters}) and HS {products} only; "
            "no global market-share claim",
            "Exports and imports describe the same trade from two sides and are never added",
            "Chinese import records name the country of origin, so they do not show rerouting",
            "Year-on-year growth is left empty wherever the HS revision changes",
            "World is an UNSD aggregate and is never added to partner rows",
            "Trade with Taiwan is published as 'Other Asia, nes', which can also hold "
            "Asian trade without a stated country",
            "Current USD trade values are not corporate revenue or unit shipments",
            "No independent national-source numeric reconciliation",
        ],
    }
    if (
        row_count != coverage["row_count"]
        or any((null_values, duplicates, unmatched))
        or (partner_gap or 0) > PARTNER_SUM_TOLERANCE
    ):
        raise PipelineError(f"Publication quality gate failed: {report}")
    destination = Path(root) / "data/published" / batch_dir.name
    destination.mkdir(parents=True)
    shutil.copy2(parquet, destination / "fact_trade.parquet")
    shutil.copy2(coverage_parquet, destination / "selection_coverage.parquet")
    write_json(destination / "coverage.json", coverage)
    write_json(destination / "quality_report.json", report)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch_dir", type=Path)
    args = parser.parse_args()
    try:
        print(publish(args.batch_dir))
    except (PipelineError, OSError, duckdb.Error) as exc:
        parser.exit(1, f"Publication failed: {exc}\n")


if __name__ == "__main__":
    main()
