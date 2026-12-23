"""Build the four aggregated tables from the purchase lines."""
import pandas as pd

from bgd import suppress
from bgd.bootstrap import share_ranges
from bgd.suppress import FLOOR, MEASURES, PERIODS, TOTAL

COLUMNS = {
    "brand_period": [
        "period", "category", "product_type", "brand_owner", "private_label", "value", "units",
        "buying_households", "value_on_deal", "regular_value_on_deal", "display_value", "mailer_value",
        "value_with_size", "volume_with_size", "panel_distribution",
    ],
    "brand_week": ["week", "category", "brand_owner", "value", "buying_households"],
    "household_period": [
        "period", "brand_owner", "active_households", "buying_households", "trips", "units", "value",
        "gained_households", "gained_value", "lost_households", "retained_households",
    ],
    "share_range": ["brand_owner", "share_change", "low", "high", "confidence", "resamples", "seed"],
}


def build_tables(lines, category, household_ids, active):
    """Return the four tables and the outcome of the residual rule."""
    rule = suppress.residual_rule(lines)
    base = suppress.apply_residual_rule(lines, rule)
    tables = {
        "brand_period": _brand_period(base, category),
        "brand_week": _brand_week(base, category),
        "household_period": _household_period(base, active),
        "share_range": share_ranges(base, household_ids),
    }
    return {name: table[COLUMNS[name]] for name, table in tables.items()}, rule


def _with_total(base):
    """The category total first, then each brand owner."""
    yield TOTAL, base
    yield from base.groupby("brand_owner")


def _basics(rows):
    return {
        "value": round(rows["value"].sum(), 2),
        "units": int(rows["units"].sum()),
        "buying_households": rows["household_id"].nunique(),
    }


def _brand_period(base, category):
    blanked = suppress.blanked_measures(base)
    split_owners = suppress.owners_with_type_split(base)
    records = []
    for period in PERIODS:
        everything = base[base["period"] == period]
        for owner, rows in _with_total(everything):
            keys = {"period": period, "category": category, "brand_owner": owner}
            if owner != TOTAL:
                keys["private_label"] = int(owner == "PL")
            record = {**keys, "product_type": "ALL", **_basics(rows), **_sized(rows)}
            record.update(_promotion(rows, owner, blanked))
            if owner != TOTAL:
                record["panel_distribution"] = _distribution(rows, everything)
            records.append(record)
            if owner in split_owners:
                for product_type, part in rows.groupby("product_type"):
                    records.append({**keys, "product_type": product_type, **_basics(part), **_sized(part)})
    table = pd.DataFrame(records, columns=COLUMNS["brand_period"])
    return table.astype({"private_label": "Int64"})


def _sized(rows):
    """Value and ounces of the items with a usable weight."""
    sized = rows[rows["volume"].notna()]
    return {"value_with_size": round(sized["value"].sum(), 2), "volume_with_size": round(sized["volume"].sum(), 4)}


def _promotion(rows, owner, blanked):
    shown = {
        column: round(rows.loc[rows[flag], "value"].sum(), 2)
        for column, flag in MEASURES.items()
        if (owner, column) not in blanked
    }
    if "value_on_deal" in shown:
        shown["regular_value_on_deal"] = round(rows.loc[rows["on_deal"], "regular_value"].sum(), 2)
    return shown


def _distribution(rows, everything):
    """Category spend in the stores where the panel bought the brand, as a % of all category spend."""
    in_brand_stores = everything["store_id"].isin(rows["store_id"].unique())
    return round(100 * everything.loc[in_brand_stores, "value"].sum() / everything["value"].sum(), 10)


def _brand_week(base, category):
    shown = suppress.owners_with_weekly_series(base)
    records = []
    for owner, rows in _with_total(base):
        if owner != TOTAL and owner not in shown:
            continue
        for week, part in rows.groupby("week"):
            households = part["household_id"].nunique()
            records.append({"week": week, "category": category, "brand_owner": owner,
                            "value": round(part["value"].sum(), 2), "buying_households": households})
    return pd.DataFrame(records, columns=COLUMNS["brand_week"])


def _household_period(base, active):
    records = []
    for period in PERIODS:
        for owner, rows in _with_total(base[base["period"] == period]):
            record = {"period": period, "brand_owner": owner, "active_households": active[period],
                      "trips": rows["basket_id"].nunique(), **_basics(rows)}
            if period == 2 and owner != TOTAL:
                record.update(_flows(base[base["brand_owner"] == owner]))
            records.append(record)
    table = pd.DataFrame(records, columns=COLUMNS["household_period"])
    counts = ["gained_households", "lost_households", "retained_households"]
    return table.astype({column: "Int64" for column in counts})


def _flows(rows):
    """Blank all four fields if any flow is small: each can be worked out from the others."""
    flows = suppress.household_flows(rows)
    if min(len(group) for group in flows.values()) < FLOOR:
        return {}
    is_gained = rows["household_id"].isin(flows["gained"])
    record = {f"{name}_households": len(group) for name, group in flows.items()}
    return {**record, "gained_value": round(rows.loc[is_gained, "value"].sum(), 2)}
