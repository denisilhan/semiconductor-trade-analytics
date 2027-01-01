"""Archived selections, and a command that runs one SQL file on a DuckDB database."""

import argparse
import hashlib
import json
from pathlib import Path

import duckdb

from .comtrade import PipelineError, envelope, fetch, write_json

ROOT = Path(__file__).resolve().parents[2]


def read_archived(directory, metadata_file):
    metadata = json.loads((directory / metadata_file).read_text(encoding="utf-8"))
    body = (directory / metadata["body_file"]).read_bytes()
    if hashlib.sha256(body).hexdigest() != metadata["sha256"]:
        raise PipelineError("Archived response checksum mismatch")
    if metadata["http_status"] != 200:
        raise PipelineError("Archived HTTP response was not successful")
    return envelope(body), metadata


def fetch_selection(query, directory):
    """Download the rows and the separate count for one selection."""
    payload, trade_meta = fetch(query, directory, "trade")
    count_payload, count_meta = fetch(query, directory, "count", count_only=True)
    return payload, count_payload, trade_meta, count_meta


def write_manifest(directory, trade_meta, count_meta):
    """Mark a raw folder as complete and name the attempts that succeeded."""
    write_json(
        directory / "manifest.json",
        {
            "trade_metadata": f"trade_attempt_{trade_meta['attempt']}.metadata.json",
            "count_metadata": f"count_attempt_{count_meta['attempt']}.metadata.json",
        },
    )


def read_selection(directory, query):
    """Reopen an archived selection and prove that it answers this exact query."""
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    payload, trade_meta = read_archived(directory, manifest["trade_metadata"])
    count_payload, count_meta = read_archived(directory, manifest["count_metadata"])
    for meta, count_only in ((trade_meta, False), (count_meta, True)):
        if (
            meta["params"] != query.params(count_only=count_only)
            or meta["endpoint"] != query.endpoint
        ):
            raise PipelineError(f"Archived request does not match the query: {directory}")
    return payload, count_payload, trade_meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    query = sub.add_parser("query")
    query.add_argument("database", type=Path)
    query.add_argument("--sql", type=Path, required=True)
    args = parser.parse_args()
    try:
        with duckdb.connect(str(args.database), read_only=True) as con:
            result = con.execute(args.sql.read_text(encoding="utf-8-sig")).fetchdf()
        print(result.to_string(index=False))
    except (OSError, duckdb.Error) as exc:
        parser.exit(1, f"Query failed: {exc}\n")


if __name__ == "__main__":
    main()
