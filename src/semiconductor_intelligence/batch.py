"""Build one dataset from many Comtrade selections, reusing archived responses first."""

from __future__ import annotations

import argparse
import json
import time
from collections import Counter
from dataclasses import asdict
from itertools import product
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .comtrade import PipelineError, Query, new_run_id, write_json
from .pipeline import ROOT, fetch_selection, read_selection, write_manifest
from .validation import validate

# Explicit types: partner_code is NULL (every partner requested) in an all-partner panel.
COVERAGE_SCHEMA = pa.schema(
    [
        ("year", pa.int64()),
        ("reporter_code", pa.int64()),
        ("partner_code", pa.int64()),
        ("flow_code", pa.string()),
        ("hs_code", pa.string()),
        ("status", pa.string()),
        ("row_count", pa.int64()),
        ("snapshot", pa.string()),
    ]
)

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


def panel_queries(panel):
    required = {"years", "reporters", "partners", "hs_codes"}
    if not isinstance(panel, dict) or set(panel) - {"flow"} != required:
        raise PipelineError(f"Batch config needs {sorted(required)} and optionally flow")
    for name in required:
        values = panel[name]
        if name == "partners" and values == "all":
            continue
        if not isinstance(values, list) or not values or len(values) != len(set(values)):
            raise PipelineError(f"{name} must be a nonempty list without duplicates")
    partners = [None] if panel["partners"] == "all" else panel["partners"]
    return [
        Query(
            year=year,
            reporter_code=reporter,
            partner_code=partner,
            commodity_code=code,
            flow_code=panel.get("flow", "X"),
        )
        for year, reporter, partner, code in product(
            panel["years"], panel["reporters"], partners, panel["hs_codes"]
        )
        if reporter != partner
    ]


def load_scope(path):
    """Read one panel, or several under "panels" (for example exports and imports)."""
    try:
        scope = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as exc:
        raise PipelineError(f"Batch config is not valid JSON: {exc}") from exc
    panels = [scope]
    if isinstance(scope, dict) and "panels" in scope:
        panels = scope["panels"]
        if set(scope) != {"panels"} or not isinstance(panels, list) or not panels:
            raise PipelineError("panels must be a nonempty list and the only top-level key")
    queries = [query for panel in panels for query in panel_queries(panel)]
    if len({selection_key(query) for query in queries}) != len(queries):
        raise PipelineError("Panels must not request the same selection twice")
    return scope, queries


def selection_key(query):
    return (
        query.year,
        query.reporter_code,
        query.partner_code,
        query.commodity_code,
        query.flow_code,
    )


def archive_index(root):
    """Use the newest completed snapshot for a selection; never add versions."""
    index = {}
    for directory in sorted((Path(root) / "data/raw").glob("*")):
        request = directory / "request.json"
        if not (directory / "manifest.json").is_file() or not request.is_file():
            continue
        if (directory / "failure.json").is_file():
            continue  # An older run could fail after its manifest was written.
        try:
            query = Query(**json.loads(request.read_text(encoding="utf-8")))
        except (ValueError, TypeError) as exc:
            raise PipelineError(f"Invalid archived request: {request}") from exc
        index[selection_key(query)] = directory
    return index


def check_selection(payload, query, count_payload):
    """Return validated rows, or None when the source confirms that it has none."""
    if payload.get("count") == 0 and payload.get("data") == []:
        if count_payload.get("count") != 0:
            raise PipelineError("Zero-row count disagreement")
        return None
    table, _ = validate(payload, query, count_payload)
    return table


def inspect_archive(directory, query):
    payload, count_payload, metadata = read_selection(directory, query)
    table = check_selection(payload, query, count_payload)
    return table, "unavailable" if table is None else "observed", metadata


def collect_one(query, root):
    directory = Path(root) / "data/raw" / new_run_id()
    directory.mkdir(parents=True)
    write_json(directory / "request.json", asdict(query))
    try:
        payload, count_payload, trade_meta, count_meta = fetch_selection(query, directory)
        check_selection(payload, query, count_payload)
        write_manifest(directory, trade_meta, count_meta)
        return directory
    except Exception as exc:
        write_json(directory / "failure.json", {"error": str(exc)})
        raise


def write_tables(output, observed, coverage):
    """Write both Parquet tables and a local DuckDB file for exploration."""
    pq.write_table(pa.Table.from_pylist(observed), output / "fact_trade.parquet")
    pq.write_table(
        pa.Table.from_pylist(coverage, COVERAGE_SCHEMA), output / "selection_coverage.parquet"
    )
    with duckdb.connect(str(output / "analysis.duckdb")) as con:
        for table in ("fact_trade", "selection_coverage"):
            con.execute(
                f"CREATE TABLE {table} AS SELECT * FROM read_parquet(?)",
                [str(output / f"{table}.parquet")],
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
        status, row_count = "not_collected", 0
        if directory is not None:
            table, status, metadata = inspect_archive(directory, query)
            if table is not None:
                row_count = table.num_rows
                for row in table.select(FACT_COLUMNS).to_pylist():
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
                "flow_code": query.flow_code,
                "hs_code": query.commodity_code,
                "status": status,
                "row_count": row_count,
                "snapshot": directory.name if directory else None,
            }
        )
    statuses = Counter(row["status"] for row in coverage)
    output = Path(root) / "data/processed" / ("batch_" + new_run_id())
    output.mkdir(parents=True)
    write_json(
        output / "coverage.json",
        {
            "scope": scope,
            "expected_selections": len(queries),
            "observed": statuses["observed"],
            "row_count": len(observed),
            "unavailable": statuses["unavailable"],
            "not_collected": statuses["not_collected"],
            "selections": coverage,
        },
    )
    if observed:
        write_tables(output, observed, coverage)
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
