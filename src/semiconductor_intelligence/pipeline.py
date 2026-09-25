"""CLI for live ingestion, immutable snapshot replay, and DuckDB queries."""

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .comtrade import PipelineError, Query, envelope, fetch, new_run_id, write_json
from .validation import validate

ROOT = Path(__file__).resolve().parents[2]


def load_query(path):
    try:
        return Query(**json.loads(Path(path).read_text(encoding="utf-8-sig")))
    except (TypeError, json.JSONDecodeError) as exc:
        raise PipelineError(
            "Configuration must be a JSON object with supported query fields"
        ) from exc


def read_archived(directory, metadata_file):
    metadata = json.loads((directory / metadata_file).read_text(encoding="utf-8"))
    body = (directory / metadata["body_file"]).read_bytes()
    if hashlib.sha256(body).hexdigest() != metadata["sha256"]:
        raise PipelineError("Archived response checksum mismatch")
    if metadata["http_status"] != 200:
        raise PipelineError("Archived HTTP response was not successful")
    return envelope(body), metadata


def process(raw_directory, query, payload, count_payload, source_metadata, *, root=ROOT):
    table, report = validate(payload, query, count_payload)
    output = Path(root) / "data/processed" / new_run_id()
    output.mkdir(parents=True)
    table = table.append_column("source_snapshot", pa.array([raw_directory.name] * table.num_rows))
    table = table.append_column(
        "downloaded_at_utc", pa.array([source_metadata["downloaded_at_utc"]])
    )
    table = table.append_column("source_sha256", pa.array([source_metadata["sha256"]]))
    table = table.append_column("source_endpoint", pa.array([source_metadata["endpoint"]]))
    parquet = output / "trade.parquet"
    pq.write_table(table, parquet)
    db = output / "pilot.duckdb"
    with duckdb.connect(str(db)) as connection:
        # A view over ONE snapshot: repeated downloads must never be summed together.
        escaped = parquet.resolve().as_posix().replace("'", "''")
        connection.execute(f"CREATE VIEW trade AS SELECT * FROM read_parquet('{escaped}')")
        count = connection.execute("SELECT count(*) FROM trade").fetchone()[0]
        if count != table.num_rows:
            raise PipelineError("DuckDB row count differs from validated Arrow table")
        result = connection.execute(
            (Path(root) / "sql/pilot_summary.sql").read_text(encoding="utf-8-sig")
        ).fetchdf()
        result.to_csv(output / "query_result.csv", index=False)
    report.update(
        {
            "raw_snapshot": str(raw_directory.resolve()),
            "parquet": str(parquet.resolve()),
            "database": str(db.resolve()),
        }
    )
    write_json(output / "quality_report.json", report)
    print(result.to_string(index=False))
    print(f"Output: {output}")
    for warning in report["warnings"]:
        print(f"Quality note: {warning}")
    return output


def run(config, *, root=ROOT):
    query = load_query(config)
    directory = Path(root) / "data/raw" / new_run_id()
    directory.mkdir(parents=True)
    write_json(directory / "request.json", asdict(query))
    try:
        payload, metadata = fetch(query, directory, "trade")
        count_payload, count_metadata = fetch(query, directory, "count", count_only=True)
        write_json(
            directory / "manifest.json",
            {
                "trade_metadata": f"trade_attempt_{metadata['attempt']}.metadata.json",
                "count_metadata": f"count_attempt_{count_metadata['attempt']}.metadata.json",
            },
        )
        return process(directory, query, payload, count_payload, metadata, root=root)
    except (PipelineError, OSError, duckdb.Error, pa.ArrowException) as exc:
        write_json(directory / "failure.json", {"error": str(exc)})
        raise


def replay(directory, *, root=ROOT):
    directory = Path(directory)
    query = load_query(directory / "request.json")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    payload, metadata = read_archived(directory, manifest["trade_metadata"])
    count_payload, count_metadata = read_archived(directory, manifest["count_metadata"])
    for meta, count_only in [(metadata, False), (count_metadata, True)]:
        if (
            meta["params"] != query.params(count_only=count_only)
            or meta["endpoint"] != query.endpoint
        ):
            raise PipelineError("Archived request metadata does not match replay configuration")
    return process(directory, query, payload, count_payload, metadata, root=root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    live = sub.add_parser("run")
    live.add_argument("--config", type=Path, default=ROOT / "config/pilot.json")
    offline = sub.add_parser("replay")
    offline.add_argument("snapshot", type=Path)
    sql = sub.add_parser("query")
    sql.add_argument("database", type=Path)
    sql.add_argument("--sql", type=Path, default=ROOT / "sql/pilot_summary.sql")
    args = parser.parse_args()
    try:
        if args.command == "run":
            run(args.config)
        elif args.command == "replay":
            replay(args.snapshot)
        else:
            with duckdb.connect(str(args.database), read_only=True) as con:
                print(
                    con.execute(args.sql.read_text(encoding="utf-8-sig"))
                    .fetchdf()
                    .to_string(index=False)
                )
    except (PipelineError, OSError, duckdb.Error, pa.ArrowException) as exc:
        parser.exit(1, f"Pipeline failed: {exc}\n")


if __name__ == "__main__":
    main()
