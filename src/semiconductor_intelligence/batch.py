"""Incremental, offline-replayable batch model for bounded Comtrade selections."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from itertools import product
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .comtrade import PipelineError, Query, fetch, new_run_id, write_json
from .pipeline import ROOT, read_archived
from .validation import validate

FACT_COLUMNS = [
    "refYear",
    "reporterCode",
    "reporterISO",
    "reporterDesc",
    "partnerCode",
    "partnerISO",
    "partnerDesc",
    "flowCode",
    "cmdCode",
    "cmdDesc",
    "classificationCode",
    "classificationSearchCode",
    "isOriginalClassification",
    "isReported",
    "isAggregate",
    "primaryValue",
    "fobvalue",
    "cifvalue",
    "qty",
    "qtyUnitCode",
    "netWgt",
]


def load_scope(path):
    scope = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    required = {"years", "reporters", "partners", "hs_codes"}
    if not isinstance(scope, dict) or set(scope) != required:
        raise PipelineError(f"Batch config needs exactly {sorted(required)}")
    for name in required:
        values = scope[name]
        if not isinstance(values, list) or not values or len(values) != len(set(values)):
            raise PipelineError(f"{name} must be a nonempty list without duplicates")
    queries = [
        Query(year=year, reporter_code=reporter, partner_code=partner, commodity_code=code)
        for year, reporter, partner, code in product(
            scope["years"], scope["reporters"], scope["partners"], scope["hs_codes"]
        )
        if reporter != partner
    ]
    return scope, queries


def selection_key(query):
    return query.year, query.reporter_code, query.partner_code, query.commodity_code


def archive_index(root):
    """Use the newest completed snapshot for a selection; never add versions."""
    index = {}
    for directory in sorted((Path(root) / "data/raw").glob("*")):
        request = directory / "request.json"
        if not (directory / "manifest.json").is_file() or not request.is_file():
            continue
        try:
            query = Query(**json.loads(request.read_text(encoding="utf-8")))
        except (ValueError, TypeError) as exc:
            raise PipelineError(f"Invalid archived request: {request}") from exc
        index[selection_key(query)] = directory
    return index


def inspect_archive(directory, query):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    payload, trade_meta = read_archived(directory, manifest["trade_metadata"])
    count_payload, count_meta = read_archived(directory, manifest["count_metadata"])
    for metadata, count_only in ((trade_meta, False), (count_meta, True)):
        if (
            metadata["params"] != query.params(count_only=count_only)
            or metadata["endpoint"] != query.endpoint
        ):
            raise PipelineError(f"Archived selection mismatch: {directory}")
    if payload.get("count") == 0 and payload.get("data") == []:
        if count_payload.get("count") != 0:
            raise PipelineError(f"Zero-row count disagreement: {directory}")
        return None, "unavailable", trade_meta
    table, _ = validate(payload, query, count_payload)
    return table, "observed", trade_meta


def collect_one(query, root):
    directory = Path(root) / "data/raw" / new_run_id()
    directory.mkdir(parents=True)
    write_json(directory / "request.json", asdict(query))
    try:
        payload, trade_meta = fetch(query, directory, "trade")
        count_payload, count_meta = fetch(query, directory, "count", count_only=True)
        if payload.get("count") == 0 and payload.get("data") == []:
            if count_payload.get("count") != 0:
                raise PipelineError("Zero-row count disagreement")
        else:
            validate(payload, query, count_payload)
        write_json(
            directory / "manifest.json",
            {
                "trade_metadata": f"trade_attempt_{trade_meta['attempt']}.metadata.json",
                "count_metadata": f"count_attempt_{count_meta['attempt']}.metadata.json",
            },
        )
        return directory
    except Exception as exc:
        write_json(directory / "failure.json", {"error": str(exc)})
        raise


def build(config, *, root=ROOT, max_new=0, pause=2.0):
    """Reuse archives first; fetch at most max_new missing selections."""
    if max_new < 0 or pause < 0:
        raise PipelineError("max_new and pause must be nonnegative")
    scope, queries = load_scope(config)
    index = archive_index(root)
    observed, coverage = [], []
    new_count = 0
    for query in queries:
        directory = index.get(selection_key(query))
        if directory is None and new_count < max_new:
            if new_count:
                time.sleep(pause)
            directory = collect_one(query, root)
            new_count += 1
        status = "not_collected"
        if directory is not None:
            table, status, metadata = inspect_archive(directory, query)
            if table is not None:
                row = table.select(FACT_COLUMNS).to_pylist()[0]
                row.update(
                    source_snapshot=directory.name,
                    source_sha256=metadata["sha256"],
                    downloaded_at_utc=metadata["downloaded_at_utc"],
                )
                observed.append(row)
        coverage.append(
            {
                "year": query.year,
                "reporter_code": query.reporter_code,
                "partner_code": query.partner_code,
                "hs_code": query.commodity_code,
                "status": status,
                "snapshot": directory.name if directory else None,
            }
        )
    output = Path(root) / "data/processed" / ("batch_" + new_run_id())
    output.mkdir(parents=True)
    write_json(
        output / "coverage.json",
        {
            "scope": scope,
            "expected_selections": len(queries),
            "observed": len(observed),
            "unavailable": sum(row["status"] == "unavailable" for row in coverage),
            "not_collected": sum(row["status"] == "not_collected" for row in coverage),
            "selections": coverage,
        },
    )
    if observed:
        pq.write_table(pa.Table.from_pylist(observed), output / "fact_trade.parquet")
        pq.write_table(pa.Table.from_pylist(coverage), output / "selection_coverage.parquet")
        with duckdb.connect(str(output / "analysis.duckdb")) as con:
            con.execute(
                "CREATE TABLE fact_trade AS SELECT * FROM read_parquet(?)",
                [str(output / "fact_trade.parquet")],
            )
            con.execute(
                "CREATE TABLE selection_coverage AS SELECT * FROM read_parquet(?)",
                [str(output / "selection_coverage.parquet")],
            )
            con.execute(
                "CREATE VIEW dim_country AS "
                "SELECT DISTINCT reporterCode AS country_code, reporterDesc AS country_name "
                "FROM fact_trade "
                "UNION SELECT DISTINCT partnerCode, partnerDesc FROM fact_trade"
            )
            con.execute(
                "CREATE VIEW dim_product AS "
                "SELECT DISTINCT cmdCode AS hs_code, cmdDesc AS description FROM fact_trade"
            )
            con.execute("CREATE VIEW dim_time AS SELECT DISTINCT refYear AS year FROM fact_trade")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--max-new",
        type=int,
        default=0,
        help="Maximum missing selections to fetch; default is offline only",
    )
    parser.add_argument("--pause", type=float, default=2.0)
    args = parser.parse_args()
    try:
        print(build(args.config, max_new=args.max_new, pause=args.pause))
    except (PipelineError, OSError, duckdb.Error, pa.ArrowException) as exc:
        parser.exit(1, f"Batch failed: {exc}\n")


if __name__ == "__main__":
    main()
