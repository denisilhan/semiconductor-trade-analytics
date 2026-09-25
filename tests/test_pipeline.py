"""Synthetic fixtures are deliberately fictional; live evidence lives in data/raw."""

import json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from unittest.mock import MagicMock

import duckdb
import pyarrow.parquet as pq
import pytest
import requests

from semiconductor_intelligence.comtrade import (
    PipelineError,
    Query,
    envelope,
    fetch,
    retry_delay,
    write_json,
)
from semiconductor_intelligence.pipeline import read_archived, replay, run
from semiconductor_intelligence.validation import BOOLS, INTS, SCHEMA, validate


@pytest.fixture
def payload():
    row = dict.fromkeys(SCHEMA.names)
    row.update({k: 0 for k in INTS})
    row.update({k: False for k in BOOLS})
    row.update(
        typeCode="C",
        freqCode="A",
        period="2024",
        refYear=2024,
        refPeriodId=20240101,
        refMonth=52,
        reporterCode=528,
        partnerCode=0,
        partner2Code=0,
        flowCode="X",
        cmdCode="848620",
        classificationCode="H6",
        classificationSearchCode="HS",
        aggrLevel=6,
        isLeaf=True,
        isOriginalClassification=True,
        customsCode="C00",
        motCode=0,
        mosCode="0",
        primaryValue=123.5,
        fobvalue=123.5,
        qty=0.0,
        qtyUnitCode=-1,
        netWgt=10.0,
        isAggregate=True,
    )
    return {"count": 1, "data": [row], "error": ""}


def count_payload(n=1):
    return {"count": n, "data": {"cmdCode": None}, "error": ""}


def response(payload=None, *, status=200, body=None, headers=None):
    r = requests.Response()
    r.status_code = status
    r._content = body if body is not None else json.dumps(payload).encode()
    r.url = Query().endpoint + "?reporterCode=528"
    r.headers.update(headers or {})
    return r


def client(*results):
    session = MagicMock()
    session.__enter__.return_value = session
    session.get.side_effect = results
    return session


def test_preserves_null_zero_and_flags(payload):
    table, report = validate(payload, Query(), count_payload())
    assert table.to_pylist() == payload["data"]
    assert table.schema == SCHEMA
    assert report["null_counts"]["cifvalue"] == 1
    assert report["warnings"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("reporterCode", 156),
        ("partnerCode", 528),
        ("period", "2023"),
        ("cmdCode", "848610"),
        ("partner2Code", 156),
        ("customsCode", "C01"),
        ("motCode", 1),
        ("classificationCode", None),
        ("primaryValue", -1),
        ("primaryValue", float("nan")),
        ("primaryValue", float("inf")),
        ("primaryValue", "123.5"),
        ("reporterCode", True),
        ("isReported", "false"),
        ("isAggregate", None),
        ("refMonth", 1),
    ],
)
def test_rejects_wrong_selection_or_types(payload, field, value):
    payload["data"][0][field] = value
    with pytest.raises(PipelineError):
        validate(payload, Query(), count_payload())


@pytest.mark.parametrize("change", ["missing", "extra", "empty", "duplicate", "count", "cap"])
def test_contract_and_completeness(payload, change):
    q = Query()
    if change == "missing":
        del payload["data"][0]["netWgt"]
    elif change == "extra":
        payload["data"][0]["newField"] = 1
    elif change == "empty":
        payload = {"count": 0, "data": []}
    elif change in ("duplicate", "cap"):
        payload["data"].append(deepcopy(payload["data"][0]))
        payload["count"] = 2
        if change == "cap":
            q = replace(q, max_records=2)
    else:
        payload["count"] = 2
    with pytest.raises(PipelineError):
        validate(payload, q, count_payload(payload["count"]))


def test_count_mismatch_and_ignored_count_parameter(payload):
    for count in (count_payload(2), payload, {}):
        with pytest.raises(PipelineError, match="Count-only"):
            validate(payload, Query(), count)


@pytest.mark.parametrize(
    "body",
    [
        b"<html>gateway</html>",
        b"[]",
        b'{"error":"Invalid query"}',
        b'{"statusCode":400,"message":"Invalid query"}',
    ],
)
def test_api_errors(body):
    with pytest.raises(PipelineError):
        envelope(body)


def test_raw_bytes_and_retry_after_preserved(tmp_path, payload):
    original = b"  " + json.dumps(payload).encode() + b"\r\n"
    session = client(
        response(status=429, body=b"busy", headers={"Retry-After": "3"}), response(body=original)
    )
    delays = []
    result, meta = fetch(Query(), tmp_path, "trade", session=session, sleep=delays.append)
    assert result == payload and delays == [3]
    assert (tmp_path / "trade_attempt_1.body").read_bytes() == b"busy"
    assert (tmp_path / meta["body_file"]).read_bytes() == original
    assert session.get.call_args.kwargs["timeout"] == (10, 45)
    assert session.get.call_args.kwargs["allow_redirects"] is False


@pytest.mark.parametrize("error", [requests.Timeout, requests.ConnectionError])
def test_transport_exhaustion(tmp_path, error):
    session = client(error(), error(), error())
    with pytest.raises(PipelineError, match="exhausted"):
        fetch(Query(), tmp_path, "trade", session=session, sleep=lambda _: None)
    assert session.get.call_count == 3
    assert len(list(tmp_path.glob("*.metadata.json"))) == 3


@pytest.mark.parametrize("status", [400, 401, 403, 404, 302])
def test_nonretryable_http(tmp_path, status):
    session = client(response(status=status, body=b"error"))
    with pytest.raises(PipelineError, match=f"HTTP {status}"):
        fetch(Query(), tmp_path, "trade", session=session)
    assert session.get.call_count == 1


def test_server_retry_exhaustion(tmp_path):
    session = client(*[response(status=503, body=b"busy") for _ in range(3)])
    with pytest.raises(PipelineError, match="exhausted"):
        fetch(Query(), tmp_path, "trade", session=session, sleep=lambda _: None)
    assert session.get.call_count == 3


def test_exclusive_writes_and_checksum(tmp_path, payload):
    write_json(tmp_path / "exists.json", {"old": 1})
    with pytest.raises(FileExistsError):
        write_json(tmp_path / "exists.json", {"new": 2})
    fetch(Query(), tmp_path, "trade", session=client(response(payload)))
    with (tmp_path / "trade_attempt_1.body").open("ab") as f:
        f.write(b"tampered")
    with pytest.raises(PipelineError, match="checksum"):
        read_archived(tmp_path, "trade_attempt_1.metadata.json")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"commodity_code": "848620,848610"},
        {"year": "2024"},
        {"max_attempts": 0},
        {"connect_timeout": float("nan")},
        {"max_records": 501},
        {"reporter_code": True},
    ],
)
def test_config_rejects_broad_or_invalid_selection(kwargs):
    with pytest.raises(PipelineError):
        Query(**kwargs)


def test_retry_budget():
    assert retry_delay("bad date", 1) == 2
    with pytest.raises(PipelineError, match="budget"):
        retry_delay("120", 1)


def test_run_and_offline_replay_without_double_counting(tmp_path, payload, monkeypatch):
    (tmp_path / "sql").mkdir()
    source_sql = Path(__file__).resolve().parents[1] / "sql/pilot_summary.sql"
    (tmp_path / "sql/pilot_summary.sql").write_bytes(source_sql.read_bytes())
    config = tmp_path / "pilot.json"
    config.write_text("{}", encoding="utf-8")
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    first = run(config, root=tmp_path)
    raw = next((tmp_path / "data/raw").iterdir())
    before = {p.name: p.read_bytes() for p in raw.iterdir()}
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Replay must be offline"))
    second = replay(raw, root=tmp_path)
    assert first != second
    assert before == {p.name: p.read_bytes() for p in raw.iterdir()}
    for output in (first, second):
        table = pq.read_table(output / "trade.parquet")
        assert table.select(SCHEMA.names).to_pylist() == payload["data"]
        with duckdb.connect(str(output / "pilot.duckdb"), read_only=True) as con:
            assert con.execute("SELECT count(*), sum(primaryValue) FROM trade").fetchone() == (
                1,
                123.5,
            )


def test_invalid_run_retains_raw_but_produces_no_table(tmp_path, monkeypatch, payload):
    payload["data"][0]["reporterCode"] = 156
    config = tmp_path / "pilot.json"
    config.write_text("{}", encoding="utf-8")
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    with pytest.raises(PipelineError):
        run(config, root=tmp_path)
    assert list((tmp_path / "data/raw").glob("*/failure.json"))
    assert not list(tmp_path.glob("data/processed/**/*.parquet"))


def test_missing_value_is_not_zero(payload):
    payload["data"][0]["primaryValue"] = None
    table, report = validate(payload, Query(), count_payload())
    assert table["primaryValue"].to_pylist() == [None]
    assert any("Primary trade value missing" in note for note in report["warnings"])


def test_http_200_api_error_archived_without_retry(tmp_path):
    session = client(response({"error": "invalid selection"}))
    with pytest.raises(PipelineError, match="API error"):
        fetch(Query(), tmp_path, "trade", session=session)
    assert session.get.call_count == 1
    assert (tmp_path / "trade_attempt_1.body").is_file()


@pytest.mark.parametrize("config_text", ["[]", "{broken", '{"unknown_option": 1}'])
def test_malformed_config_stops_before_network(tmp_path, config_text, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text(config_text, encoding="utf-8")
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("No network for invalid config"))
    with pytest.raises(PipelineError, match="Configuration"):
        run(config, root=tmp_path)


def test_batch_reuses_snapshots_and_suppresses_incomplete_share(tmp_path, payload, monkeypatch):
    from semiconductor_intelligence.batch import build
    from semiconductor_intelligence.publication import publish

    (tmp_path / "sql").mkdir()
    source_sql = Path(__file__).resolve().parents[1] / "sql/pilot_summary.sql"
    (tmp_path / "sql/pilot_summary.sql").write_bytes(source_sql.read_bytes())
    scope = tmp_path / "scope.json"
    scope.write_text(
        json.dumps(
            {
                "years": [2024],
                "reporters": [528, 392],
                "partners": [0],
                "hs_codes": ["848620"],
            }
        ),
        encoding="utf-8",
    )
    config = tmp_path / "query.json"
    config.write_text("{}", encoding="utf-8")
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    run(config, root=tmp_path)
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Archive reuse must be offline"))
    partial = build(scope, root=tmp_path)
    coverage = json.loads((partial / "coverage.json").read_text(encoding="utf-8"))
    with pytest.raises(PipelineError, match="requires every"):
        publish(partial, root=tmp_path)
    assert (coverage["observed"], coverage["not_collected"]) == (1, 1)
    with duckdb.connect(str(partial / "analysis.duckdb"), read_only=True) as con:
        sql = (Path(__file__).resolve().parents[1] / "sql/annual_world.sql").read_text()
        assert con.execute(sql).fetchall() == []

    japan = deepcopy(payload)
    japan["data"][0]["reporterCode"] = 392
    japan["data"][0]["reporterDesc"] = "Japan"
    japan["data"][0]["reporterISO"] = "JPN"
    config.write_text('{"reporter_code": 392}', encoding="utf-8")
    session = client(response(japan), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    run(config, root=tmp_path)
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Archive reuse must be offline"))
    complete = build(scope, root=tmp_path)
    published = publish(complete, root=tmp_path)
    assert (published / "fact_trade.parquet").is_file()
    with duckdb.connect(str(complete / "analysis.duckdb"), read_only=True) as con:
        shares = con.execute(sql).fetchall()
        assert len(shares) == 2
        assert sum(row[6] for row in shares) == pytest.approx(1.0)
        assert con.execute("SELECT count(*) FROM fact_trade").fetchone()[0] == 2
