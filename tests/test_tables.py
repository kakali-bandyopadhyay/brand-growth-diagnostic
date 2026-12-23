"""Builder tests on made-up data. These run everywhere, including CI."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bgd import suppress  # noqa: E402
from bgd.metrics import calculate, display, entries  # noqa: E402
from bgd.tables import build_tables  # noqa: E402
from bgd.validate import check_tables  # noqa: E402


def made_up_lines(spec):
    """spec: {owner: (first household, count, period 2 spend)}; every buyer buys in every week."""
    records = []
    for owner, (first, count, later_spend) in spec.items():
        for household in range(first, first + count):
            for week in suppress.WEEKS:
                records.append({
                    "household_id": f"h{household:03d}", "store_id": "s1", "basket_id": f"{household}-{week}",
                    "week": week, "period": 1 if week < 27 else 2, "brand_owner": owner, "product_type": "ONE",
                    "value": 2.0 if week < 27 else later_spend, "units": 1, "volume": 10.0,
                })
    lines = pd.DataFrame(records)
    lines["regular_value"] = lines["value"] + 1
    return lines.assign(on_deal=True, on_display=True, in_mailer=True)


def tables_for(spec):
    return build_tables(made_up_lines(spec), "MADE UP", [f"h{i:03d}" for i in range(200)], {1: 200, 2: 200})


@pytest.fixture(scope="module")
def simple():
    return tables_for({"A": (0, 60, 3.0), "B": (40, 60, 2.0)})[0]


def test_small_brand_owners_are_pooled():
    tables, rule = tables_for({"A": (0, 60, 2.0), "B": (0, 20, 2.0), "C": (20, 20, 2.0)})
    assert rule["branch"] == 1
    assert set(tables["brand_period"]["brand_owner"]) == {"A", suppress.OTHER, suppress.TOTAL}
    assert check_tables(tables) == ([], [])
    _, flags = calculate(tables)
    assert set(flags) == {"A"}


@pytest.mark.parametrize("hidden,total_blanked", [(["B"], True), (["B", "C"], False)])
def test_category_total_is_blanked_when_it_would_expose_a_brand_owner(hidden, total_blanked):
    lines = made_up_lines({"A": (0, 60, 2.0), "B": (0, 40, 2.0), "C": (40, 40, 2.0)})
    first_buyers = {f"h{i:03d}" for i in [*range(20), *range(40, 60)]}
    lines["on_display"] = ~lines["brand_owner"].isin(hidden) | lines["household_id"].isin(first_buyers)
    blanked = suppress.blanked_measures(lines)
    assert {(owner, "display_value") for owner in hidden} <= blanked
    assert ((suppress.TOTAL, "display_value") in blanked) == total_blanked


def test_weekly_series_is_withheld_when_it_would_expose_the_other():
    lines = made_up_lines({"A": (0, 60, 2.0), "B": (0, 60, 2.0), "C": (0, 40, 2.0)})
    lines = lines[(lines["brand_owner"] != "C") | (lines["week"] != 5)]
    # C cannot be shown. Alone it would be exposed, so the smaller of A and B goes too.
    lines.loc[lines["brand_owner"] == "B", "value"] = 1.0
    assert suppress.owners_with_weekly_series(lines) == ["A"]


def test_small_household_flows_are_blank(simple):
    rows = simple["household_period"].query("brand_owner == 'A'")
    assert rows[["gained_households", "gained_value", "lost_households", "retained_households"]].isna().all(axis=None)


def test_same_seed_gives_the_same_range(simple):
    again = tables_for({"A": (0, 60, 3.0), "B": (40, 60, 2.0)})[0]
    pd.testing.assert_frame_equal(simple["share_range"], again["share_range"])


def test_missing_household_table_drops_household_metrics(simple):
    values, flags = calculate({**simple, "household_period": None})
    names = {name for _, _, name in values}
    assert not names & {"penetration", "trips", "growth_penetration", "share_trips", "gained_households"}
    growth = values["change", "A", "growth_total_units"] + values["change", "A", "growth_price"]
    assert growth == pytest.approx(100 * np.log(1.5))
    assert flags["A"]["lead_drivers"] == []
    assert entries(values, "MADE UP", False)


def test_missing_range_means_no_driver_and_no_verdict(simple):
    values, flags = calculate({**simple, "share_range": None})
    assert flags["A"]["no_clear_change"] is None
    assert flags["A"]["lead_drivers"] == []
    assert ("change", "A", "share_low") not in values


def test_missing_sizes_mean_no_pack_price(simple):
    brand = simple["brand_period"].assign(value_with_size=lambda t: 0.85 * t["value"])
    values, flags = calculate({**simple, "brand_period": brand})
    assert "price_per_pack_size" not in {name for _, _, name in values}
    assert flags["A"]["mix_not_separable"]


@pytest.mark.parametrize("change,message", [
    (lambda t: t.assign(buying_households=29), "fewer than 30"),
    (lambda t: t[t["brand_owner"] != "B"], "do not add up"),
    (lambda t: t[t["period"] == 1], "period must be 1 and 2"),
    (lambda t: t.drop(columns="units"), "missing columns: units"),
    (lambda t: t.assign(household_id="h1"), "household-level"),
])
def test_validate_rejects_bad_tables(simple, change, message):
    errors, _ = check_tables({**simple, "brand_period": change(simple["brand_period"])})
    assert any(message in error for error in errors), errors


@pytest.mark.parametrize("name,value,text", [
    ("share", 30.14, "30.1%"), ("share_change", 3.56, "+3.6 pts"), ("share_low", -0.01, "+0.0 pts"),
    ("value", 9110.2, "$9,110"), ("price_per_unit", 2.936, "$2.94"), ("price_per_pack_size", 0.21958, "$0.220"),
    ("units", 1234, "1,234"), ("trips_per_hh", 2.345, "2.35"), ("share_penetration", -17.67, "-17.7"),
])
def test_display_text(name, value, text):
    assert display(name, value) == text
