"""Turn the aggregated tables into metrics and flags. Uses the tables alone, never household data."""
import math

import pandas as pd

from bgd.drivers import pick_drivers
from bgd.suppress import OTHER, TOTAL

REQUIRED = ["brand_period", "brand_week"]
OPTIONAL = ["household_period", "share_range"]
MAX_UNSIZED = 0.10

# term name: the level it is the log change of
HOUSEHOLD_TERMS = {
    "penetration": "penetration", "trips": "trips_per_hh", "units": "units_per_trip", "price": "price_per_unit",
}
# Without household data, growth can only be split into total units and price.
BASIC_TERMS = {"total_units": "units", "price": "price_per_unit"}

FORMULAS = {
    "value": "sum of sales value",
    "share": "100 * brand value / category value",
    "units": "sum of units",
    "buying_households": "distinct households buying",
    "trips": "distinct baskets",
    "penetration": "100 * buying households / active households",
    "trips_per_hh": "trips / buying households",
    "units_per_trip": "units / trips",
    "price_per_unit": "value / units",
    "price_per_pack_size": "value with size / volume with size",
    "distribution": "100 * category value in stores where the panel bought the brand / category value",
    "velocity": "value / distribution points",
    "deal_share": "100 * value on deal / value",
    "discount_depth": "100 * (1 - value on deal / regular value on deal)",
    "display_share": "100 * display value / value",
    "mailer_share": "100 * mailer value / value",
    "share_change": "share in period 2 - share in period 1",
    "share_low": "2.5th percentile of resampled share changes",
    "share_high": "97.5th percentile of resampled share changes",
    "gained_households": "households buying in period 2 only",
    "lost_households": "households buying in period 1 only",
    "retained_households": "households buying in both periods",
    "gained_value": "period 2 value from gained households",
}
PERCENT = {"share", "penetration", "distribution", "deal_share", "discount_depth", "display_share", "mailer_share"}
POINTS = {"share_change", "share_low", "share_high"}
MONEY = {"value", "gained_value"}
COUNTS = {"units", "buying_households", "trips", "gained_households", "lost_households", "retained_households"}
FROM_HOUSEHOLDS = {
    "trips", "penetration", "trips_per_hh", "units_per_trip",
    "gained_households", "lost_households", "retained_households", "gained_value",
}


def read_tables(folder):
    """Read the tables. Missing optional ones are returned as None."""
    tables = {}
    for name in REQUIRED + OPTIONAL:
        path = folder / f"{name}.csv"
        if path.exists():
            tables[name] = pd.read_csv(path, encoding="utf-8", dtype={"brand_owner": str})
        elif name in REQUIRED:
            raise SystemExit(f"missing required table: {name}.csv")
        else:
            tables[name] = None
    return tables


def calculate(tables):
    """Return ({(period, brand owner, metric): value}, flags). Suppressed metrics are left out."""
    brand = tables["brand_period"]
    brand = brand[brand["product_type"] == "ALL"].set_index(["brand_owner", "period"])
    household = tables["household_period"]
    if household is not None:
        household = household.set_index(["brand_owner", "period"])
    owners = [TOTAL] + sorted(set(brand.index.get_level_values("brand_owner")) - {TOTAL})
    sizes_usable = _sizes_usable(brand)

    levels = {}
    for owner in owners:
        for period in (1, 2):
            levels[owner, period] = _levels(brand, household, owner, period, sizes_usable)
    changes = {owner: _changes(levels, household, owner) for owner in owners}
    _add_ranges(changes, tables["share_range"])

    values = {}
    for owner in owners:
        for period in (1, 2):
            values.update({(str(period), owner, name): v for name, v in levels[owner, period].items()})
        values.update({("change", owner, name): v for name, v in changes[owner].items()})
    values = {key: float(value) for key, value in values.items() if pd.notna(value)}

    named = [owner for owner in owners if owner not in (TOTAL, OTHER)]
    flags = {owner: _flags(changes[owner], household is not None, sizes_usable) for owner in named}
    return values, flags


def _sizes_usable(brand):
    total = brand.loc[TOTAL]
    unsized = 1 - total["value_with_size"] / total["value"]
    return bool((unsized <= MAX_UNSIZED).all())


def _levels(brand, household, owner, period, sizes_usable):
    row = brand.loc[(owner, period)]
    level = {
        "value": row["value"],
        "share": 100 * row["value"] / brand.loc[(TOTAL, period), "value"],
        "units": row["units"],
        "buying_households": row["buying_households"],
        "price_per_unit": row["value"] / row["units"],
        "distribution": row["panel_distribution"],
        "velocity": row["value"] / row["panel_distribution"],
        "deal_share": 100 * row["value_on_deal"] / row["value"],
        "discount_depth": 100 * (1 - row["value_on_deal"] / row["regular_value_on_deal"]),
        "display_share": 100 * row["display_value"] / row["value"],
        "mailer_share": 100 * row["mailer_value"] / row["value"],
    }
    if sizes_usable and row["volume_with_size"] > 0:
        level["price_per_pack_size"] = row["value_with_size"] / row["volume_with_size"]
    if household is not None:
        buyers = household.loc[(owner, period)]
        level["trips"] = buyers["trips"]
        level["penetration"] = 100 * buyers["buying_households"] / buyers["active_households"]
        level["trips_per_hh"] = buyers["trips"] / buyers["buying_households"]
        level["units_per_trip"] = row["units"] / buyers["trips"]
    return level


def _log_change(levels, owner, name):
    return 100 * math.log(levels[owner, 2][name] / levels[owner, 1][name])


def _changes(levels, household, owner):
    terms = BASIC_TERMS if household is None else HOUSEHOLD_TERMS
    change = {}
    if household is not None:
        active = household["active_households"]
        change["growth_active_hh"] = 100 * math.log(active[owner, 2] / active[owner, 1])
    for term, level in terms.items():
        change[f"growth_{term}"] = _log_change(levels, owner, level)
        if owner != TOTAL:
            change[f"share_{term}"] = change[f"growth_{term}"] - _log_change(levels, TOTAL, level)
    if owner != TOTAL:
        change["share_change"] = levels[owner, 2]["share"] - levels[owner, 1]["share"]
        if household is not None:
            for name in ("gained_households", "lost_households", "retained_households", "gained_value"):
                change[name] = household.loc[(owner, 2), name]
    return change


def _add_ranges(changes, share_range):
    if share_range is None:
        return
    for row in share_range.itertuples():
        if row.brand_owner in changes:
            changes[row.brand_owner].update({"share_low": row.low, "share_high": row.high})


def _flags(change, has_households, sizes_usable):
    """no_clear_change is None when there is no range to test it with."""
    flags = {
        "no_clear_change": None, "mix_not_separable": not sizes_usable, "lead_drivers": [], "material_offsets": [],
    }
    if "share_low" not in change:
        return flags
    flags["no_clear_change"] = bool(change["share_low"] <= 0 <= change["share_high"])
    if has_households and not flags["no_clear_change"]:
        terms = {term: change[f"share_{term}"] for term in HOUSEHOLD_TERMS}
        flags.update(pick_drivers(change["share_change"], terms))
    return flags


# ---- how each number is presented ----------------------------------------------

def display(name, value):
    """The exact text a memo may use."""
    if name in POINTS:
        return f"{value:+z.1f} pts"
    if name in PERCENT:
        return f"{value:z.1f}%"
    if name in MONEY:
        return f"${value:,.0f}"
    if name in COUNTS:
        return f"{value:,.0f}"
    if name == "price_per_unit":
        return f"${value:.2f}"
    if name == "price_per_pack_size":
        return f"${value:.3f}"
    if name.startswith(("growth_", "share_")):
        return f"{value:+z.1f}"
    return f"{value:,.2f}"


def _unit(name):
    if name in POINTS:
        return "share points"
    if name in PERCENT:
        return "%"
    if name in MONEY:
        return "panel dollars"
    if name in COUNTS:
        return "count"
    if name == "price_per_unit":
        return "dollars per unit"
    if name == "price_per_pack_size":
        return "dollars per ounce"
    if name == "velocity":
        return "panel dollars per distribution point"
    if name.startswith(("growth_", "share_")):
        return "100 x log change"
    return "ratio"


def _formula(name):
    if name in FORMULAS:
        return FORMULAS[name]
    if name == "growth_active_hh":
        return "100 * ln(period 2 / period 1) of active households"
    kind, term = name.split("_", 1)
    level = {**HOUSEHOLD_TERMS, **BASIC_TERMS}[term]
    if kind == "growth":
        return f"100 * ln(period 2 / period 1) of {level}"
    return f"growth_{term} of the brand - growth_{term} of the category"


def _source(name, has_households):
    if name in ("share_low", "share_high"):
        return "share_range.csv"
    term = name.removeprefix("growth_").removeprefix("share_")
    is_term = name.startswith(("growth_", "share_")) and term in ("active_hh", "penetration", "trips", "units")
    if has_households and (name in FROM_HOUSEHOLDS or is_term):
        return "household_period.csv"
    return "brand_period.csv"


def _source_rows(name, owner, period):
    if name in ("share_low", "share_high"):
        return f"brand_owner={owner}"
    against_category = name in ("share", "share_change") or (name.startswith("share_") and period == "change")
    owners = f"{owner}, {TOTAL}" if against_category else owner
    periods = "1, 2" if period == "change" else period
    return f"brand_owner={owners}; period={periods}"


def entries(values, category, has_households):
    """One metrics.json entry per number, with a stable ID."""
    result = []
    for number, ((period, owner, name), value) in enumerate(values.items(), start=1):
        result.append({
            "id": f"M{number:04d}", "category": category, "brand_owner": owner, "period": period, "metric": name,
            "value": value, "unit": _unit(name), "display": display(name, value), "formula": _formula(name),
            "source_table": _source(name, has_households), "source_rows": _source_rows(name, owner, period),
        })
    return result
