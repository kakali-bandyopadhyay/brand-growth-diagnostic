"""Checks on a folder of aggregated tables, before anything is calculated."""
from bgd.metrics import OPTIONAL
from bgd.suppress import FLOOR, TOTAL
from bgd.tables import COLUMNS

KEYS = {
    "brand_period": ["period", "product_type", "brand_owner"],
    "brand_week": ["week", "brand_owner"],
    "household_period": ["period", "brand_owner"],
    "share_range": ["brand_owner"],
}


def check_tables(tables):
    """Return (errors, notes). Any error means stop."""
    errors, notes = [], []
    present = {name: table for name, table in tables.items() if table is not None}
    notes += [f"{name}.csv is missing" for name in OPTIONAL if name not in present]
    for name, table in present.items():
        errors += _check_shape(name, table)
    if errors:
        return errors, notes

    brand = present["brand_period"]
    errors += _check_brands(brand)
    if "household_period" in present:
        errors += _check_households(present["household_period"], brand)
    if "share_range" in present:
        ranges = present["share_range"]
        if (ranges["low"] > ranges["high"]).any():
            errors.append("share_range.csv: a low limit is above its high limit")
        if not set(_named(brand)) <= set(ranges["brand_owner"]):
            errors.append("share_range.csv: a brand owner has no range")
    return errors, notes


def _named(table):
    return sorted(set(table["brand_owner"]) - {TOTAL})


def _check_shape(name, table):
    missing = [column for column in COLUMNS[name] if column not in table.columns]
    if missing:
        return [f"{name}.csv: missing columns: {', '.join(missing)}"]
    errors = []
    if "household_id" in table.columns:
        errors.append(f"{name}.csv: holds household-level rows; only aggregated tables are allowed")
    if table.duplicated(KEYS[name]).any():
        errors.append(f"{name}.csv: repeated rows for the same {', '.join(KEYS[name])}")
    if "period" in table.columns and set(table["period"]) != {1, 2}:
        errors.append(f"{name}.csv: period must be 1 and 2")
    if name != "share_range" and TOTAL not in set(table["brand_owner"]):
        errors.append(f"{name}.csv: no {TOTAL} row")
    if "category" in table.columns and table["category"].nunique() != 1:
        errors.append(f"{name}.csv: must hold exactly one category")
    if "buying_households" in table.columns and (table["buying_households"] < FLOOR).any():
        errors.append(f"{name}.csv: a figure covers fewer than {FLOOR} buying households")
    return errors


def _check_brands(brand):
    errors = []
    every_type = brand[brand["product_type"] == "ALL"]
    if (every_type.groupby("brand_owner")["period"].nunique() != 2).any():
        errors.append("brand_period.csv: a brand owner is missing one of the periods")
    if (every_type[["value", "units"]] <= 0).any(axis=None):
        errors.append("brand_period.csv: value and units must be above zero")
    for period, rows in every_type.groupby("period"):
        is_total = rows["brand_owner"] == TOTAL
        gap = rows.loc[is_total, "value"].sum() - rows.loc[~is_total, "value"].sum()
        if abs(gap) > 0.01:
            errors.append(f"brand_period.csv: brand owners do not add up to the category in period {period}")
    return errors


def _check_households(household, brand):
    keys = ["brand_owner", "period"]
    columns = ["value", "units", "buying_households"]
    every_type = brand[brand["product_type"] == "ALL"].set_index(keys)[columns].sort_index()
    other = household.set_index(keys)[columns].sort_index()
    if not other.index.equals(every_type.index):
        return ["household_period.csv: brand owners or periods differ from brand_period.csv"]
    if ((other - every_type).abs() > 0.01).any(axis=None):
        return ["household_period.csv: figures differ from brand_period.csv"]
    if (household["buying_households"] > household["active_households"]).any():
        return ["household_period.csv: more buying households than active households"]
    return []
