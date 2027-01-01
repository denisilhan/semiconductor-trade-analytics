from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]


def load_app():
    return AppTest.from_file(ROOT / "app.py", default_timeout=15).run()


def test_report_loads_published_dataset():
    app = load_app()

    assert not app.exception
    assert app.title[0].value == "Chipmaking Equipment Trade"
    assert [tab.label for tab in app.tabs] == [
        "Overview",
        "Destinations",
        "Sales to China",
        "China's imports",
        "About the data",
    ]
    assert len(app.metric) == 4
    assert any("passed the checks" in block.value for block in app.markdown)


def test_every_year_opens_and_the_code_break_is_not_compared():
    app = load_app()
    for year in app.segmented_control[0].options:
        app.segmented_control[0].set_value(int(year)).run()
        assert not app.exception
        assert all(year in header.value for header in app.header[:4])
        compared = [metric.delta.startswith(("up", "down", "the same")) for metric in app.metric]
        assert compared == [year not in ("2018", "2022")] * 4


def test_seller_filter_changes_exports_but_not_chinas_imports():
    app = load_app()
    everyone = [metric.value for metric in app.metric]
    app.pills[0].set_value(["South Korea"]).run()
    assert not app.exception
    one = [metric.value for metric in app.metric]
    assert one[0] != everyone[0] and one[3] == everyone[3]

    app.pills[0].set_value([]).run()
    assert [metric.value for metric in app.metric] == everyone


def test_export_control_dates_are_valid_and_sourced():
    rows = pd.read_csv(ROOT / "data/reference/export_controls.csv")
    assert rows.notna().all().all()
    assert pd.to_datetime(rows["date"], format="%Y-%m-%d").is_monotonic_increasing
    assert set(rows["country"]) <= {"USA", "JPN", "NLD"}
    assert rows["source_url"].str.startswith("https://").all()
