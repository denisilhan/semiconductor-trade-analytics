"""Strict source contract; preserve missing measures and quality flags."""

import math

import pyarrow as pa

from .comtrade import PipelineError

STRINGS = """typeCode freqCode period reporterISO reporterDesc flowCode flowDesc
partnerISO partnerDesc partner2ISO partner2Desc classificationCode classificationSearchCode
cmdCode cmdDesc customsCode customsDesc mosCode motDesc qtyUnitAbbr altQtyUnitAbbr""".split()
INTS = """refPeriodId refYear refMonth reporterCode partnerCode partner2Code aggrLevel
motCode qtyUnitCode altQtyUnitCode legacyEstimationFlag""".split()
BOOLS = """isOriginalClassification isLeaf isQtyEstimated isAltQtyEstimated
isNetWgtEstimated isGrossWgtEstimated isReported isAggregate""".split()
NUMBERS = "qty altQty netWgt grossWgt cifvalue fobvalue primaryValue".split()
SCHEMA = pa.schema(
    [(k, pa.string()) for k in STRINGS]
    + [(k, pa.int64()) for k in INTS]
    + [(k, pa.bool_()) for k in BOOLS]
    + [(k, pa.float64()) for k in NUMBERS]
)
GRAIN = """typeCode freqCode period reporterCode partnerCode flowCode classificationCode
cmdCode partner2Code customsCode motCode mosCode""".split()


def check_envelope(payload, query, count_payload):
    """The response must be complete: counts agree and the preview cap is not reached."""
    records = payload.get("data")
    if not isinstance(records, list) or not records:
        raise PipelineError("Empty or missing data; absence is not zero trade")
    if type(payload.get("count")) is not int or payload["count"] != len(records):
        raise PipelineError("Envelope count does not match returned rows")
    if len(records) >= query.max_records:
        raise PipelineError("Preview limit reached: completeness cannot be established")
    # Official comtradeapicall reads count-only totals from the envelope count.
    if (
        type(count_payload.get("count")) is not int
        or count_payload["count"] != len(records)
        or not isinstance(count_payload.get("data"), dict)
        or count_payload["data"].get("cmdCode") is not None
    ):
        raise PipelineError("Count-only result is missing or differs from returned rows")
    return records


def expected_values(query):
    """Field values that every returned row must repeat from the request."""
    expected = {
        "typeCode": "C",
        "freqCode": "A",
        "period": str(query.year),
        "refYear": query.year,
        "refMonth": 52,
        "refPeriodId": query.year * 10000 + 101,
        "reporterCode": query.reporter_code,
        "partnerCode": query.partner_code,
        "flowCode": query.flow_code,
        "cmdCode": query.commodity_code,
        "aggrLevel": 6,
        "partner2Code": 0,
        "customsCode": "C00",
        "motCode": 0,
        "mosCode": "0",
        "classificationSearchCode": query.classification,
    }
    if query.partner_code is None:
        del expected["partnerCode"]
    return expected


def check_row(row, query, expected):
    """One row must match the known schema, value types and requested selection."""
    if not isinstance(row, dict) or set(row) != set(SCHEMA.names):
        actual = set(row) if isinstance(row, dict) else set()
        raise PipelineError(
            f"Schema drift: missing={set(SCHEMA.names) - actual}, "
            f"unexpected={actual - set(SCHEMA.names)}"
        )
    for name in STRINGS + INTS + BOOLS + NUMBERS:
        value = row[name]
        if value is None:
            continue
        valid = (
            (name in STRINGS and type(value) is str)
            or (name in INTS and type(value) is int)
            or (name in BOOLS and type(value) is bool)
            or (
                name in NUMBERS
                and type(value) in (int, float)
                and math.isfinite(value)
                and value >= 0
            )
        )
        if not valid:
            raise PipelineError(f"Invalid type or value for {name}: {value!r}")
    for name, value in expected.items():
        if row[name] != value:
            raise PipelineError(f"Selection mismatch: {name}={row[name]!r}, expected {value!r}")
    if row["classificationCode"] not in ("H3", "H4", "H5", "H6"):
        raise PipelineError("Missing or unsupported actual HS revision")
    if query.classification != "HS" and row["classificationCode"] != query.classification:
        raise PipelineError("Actual classification differs from requested revision")
    if row["partnerCode"] is None:
        raise PipelineError("Missing partner code")
    if any(row[name] is None for name in BOOLS):
        raise PipelineError("Missing critical classification or quality flag")
    if not row["isLeaf"]:
        raise PipelineError("Expected an HS6 leaf product")


def quality_notes(row, query):
    """Things a reader should know about a valid row. These never block a batch."""
    warnings = []
    if row["primaryValue"] is None:
        warnings.append("Primary trade value missing; do not interpret as zero")
    if row["qtyUnitCode"] in (None, -1):
        warnings.append("Primary quantity unit unavailable; qty is not a machine count")
    if row["isAggregate"]:
        warnings.append("Record aggregated by UNSD")
    if not row["isReported"]:
        warnings.append("Record is not directly reported by the country")
    if not row["isOriginalClassification"]:
        warnings.append("Classification is converted, not originally reported")
    for name in BOOLS:
        if "Estimated" in name and row[name]:
            warnings.append(f"{name}=true")
    for name in ("qty", "altQty", "netWgt", "grossWgt"):
        if row[name] == 0:
            warnings.append(f"{name}=0 preserved; not proof of physical absence")
    value_field = "fobvalue" if query.flow_code == "X" else "cifvalue"
    if row["primaryValue"] != row[value_field]:
        warnings.append(f"primaryValue differs from {value_field}; inspect valuation")
    return warnings


def validate(payload, query, count_payload):
    records = check_envelope(payload, query, count_payload)
    expected = expected_values(query)
    keys = set()
    for row in records:
        check_row(row, query, expected)
        key = tuple(row[k] for k in GRAIN)
        if key in keys:
            raise PipelineError("Duplicate trade grain")
        keys.add(key)
    world_rows = [r for r in records if r["partnerCode"] == 0]
    if query.partner_code is None:
        if len(world_rows) != 1 or len(records) < 2:
            raise PipelineError("An all-partner selection needs one World row and its partners")
        if len({r["classificationCode"] for r in records}) != 1:
            raise PipelineError("One selection must not mix HS revisions")
        # Quality notes describe World; partner rows keep their own flags.
        row = world_rows[0]
    elif len(records) != 1:
        raise PipelineError("One annual HS6 selection must yield one row in classic mode")
    else:
        row = records[0]
    return pa.Table.from_pylist(records, schema=SCHEMA), {
        "row_count": len(records),
        "grain": GRAIN,
        "duplicate_count": 0,
        "null_counts": {k: sum(r[k] is None for r in records) for k in SCHEMA.names},
        "source_types": {field.name: str(field.type) for field in SCHEMA},
        "warnings": quality_notes(row, query),
        "completeness": "bounded_selection_count_and_grain_verified",
        "completeness_scope": "This exact selection only; preview is capped, not a full dataset",
    }
