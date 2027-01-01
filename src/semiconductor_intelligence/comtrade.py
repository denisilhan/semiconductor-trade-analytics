"""Bounded, auditable ingestion of annual HS6 Comtrade selections."""

from __future__ import annotations

import hashlib
import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from uuid import uuid4

import requests


class PipelineError(ValueError):
    """An explicit transport, contract, or completeness failure."""


@dataclass(frozen=True)
class Query:
    """One reporter, year and product; partner_code=None requests every partner."""

    reporter_code: int = 528
    partner_code: int | None = 0
    year: int = 2024
    commodity_code: str = "848620"
    flow_code: str = "X"
    classification: str = "HS"
    max_records: int = 500
    connect_timeout: float = 10
    read_timeout: float = 45
    max_attempts: int = 3

    def __post_init__(self):
        for name, low, high in [
            ("reporter_code", 1, 999),
            ("partner_code", 0, 999),
            ("year", 2007, 2025),
            ("max_records", 2, 500),
            ("max_attempts", 1, 5),
        ]:
            value = getattr(self, name)
            if name == "partner_code" and value is None:
                continue
            if type(value) is not int or not low <= value <= high:
                raise PipelineError(f"Invalid {name}: expected integer {low}..{high}")
        if (
            not isinstance(self.commodity_code, str)
            or len(self.commodity_code) != 6
            or not self.commodity_code.isascii()
            or not self.commodity_code.isdigit()
        ):
            raise PipelineError("commodity_code must be one six-digit string")
        if self.flow_code not in ("X", "M"):
            raise PipelineError("Only one Export (X) or Import (M) flow is supported")
        if self.classification not in ("HS", "H3", "H4", "H5", "H6"):
            raise PipelineError("Unsupported HS classification")
        for value in (self.connect_timeout, self.read_timeout):
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= 120:
                raise PipelineError("Timeout must be finite and in (0, 120] seconds")

    @property
    def endpoint(self):
        return f"https://comtradeapi.un.org/public/v1/preview/C/A/{self.classification}"

    def params(self, *, count_only=False):
        params = {
            "reporterCode": str(self.reporter_code),
            "partnerCode": str(self.partner_code),
            "period": str(self.year),
            "cmdCode": self.commodity_code,
            "flowCode": self.flow_code,
            "partner2Code": "0",
            "customsCode": "C00",
            "motCode": "0",
            "maxRecords": self.max_records,
            "breakdownMode": "classic",
            "includeDesc": "true",
            "countOnly": str(count_only).lower(),
        }
        if self.partner_code is None:
            del params["partnerCode"]  # Omitting the filter returns World plus every partner.
        return params


def write_json(path, value):
    """Exclusive creation: never overwrite an existing artifact."""
    with Path(path).open("x", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2, ensure_ascii=False, allow_nan=False)
        handle.write("\n")


def envelope(body):
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeError) as exc:
        raise PipelineError("Response is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise PipelineError("API envelope must be an object")
    if payload.get("error") or payload.get("statusCode", 200) != 200:
        raise PipelineError(f"API error: {payload.get('error') or payload.get('message')}")
    return payload


def retry_delay(header, attempt):
    """Respect Retry-After up to 60 seconds; fail rather than retry too early."""
    delay = min(2**attempt, 30)
    if header:
        try:
            delay = float(header)
        except ValueError:
            try:
                delay = (parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                pass
    if not math.isfinite(delay) or delay > 60:
        raise PipelineError("Retry-After exceeds the bounded retry budget; rerun later")
    return max(0, delay)


def fetch(query, directory, label, *, count_only=False, session=None, sleep=time.sleep):
    """Archive every HTTP response before parsing; log transport failures separately."""
    params = query.params(count_only=count_only)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with requests.Session() if session is None else session as client:
        for attempt in range(1, query.max_attempts + 1):
            stem = f"{label}_attempt_{attempt}"
            metadata = {
                "endpoint": query.endpoint,
                "params": params,
                "started_at_utc": datetime.now(UTC).isoformat(),
                "attempt": attempt,
                "config": asdict(query),
            }
            try:
                response = client.get(
                    query.endpoint,
                    params=params,
                    timeout=(query.connect_timeout, query.read_timeout),
                    allow_redirects=False,
                )
            except (requests.Timeout, requests.ConnectionError) as exc:
                metadata["transport_error"] = type(exc).__name__
                write_json(directory / f"{stem}.metadata.json", metadata)
                if attempt == query.max_attempts:
                    raise PipelineError(f"{type(exc).__name__}: retry budget exhausted") from exc
                sleep(retry_delay(None, attempt))
                continue
            except requests.RequestException as exc:
                metadata["transport_error"] = type(exc).__name__
                write_json(directory / f"{stem}.metadata.json", metadata)
                raise PipelineError(type(exc).__name__) from exc
            body = response.content
            with (directory / f"{stem}.body").open("xb") as handle:
                handle.write(body)
            metadata.update(
                {
                    "downloaded_at_utc": datetime.now(UTC).isoformat(),
                    "source_url": response.url,
                    "http_status": response.status_code,
                    "sha256": hashlib.sha256(body).hexdigest(),
                    "content_type": response.headers.get("Content-Type"),
                    "retry_after": response.headers.get("Retry-After"),
                    "body_file": f"{stem}.body",
                }
            )
            write_json(directory / f"{stem}.metadata.json", metadata)
            if response.status_code in (408, 429, 500, 502, 503, 504):
                if attempt == query.max_attempts:
                    raise PipelineError(f"HTTP {response.status_code}: retry budget exhausted")
                sleep(retry_delay(response.headers.get("Retry-After"), attempt))
                continue
            if response.status_code != 200:
                raise PipelineError(f"HTTP {response.status_code}; inspect archived response")
            return envelope(body), metadata
    raise PipelineError("No successful response")


def new_run_id():
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid4().hex[:12]
