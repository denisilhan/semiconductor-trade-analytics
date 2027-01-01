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

from semiconductor_intelligence.batch import archive_index, build, load_scope
from semiconductor_intelligence.comtrade import (
    PipelineError,
    Query,
    envelope,
    fetch,
    retry_delay,
    write_json,
)
from semiconductor_intelligence.pipeline import read_archived
from semiconductor_intelligence.publication import publish
from semiconductor_intelligence.validation import BOOLS, INTS, SCHEMA, validate

SQL = Path(__file__).resolve().parents[1] / "sql"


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


def write_scope(root, reporters):
    path = root / "scope.json"
    panel = {"years": [2024], "reporters": reporters, "partners": [0], "hs_codes": ["848620"]}
    path.write_text(json.dumps(panel), encoding="utf-8")
    return path


def test_offline_rebuild_is_identical_and_never_double_counts(tmp_path, payload, monkeypatch):
    scope = write_scope(tmp_path, [528])
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    first = build(scope, root=tmp_path, max_new=1)
    raw = next((tmp_path / "data/raw").iterdir())
    before = {p.name: p.read_bytes() for p in raw.iterdir()}
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Rebuild must be offline"))
    second = build(scope, root=tmp_path, max_new=1)
    assert first != second
    assert before == {p.name: p.read_bytes() for p in raw.iterdir()}
    tables = [pq.read_table(output / "fact_trade.parquet") for output in (first, second)]
    assert tables[0].equals(tables[1])
    assert tables[0]["primaryValue"].to_pylist() == [123.5]


def test_invalid_response_is_archived_but_produces_no_table(tmp_path, monkeypatch, payload):
    payload["data"][0]["reporterCode"] = 156
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    with pytest.raises(PipelineError):
        build(write_scope(tmp_path, [528]), root=tmp_path, max_new=1)
    raw = next((tmp_path / "data/raw").iterdir())
    assert (raw / "failure.json").is_file()
    assert (raw / "trade_attempt_1.body").is_file()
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
    with pytest.raises(PipelineError, match="Batch config"):
        build(config, root=tmp_path, max_new=1)


def test_batch_reuses_snapshots_and_suppresses_incomplete_share(tmp_path, payload, monkeypatch):
    scope = write_scope(tmp_path, [528, 392])
    session = client(response(payload), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    build(scope, root=tmp_path, max_new=1)
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Archive reuse must be offline"))
    partial = build(scope, root=tmp_path)
    coverage = json.loads((partial / "coverage.json").read_text(encoding="utf-8"))
    with pytest.raises(PipelineError, match="requires every"):
        publish(partial, root=tmp_path)
    assert (coverage["observed"], coverage["not_collected"]) == (1, 1)
    with duckdb.connect(str(partial / "analysis.duckdb"), read_only=True) as con:
        sql = (SQL / "annual_world.sql").read_text()
        rows = con.execute(sql).fetchall()
        assert [(row[1], row[5], row[6]) for row in rows] == [(528, 123.5, None)]

    japan = deepcopy(payload)
    japan["data"][0]["reporterCode"] = 392
    japan["data"][0]["reporterDesc"] = "Japan"
    japan["data"][0]["reporterISO"] = "JPN"
    session = client(response(japan), response(count_payload()))
    monkeypatch.setattr(requests, "Session", lambda: session)
    build(scope, root=tmp_path, max_new=1)
    monkeypatch.setattr(requests, "Session", lambda: pytest.fail("Archive reuse must be offline"))
    complete = build(scope, root=tmp_path)
    published = publish(complete, root=tmp_path)
    assert (published / "fact_trade.parquet").is_file()
    with duckdb.connect(str(complete / "analysis.duckdb"), read_only=True) as con:
        shares = con.execute(sql).fetchall()
        assert len(shares) == 2
        assert sum(row[6] for row in shares) == pytest.approx(1.0)
        assert con.execute("SELECT count(*) FROM fact_trade").fetchone()[0] == 2


ALL = Query(partner_code=None)


@pytest.fixture
def partner_payload(payload):
    """World 100 = China 60 + code 490 30 + Korea 10."""
    world = payload["data"][0]
    world.update(
        primaryValue=100.0, fobvalue=100.0, reporterDesc="Netherlands", partnerDesc="World"
    )
    rows = [world]
    for code, name, value in [
        (156, "China", 60.0),
        (490, "Other Asia, nes", 30.0),
        (410, "Rep. of Korea", 10.0),
    ]:
        rows.append(
            {
                **world,
                "partnerCode": code,
                "partnerDesc": name,
                "primaryValue": value,
                "fobvalue": value,
                "isReported": True,
                "isAggregate": False,
            }
        )
    return {"count": 4, "data": rows, "error": ""}


def test_all_partner_request_only_drops_the_partner_filter():
    single, every = Query().params(), ALL.params()
    assert single.pop("partnerCode") == "0"
    assert every == single


def test_all_partner_selection_keeps_every_row(partner_payload):
    table, _ = validate(partner_payload, ALL, count_payload(4))
    assert table["partnerCode"].to_pylist() == [0, 156, 490, 410]
    with pytest.raises(PipelineError):
        validate(partner_payload, Query(), count_payload(4))


@pytest.mark.parametrize("problem", ["no_world", "only_world", "mixed_revision", "duplicate"])
def test_all_partner_selection_rejects_unusable_rows(partner_payload, problem):
    rows = partner_payload["data"]
    if problem == "no_world":
        rows.pop(0)
    elif problem == "only_world":
        del rows[1:]
    elif problem == "mixed_revision":
        rows[1]["classificationCode"] = "H5"
    else:
        rows.append(deepcopy(rows[1]))
    partner_payload["count"] = len(rows)
    with pytest.raises(PipelineError):
        validate(partner_payload, ALL, count_payload(len(rows)))


def build_all_partner_batch(root, payload, monkeypatch):
    scope = root / "panel.json"
    scope.write_text(
        json.dumps(
            {"years": [2024], "reporters": [528], "partners": "all", "hs_codes": ["848620"]}
        ),
        encoding="utf-8",
    )
    session = client(response(payload), response(count_payload(len(payload["data"]))))
    monkeypatch.setattr(requests, "Session", lambda: session)
    return build(scope, root=root, max_new=1)


def test_all_partner_batch_publishes_flows_and_concentration(
    tmp_path, partner_payload, monkeypatch
):
    batch = build_all_partner_batch(tmp_path, partner_payload, monkeypatch)
    published = publish(batch, root=tmp_path)
    report = json.loads((published / "quality_report.json").read_text(encoding="utf-8"))
    assert (report["selection_count"], report["row_count"]) == (1, 4)
    assert report["max_partner_sum_gap"] == pytest.approx(0)

    with duckdb.connect(str(batch / "analysis.duckdb"), read_only=True) as con:
        flows = con.execute((SQL / "partner_flows.sql").read_text()).fetchdf()
        hhi = con.execute((SQL / "partner_concentration.sql").read_text()).fetchdf()
        annual = con.execute((SQL / "annual_world.sql").read_text()).fetchdf()
    assert flows["partner"].tolist() == ["China", "Taiwan (Other Asia, nes)", "Rep. of Korea"]
    assert flows["share_of_exporter_world"].tolist() == pytest.approx([0.6, 0.3, 0.1])
    assert hhi["partner_hhi"].tolist() == pytest.approx([0.46])
    assert annual["trade_value_usd"].tolist() == [100.0]


def test_publication_blocks_partners_that_do_not_add_up(tmp_path, partner_payload, monkeypatch):
    partner_payload["data"][3]["primaryValue"] = 5.0
    batch = build_all_partner_batch(tmp_path, partner_payload, monkeypatch)
    with pytest.raises(PipelineError, match="quality gate"):
        publish(batch, root=tmp_path)
    assert not (tmp_path / "data/published").exists()


def test_missing_exporter_blanks_shares_for_that_year_only():
    sql = (SQL / "annual_world.sql").read_text()
    with duckdb.connect() as con:
        con.execute("""
            CREATE TABLE fact_trade AS
            SELECT y AS refYear, r AS reporterCode, 'R' || r AS reporterDesc, 0 AS partnerCode,
                   'X' AS flowCode, '848620' AS cmdCode, 'H6' AS classificationCode,
                   100.0 AS primaryValue, false AS isReported, true AS isAggregate
            FROM (VALUES (2023, 1), (2023, 2), (2023, 3), (2024, 1), (2024, 2)) t(y, r)
        """)
        con.execute("""
            CREATE TABLE selection_coverage AS
            SELECT '848620' AS hs_code, 'X' AS flow_code, r AS reporter_code
            FROM (VALUES (1), (2), (3)) t(r)
        """)
        rows = con.execute(sql).fetchdf()
    assert rows.groupby("year").size().to_dict() == {2023: 3, 2024: 2}
    assert rows.loc[rows["year"] == 2023, "share_of_selected_exporters"].notna().all()
    assert rows.loc[rows["year"] == 2024, "share_of_selected_exporters"].isna().all()
    assert (rows.loc[rows["year"] == 2024, "yoy_growth_same_revision"] == 0).all()


def test_exports_and_imports_stay_separate(tmp_path, partner_payload, monkeypatch):
    imports = deepcopy(partner_payload)
    for row, code, value in zip(imports["data"], [0, 528, 702, 410], [80, 66, 9, 5], strict=True):
        row.update(
            reporterCode=156, flowCode="M", partnerCode=code, primaryValue=value, cifvalue=value
        )
    panel = {"years": [2024], "partners": "all", "hs_codes": ["848620"]}
    scope = tmp_path / "panel.json"
    panels = [{**panel, "reporters": [528]}, {**panel, "reporters": [156], "flow": "M"}]
    scope.write_text(json.dumps({"panels": panels}), encoding="utf-8")
    session = client(
        response(partner_payload),
        response(count_payload(4)),
        response(imports),
        response(count_payload(4)),
    )
    monkeypatch.setattr(requests, "Session", lambda: session)
    batch = build(scope, root=tmp_path, max_new=2, pause=0)
    publish(batch, root=tmp_path)

    with duckdb.connect(str(batch / "analysis.duckdb"), read_only=True) as con:
        frames = {
            name: con.execute((SQL / f"{name}.sql").read_text()).fetchdf()
            for name in ("annual_world", "partner_flows", "china_imports", "china_mirror")
        }
    assert frames["annual_world"]["share_of_selected_exporters"].tolist() == [1.0]
    assert set(frames["partner_flows"]["reporter_code"]) == {528}
    assert frames["china_imports"]["import_value_usd"].sum() == 80
    assert frames["china_mirror"]["china_to_exporter_ratio"].tolist() == pytest.approx([1.1])


def test_scope_rejects_a_selection_requested_twice(tmp_path):
    panel = {"years": [2024], "reporters": [528], "partners": "all", "hs_codes": ["848620"]}
    scope = tmp_path / "panel.json"
    scope.write_text(json.dumps({"panels": [panel, panel]}), encoding="utf-8")
    with pytest.raises(PipelineError, match="twice"):
        load_scope(scope)


def test_failed_snapshot_is_never_reused(tmp_path, partner_payload, monkeypatch):
    build_all_partner_batch(tmp_path, partner_payload, monkeypatch)
    raw = next((tmp_path / "data/raw").iterdir())
    assert len(archive_index(tmp_path)) == 1
    write_json(raw / "failure.json", {"error": "failed later"})
    assert archive_index(tmp_path) == {}
