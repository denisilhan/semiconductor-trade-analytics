"""Read-only Streamlit view of the published MVP dataset."""

from __future__ import annotations

import json
from pathlib import Path

import duckdb
import streamlit as st

ROOT = Path(__file__).resolve().parent
PUBLISHED = ROOT / "data/published"


@st.cache_data
def load_dataset(directory: str):
    folder = Path(directory)
    with duckdb.connect() as con:
        con.execute(
            "CREATE TABLE fact_trade AS SELECT * FROM read_parquet(?)",
            [str(folder / "fact_trade.parquet")],
        )
        con.execute(
            "CREATE TABLE selection_coverage AS SELECT * FROM read_parquet(?)",
            [str(folder / "selection_coverage.parquet")],
        )
        annual = con.execute(
            (ROOT / "sql/annual_world.sql").read_text(encoding="utf-8-sig")
        ).fetchdf()
        china = con.execute(
            (ROOT / "sql/china_exposure.sql").read_text(encoding="utf-8-sig")
        ).fetchdf()
        coverage = con.execute(
            (ROOT / "sql/quality_coverage.sql").read_text(encoding="utf-8-sig")
        ).fetchdf()
    quality = json.loads((folder / "quality_report.json").read_text(encoding="utf-8"))
    return annual, china, coverage, quality


st.set_page_config(page_title="Semiconductor equipment trade", layout="wide")
st.title("Semiconductor equipment trade")
st.caption("UN Comtrade · exports · HS 848620 · Netherlands and Japan · 2018–2024")

folders = sorted(path for path in PUBLISHED.glob("batch_*") if path.is_dir())
if not folders:
    st.error("No published dataset found. Run the batch and publication commands in the README.")
    st.stop()

annual, china, coverage, quality = load_dataset(str(folders[-1]))
overview, exposure, method = st.tabs(
    ["Selected exporter comparison", "China exposure", "Data quality & method"]
)

with overview:
    st.subheader("Annual World export values")
    st.write(
        "World values are source aggregates. Shares use only the two selected exporters "
        "as the denominator; they are not global market shares."
    )
    chart = annual.copy()
    chart["series"] = chart["reporter"] + " · " + chart["hs_revision"]
    st.line_chart(chart, x="year", y="trade_value_usd", color="series")
    st.caption("Separate line segments mark the H5 → H6 classification change in 2022.")
    st.dataframe(
        annual[
            [
                "year",
                "reporter",
                "hs_revision",
                "trade_value_usd",
                "share_of_selected_exporters",
                "yoy_growth_same_revision",
            ]
        ],
        hide_index=True,
    )

with exposure:
    st.subheader("Exports to China as a share of World exports")
    st.write(
        "Each share compares the China bilateral value with the same reporter, year, "
        "product, flow, and HS revision's World total."
    )
    chart = china.copy()
    chart["series"] = chart["reporter"] + " · " + chart["hs_revision"]
    st.line_chart(chart, x="year", y="china_share_of_world", color="series")
    st.dataframe(china, hide_index=True)

with method:
    st.subheader("Coverage and provenance")
    col1, col2, col3 = st.columns(3)
    col1.metric("Validated selections", quality["selection_count"])
    col2.metric("Null trade values", quality["null_trade_values"])
    col3.metric("Duplicate business grain", quality["duplicate_business_grain"])
    st.write("Each row is a reporter × partner × year × export flow × HS6 observation.")
    st.write("Missing selections are unavailable, never zero. Repeated snapshots are versions.")
    st.write("Requested classification is HS (as reported); actual revision is retained.")
    st.write("World is an aggregate. China is a bilateral partner; the two are not summed.")
    st.write("Nominal customs values are not company revenue, shipments, or causal evidence.")
    st.dataframe(coverage, hide_index=True)
    with st.expander("Known limitations"):
        for item in quality["limitations"]:
            st.write("• " + item)
