"""Read-only Streamlit report over the latest quality-gated publication."""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
PUBLISHED = ROOT / "data/published"
CONTROLS = ROOT / "data/reference/export_controls.csv"
QUERIES = (
    "annual_world",
    "china_exposure",
    "china_imports",
    "china_mirror",
    "partner_flows",
    "partner_concentration",
    "quality_coverage",
)

# As on the 3D page: blue is the selling side, red is China as a buyer, grey is for comparison.
BLUE, RED, LIGHT, MID, DARK = "#2f9fd8", "#f0563f", "#d9dbde", "#8d9097", "#4b4e54"
TEXT, SOFT = "#d3d5d9", "#b3b6bb"
TAIWAN = "Taiwan*"
SHORT_NAMES = {
    "Rep. of Korea": "South Korea",
    "USA": "United States",
    "Taiwan (Other Asia, nes)": TAIWAN,
    "Viet Nam": "Vietnam",
    "China, Hong Kong SAR": "Hong Kong",
}
WITH_ARTICLE = {"Netherlands": "The Netherlands", "United States": "The United States"}
RULE_COUNTRIES = {"USA": "United States", "NLD": "Netherlands", "JPN": "Japan"}

number = st.column_config.NumberColumn
YEAR = number("Year", format="%d")
USD = "$%,.0f"


@st.cache_data
def load_dataset(directory: str):
    folder = Path(directory)
    with duckdb.connect() as con:
        for table in ("fact_trade", "selection_coverage"):
            con.execute(
                f"CREATE TABLE {table} AS SELECT * FROM read_parquet(?)",
                [str(folder / f"{table}.parquet")],
            )
        frames = {
            name: con.execute((ROOT / f"sql/{name}.sql").read_text(encoding="utf-8-sig")).fetchdf()
            for name in QUERIES
        }
    quality = json.loads((folder / "quality_report.json").read_text(encoding="utf-8"))
    return frames, quality


def billions(value: float) -> str:
    return f"${value / 1e9:,.1f}bn"


def percent(value: float) -> str:
    return f"{value:.0%}"


def moved(now: float, before: float, shown=billions) -> str:
    """Compare two values the way the reader sees them, after rounding."""
    if shown(now) == shown(before):
        return f"the same as {shown(before)}"
    return f"{'up' if now > before else 'down'} from {shown(before)}"


def headline(text: str) -> None:
    """Two dollar signs in one line would otherwise be read as a formula."""
    st.header(text.replace("$", r"\$"))


def total(frame, column, year, **match):
    """Sum of one column for one year, or None when there is no row for it."""
    rows = frame[frame["year"] == year]
    for name, value in match.items():
        rows = rows[rows[name] == value]
    return None if rows.empty else rows[column].sum()


def style(chart, height):
    return (
        chart.properties(height=height, background="transparent")
        .configure(font="Inter Tight, Segoe UI, sans-serif")
        .configure_view(strokeWidth=0)
        .configure_axis(
            labelColor=TEXT, labelFontSize=14, grid=False, domain=False, ticks=False, title=None
        )
    )


def ranking(frame, name, value, year, previous, limit=10, color=LIGHT):
    """Largest rows of one year. Thick bar: that year. Thin bar: the year before."""
    sums = frame.groupby(["year", name])[value].sum().div(1e9)
    now = sums.loc[year].nlargest(limit)
    data = now.rename("now").reset_index()
    data["before"] = float("nan")
    if previous is not None:
        data["before"] = data[name].map(sums.loc[previous])
    data["label"] = [
        f"{row.now:,.1f}"
        if pd.isna(row.before)
        else f"{row.now:,.1f}  ({row.now - row.before:+,.1f})"
        for row in data.itertuples()
    ]
    data["label"] = data["label"].str.replace("-", "−")
    tooltip = [
        alt.Tooltip(f"{name}:N", title="Country"),
        alt.Tooltip("now:Q", title=f"{year}, $bn", format=",.2f"),
    ]
    if previous is not None:
        tooltip.append(alt.Tooltip("before:Q", title=f"{previous}, $bn", format=",.2f"))
    data["end"] = data[["now", "before"]].max(axis=1)
    base = alt.Chart(data).encode(
        y=alt.Y(f"{name}:N", sort=list(now.index), axis=alt.Axis(labelLimit=180, labelPadding=10)),
        tooltip=tooltip,
    )
    x = alt.Scale(domain=[0, data["end"].max() * 1.28])
    thick = base.mark_bar(height=13, yOffset=4, cornerRadiusEnd=3).encode(
        x=alt.X("now:Q", axis=None, scale=x),
        color=alt.condition(alt.datum[name] == "China", alt.value(RED), alt.value(color)),
    )
    text = base.mark_text(align="left", dx=8, dy=4, fontSize=14, color=TEXT).encode(
        x=alt.X("end:Q", scale=x), text="label:N"
    )
    layers = [thick, text]
    if previous is not None:
        layers.insert(
            0,
            base.mark_bar(height=5, yOffset=-7, color="#63666c").encode(
                x=alt.X("before:Q", axis=None, scale=x)
            ),
        )
    return style(alt.layer(*layers), 42 * len(data) + 10)


def year_axis(frame):
    """Years in order, with an empty slot where the product code edition changes."""
    editions = frame.groupby("year")["hs_revision"].first()
    labels = []
    for year, edition in editions.items():
        if editions.get(year - 1, edition) != edition:
            labels.append(" ")
        labels.append(str(year))
    return labels


def stacked_years(frame, name, colors, axis, height=380, top=None, labels=True):
    """One column per year in $bn, split by the groups in colors (bottom to top)."""
    data = frame.copy()
    data["billions"] = data["value"] / 1e9
    data["label_year"] = data["year"].astype(str)
    order = list(colors)
    data["order"] = data[name].map(order.index)
    x = alt.X(
        "label_year:N",
        scale=alt.Scale(domain=axis, paddingInner=0.22),
        axis=alt.Axis(labelAngle=0, labelOverlap=True, labelPadding=8),
    )
    y = alt.Y("billions:Q", axis=None, scale=alt.Scale(domain=[0, top]) if top else alt.Scale())
    bars = (
        alt.Chart(data)
        .mark_bar(stroke="#0e0f11", strokeWidth=2)
        .encode(
            x=x,
            y=y,
            color=alt.Color(
                f"{name}:N", scale=alt.Scale(domain=order, range=list(colors.values())), legend=None
            ),
            order="order:Q",
            tooltip=[
                alt.Tooltip("label_year:N", title="Year"),
                alt.Tooltip(f"{name}:N", title="Buyer"),
                alt.Tooltip("billions:Q", title="$bn", format=",.2f"),
            ],
        )
    )
    if not labels:
        return style(bars, height)
    sums = data.groupby("label_year", as_index=False)["billions"].sum()
    tops = (
        alt.Chart(sums)
        .mark_text(dy=-10, fontSize=15, fontWeight=600, color="#f5f5f6")
        .encode(x=x, y="billions:Q", text=alt.Text("billions:Q", format=",.1f"))
    )
    return style(bars + tops, height)


def legend(colors):
    marks = "&emsp; ".join(
        f"<span style='color:{color}'>■</span>&nbsp;{name.replace(' ', '&nbsp;')}"
        for name, color in colors.items()
    )
    st.markdown(marks, unsafe_allow_html=True)


def show_chart(chart):
    st.altair_chart(chart, width="stretch", theme=None)


def numbers(frame, columns, file_name):
    """Full table and CSV, closed until asked for. columns maps names to labels or formats."""
    with st.expander("All numbers and CSV download"):
        st.dataframe(frame[list(columns)], hide_index=True, width="stretch", column_config=columns)
        st.download_button(
            "Download CSV",
            frame.to_csv(index=False).encode("utf-8"),
            file_name=file_name,
            mime="text/csv",
        )


st.set_page_config(page_title="Chipmaking Equipment Trade", layout="wide")
page = st.container(horizontal_alignment="center").container(width=1180, gap="medium")

folders = sorted(path for path in PUBLISHED.glob("batch_*") if path.is_dir())
if not folders:
    st.error("No published dataset found. Run the batch and publication commands in the README.")
    st.stop()

published = folders[-1]
frames, quality = load_dataset(str(published))
frames_short = {name: frame.replace(SHORT_NAMES) for name, frame in frames.items()}
all_years = sorted(int(year) for year in frames["annual_world"]["year"].unique())
all_sellers = (
    frames_short["annual_world"]
    .groupby("reporter")["trade_value_usd"]
    .sum()
    .sort_values(ascending=False)
    .index.tolist()
)
editions = frames["annual_world"].groupby("year")["hs_revision"].first()

with page:
    st.title("Chipmaking Equipment Trade")
    st.markdown(
        "Everyone talks about chips. This report follows the machines that make them: "
        "who sells them, who buys them, and what changed for China."
    )
    with st.container(horizontal=True, gap="large"):
        year = st.segmented_control("Year", all_years, default=all_years[-1], required=True)
        sellers = st.pills(
            "Sellers",
            all_sellers,
            selection_mode="multi",
            default=all_sellers,
            help="Applies to the sellers' own export records, not to China's import records. "
            "With none selected, all of them are shown.",
        )
sellers = sellers or all_sellers

# Only compare with the year before when both use the same edition of the product code.
previous = year - 1 if editions.get(year - 1) == editions[year] else None
if previous is not None:
    no_comparison = ""
elif year == all_years[0]:
    no_comparison = "first year in the data"
else:
    no_comparison = "not comparable with the year before"


def of_sellers(name):
    frame = frames_short[name]
    return frame[frame["reporter"].isin(sellers)]


def raw_of_sellers(name):
    """Same rows with the source's own country names, for tables and downloads."""
    frame = frames[name]
    return frame[frame["reporter"].replace(SHORT_NAMES).isin(sellers)].sort_values(
        "year", ascending=False, kind="stable"
    )


world, flows, exposure = map(of_sellers, ("annual_world", "partner_flows", "china_exposure"))
imports = frames_short["china_imports"]
axis = year_axis(frames["annual_world"])


def figure(label, frame, column, **match):
    now = total(frame, column, year, **match) or 0
    before = total(frame, column, previous, **match) if previous is not None else None
    note = no_comparison if before is None else moved(now, before)
    st.metric(
        label,
        billions(now),
        note or "no record the year before",
        delta_color="off",
        delta_arrow="off",
    )


def compare_key():
    if previous is None:
        st.caption(f"$ billion in {year}. No year before to compare with: {no_comparison}.")
    else:
        st.caption(f"$ billion. Thick bar: {year}. Thin bar: {previous}. In brackets: the change.")


with page:
    for column, (label, frame, value, match) in zip(
        st.columns(4),
        [
            ("Sellers' total exports", world, "trade_value_usd", {}),
            ("Sold to China", flows, "trade_value_usd", {"partner": "China"}),
            (f"Sold to {TAIWAN}", flows, "trade_value_usd", {"partner": TAIWAN}),
            ("China's imports, all origins", imports, "import_value_usd", {}),
        ],
        strict=True,
    ):
        with column:
            figure(label, frame, value, **match)

    overview, destinations, to_china, from_origin, about = st.tabs(
        ["Overview", "Destinations", "Sales to China", "China's imports", "About the data"]
    )

with overview:
    china_now = (total(flows, "trade_value_usd", year, partner="China") or 0) / total(
        world, "trade_value_usd", year
    )
    text = f"China took {percent(china_now)} of these exports in {year}"
    if previous is not None:
        china_before = (total(flows, "trade_value_usd", previous, partner="China") or 0) / total(
            world, "trade_value_usd", previous
        )
        text += f", {moved(china_now, china_before, percent)} in {previous}"
    headline(text)
    left, right = st.columns([2, 1], gap="large")
    with left:
        st.subheader("Who bought the machines")
        buyers = {"China": RED, TAIWAN: LIGHT, "South Korea": MID, "Everyone else": DARK}
        legend(buyers)
        grouped = flows.assign(
            buyer=flows["partner"].where(flows["partner"].isin(buyers), "Everyone else")
        )
        grouped = grouped.groupby(["year", "buyer"], as_index=False)["trade_value_usd"].sum()
        show_chart(
            stacked_years(
                grouped.rename(columns={"trade_value_usd": "value"}), "buyer", buyers, axis
            )
        )
        st.caption(
            "$ billion per year. The gap marks a new edition of the product code, "
            "so do not compare the years on either side of it."
        )
    with right:
        st.subheader("Who sold them")
        show_chart(ranking(world, "reporter", "trade_value_usd", year, previous, color=BLUE))
        compare_key()
    numbers(
        raw_of_sellers("annual_world"),
        {
            "year": YEAR,
            "reporter": "Seller",
            "trade_value_usd": number("Exports (USD)", format=USD),
            "share_of_selected_exporters": number("Share of the four sellers", format="percent"),
            "yoy_growth_same_revision": number("Change on year before", format="percent"),
            "hs_revision": "Code edition",
        },
        "exports_by_seller.csv",
    )

with destinations:
    first, second = (
        flows[flows["year"] == year].groupby("partner")["trade_value_usd"].sum().nlargest(2).index
    )
    st.header(f"{first} and {second} bought the most in {year}")
    show_chart(ranking(flows, "partner", "trade_value_usd", year, previous, limit=12))
    compare_key()
    concentration = of_sellers("partner_concentration")
    with st.expander("Does each seller depend on a few buyers?"):
        st.markdown(
            "The score (HHI) is close to 0 when sales are spread over many countries "
            "and 1 when one country buys everything."
        )
        scores = concentration.pivot(index="reporter", columns="year", values="partner_hhi")
        scores.columns = scores.columns.astype(str)
        st.dataframe(scores.rename_axis("Seller").style.format("{:.2f}"), width="stretch")
    numbers(
        raw_of_sellers("partner_flows"),
        {
            "year": YEAR,
            "reporter": "Seller",
            "partner": "Buyer",
            "trade_value_usd": number("Exports (USD)", format=USD),
            "share_of_exporter_world": number("Share of seller's exports", format="percent"),
        },
        "export_destinations.csv",
    )

with to_china:
    ranked = exposure[exposure["year"] == year].nlargest(1, "exports_to_china_usd").iloc[0]
    name = WITH_ARTICLE.get(ranked["reporter"], ranked["reporter"])
    headline(f"{name} sold China the most in {year}: {billions(ranked['exports_to_china_usd'])}")
    colors = {"China": RED, "Everyone else": DARK}
    legend(colors)
    top = exposure["world_exports_usd"].max() / 1e9 * 1.02
    shown = [name for name in all_sellers if name in sellers]
    for column, seller in zip(st.columns(len(shown), gap="medium"), shown, strict=True):
        rows = exposure[exposure["reporter"] == seller]
        parts = pd.concat(
            [
                pd.DataFrame(
                    {"year": rows["year"], "buyer": "China", "value": rows["exports_to_china_usd"]}
                ),
                pd.DataFrame(
                    {
                        "year": rows["year"],
                        "buyer": "Everyone else",
                        "value": rows["world_exports_usd"] - rows["exports_to_china_usd"],
                    }
                ),
            ]
        )
        with column:
            st.subheader(seller)
            share = total(rows, "china_share_of_world", year)
            st.markdown(
                f"**{percent(share)}** went to China in {year}"
                if share is not None
                else "No record"
            )
            show_chart(stacked_years(parts, "buyer", colors, axis, 220, top, labels=False))
    st.caption("All sellers use the same scale, so bar heights can be compared.")
    st.subheader("When the export rules arrived")
    st.markdown("Dates are context. Yearly data cannot show that a rule caused a change.")
    for rule in pd.read_csv(CONTROLS, parse_dates=["date"]).itertuples():
        when, what = st.columns([1, 4])
        when.markdown(f"**{rule.date:%d %b %Y}**  \n{RULE_COUNTRIES[rule.country]}")
        what.markdown(f"**{rule.title}**  \n{rule.summary} [Source]({rule.source_url})")
    numbers(
        raw_of_sellers("china_exposure"),
        {
            "year": YEAR,
            "reporter": "Seller",
            "exports_to_china_usd": number("Exports to China (USD)", format=USD),
            "world_exports_usd": number("All exports (USD)", format=USD),
            "china_share_of_world": number("China's share", format="percent"),
            "hs_revision": "Code edition",
        },
        "sales_to_china.csv",
    )

with from_origin:
    bought = total(imports, "import_value_usd", year)
    if bought is None:
        st.info(f"No Chinese import records for {year}.")
    else:
        text = f"China imported {billions(bought)} of machines in {year}"
        if previous is not None:
            before = total(imports, "import_value_usd", previous)
            text += f", {moved(bought, before)} in {previous}"
        headline(text)
        st.subheader("Where the machines were made")
        show_chart(ranking(imports, "origin", "import_value_usd", year, previous, color=BLUE))
        compare_key()
        st.markdown(
            "China records the country where goods were **made**. A rise from Singapore or "
            "Malaysia points to production there. It does not show machines being rerouted."
        )
        st.subheader(f"The same trade in two records, {year}")
        st.markdown(
            "The seller and China each report the trade between them. A gap is normal: imports "
            "include freight and insurance, shipments cross year ends, and the two sides define "
            "the partner country differently. Never add the two."
        )
        mirror = of_sellers("china_mirror")
        mirror = mirror[mirror["year"] == year].sort_values(
            "exporter_reported_usd", ascending=False
        )
        st.dataframe(
            pd.DataFrame(
                {
                    "Seller": mirror["reporter"],
                    "Seller says it sold": mirror["exporter_reported_usd"].map(billions),
                    "China says it bought": mirror["china_reported_usd"].map(billions),
                }
            ),
            hide_index=True,
            width="stretch",
        )
    numbers(
        frames["china_imports"].sort_values("year", ascending=False, kind="stable"),
        {
            "year": YEAR,
            "origin": "Made in",
            "import_value_usd": number("China's imports (USD)", format=USD),
            "share_of_china_imports": number("Share of China's imports", format="percent"),
        },
        "china_imports.csv",
    )

with about:
    st.header("What these numbers are, and what they are not")
    left, right = st.columns(2, gap="large")
    products = ", ".join(sorted(frames["annual_world"]["hs_code"].unique()))
    left.markdown(
        f"""
        - **Product:** machines that make chips, customs code HS {products}. Chips, spare parts
          and display-making machines are not included.
        - **Source:** UN Comtrade yearly records, {all_years[0]}–{all_years[-1]}, in US dollars
          of the day.
        - **Sellers:** {", ".join(sorted(all_sellers))}. Shares are of these sellers, not of the
          world market.
        - **Taiwan\\*:** the source calls it “Other Asia, nes”. It can also hold Asian trade
          without a stated country.
        """
    )
    right.markdown(
        """
        - Customs values are not company revenue or machine counts.
        - A missing record is not zero.
        - Export and import records are never added together.
        - The product code has a new edition from 2022, so 2021 and 2022 are not compared.
        - The numbers show what changed. They do not prove why.
        """
    )
    if quality["unmatched_or_inconsistent_bilateral_rows"] == 0:
        st.markdown(
            f"**All {quality['selection_count']} downloads passed the checks:** no missing "
            "values, no duplicates, and buyers add up to each seller's reported total."
        )
    with st.expander("Known limitations"):
        for item in quality["limitations"]:
            st.markdown(f"- {item}")
    with st.expander("Which downloads are behind this report"):
        st.caption(f"Published batch: {published.name}")
        st.dataframe(
            frames["quality_coverage"],
            hide_index=True,
            width="stretch",
            column_order=["year", "reporter_code", "flow_code", "status", "row_count", "snapshot"],
            column_config={
                "year": YEAR,
                "reporter_code": number("Country code", format="%d"),
                "flow_code": "X export, M import",
                "status": "Status",
                "row_count": "Rows",
                "snapshot": "Raw folder",
            },
        )
