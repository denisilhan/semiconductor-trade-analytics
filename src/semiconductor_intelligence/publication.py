"""Publish one complete validated batch as a small, portable portfolio dataset."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import duckdb

from .comtrade import PipelineError, write_json
from .pipeline import ROOT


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
        checks = con.execute("""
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
        revisions = con.execute("""
            SELECT refYear, string_agg(DISTINCT classificationCode, ',')
            FROM fact_trade GROUP BY refYear ORDER BY refYear
        """).fetchall()
    report = {
        "selection_count": coverage["expected_selections"],
        "row_count": checks[0],
        "null_trade_values": checks[1],
        "duplicate_business_grain": checks[2],
        "unmatched_or_inconsistent_bilateral_rows": unmatched,
        "revision_by_year": {str(year): revision for year, revision in revisions},
        "limitations": [
            "Selected reporters and HS 848620 only; no global market-share claim",
            "H5 to H6 revision break between 2021 and 2022; cross-break growth suppressed",
            "World is an UNSD aggregate; bilateral China records are directly reported",
            "Current USD trade values are not corporate revenue or unit shipments",
            "No independent national-source numeric reconciliation",
        ],
    }
    if checks[0] != coverage["expected_selections"] or any((checks[1], checks[2], unmatched)):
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
