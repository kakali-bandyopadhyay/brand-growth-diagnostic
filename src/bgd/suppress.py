"""Small-cell suppression: decide what may be published, then audit what was."""
import pandas as pd

from bgd.lines import load_lines
from bgd.source import PERIOD_WEEKS

FLOOR = 30
PERIODS = list(PERIOD_WEEKS)
WEEKS = [week for weeks in PERIOD_WEEKS.values() for week in weeks]
TOTAL = "CATEGORY_TOTAL"
OTHER = "OTHER_SUPPRESSED"

# published column: the flag that marks the lines behind it
MEASURES = {"value_on_deal": "on_deal", "display_value": "on_display", "mailer_value": "in_mailer"}


def households_by(rows, group, column, wanted):
    """Distinct buying households, one row per group and one column per period or week."""
    counts = rows.groupby([group, column])["household_id"].nunique().unstack(fill_value=0)
    return counts.reindex(columns=wanted, fill_value=0)


def households_each(rows, column, wanted):
    """Distinct buying households across all the rows, for each period or week."""
    return rows.groupby(column)["household_id"].nunique().reindex(wanted, fill_value=0)


def hides_enough(rows, column, wanted):
    """True if a hidden remainder has at least 2 brand owners and passes the floor every time."""
    several_owners = rows["brand_owner"].nunique() >= 2
    return several_owners and bool((households_each(rows, column, wanted) >= FLOOR).all())


# ---- what may be published ---------------------------------------------------

def residual_rule(rows, floor=FLOOR):
    """Decide which brand owners are published and what happens to the rest."""
    fewest = households_by(rows, "brand_owner", "period", PERIODS).min(axis=1)
    published = sorted(fewest[fewest >= floor].index)
    category_value = rows.groupby("period")["value"].sum().reindex(PERIODS)
    moved = []
    while True:
        hidden = rows[~rows["brand_owner"].isin(published)]
        hidden_households = households_each(hidden, "period", PERIODS)
        hidden_value = hidden.groupby("period")["value"].sum().reindex(PERIODS, fill_value=0)
        branch = None
        if hidden["brand_owner"].nunique() >= 2 and (hidden_households >= floor).all():
            branch = 1
        elif (hidden_value < 0.01 * category_value).all():
            branch = 2
        if branch:
            residual = sorted(hidden["brand_owner"].unique())
            return {"branch": branch, "published": published, "residual": residual, "moved": moved}
        if not published:
            raise SystemExit("no brand owner in this category can be published")
        smallest = min(published, key=lambda owner: (fewest[owner], owner))
        published.remove(smallest)
        moved.append(smallest)


def apply_residual_rule(lines, rule):
    """Return the published base: pool the residual (branch 1) or leave it out (branch 2)."""
    hidden = lines["brand_owner"].isin(rule["residual"])
    if rule["branch"] == 2:
        return lines[~hidden].copy()
    return lines.assign(brand_owner=lines["brand_owner"].mask(hidden, OTHER))


def blanked_measures(base):
    """(brand owner, column) pairs to blank in both periods, for deal, display and mailer."""
    blanked = set()
    owners = sorted(base["brand_owner"].unique())
    for column, flag in MEASURES.items():
        flagged = base[base[flag]]
        counts = households_by(flagged, "brand_owner", "period", PERIODS).reindex(owners, fill_value=0)
        hidden = [owner for owner in owners if counts.loc[owner].min() < FLOOR]
        blanked |= {(owner, column) for owner in hidden}
        # The hidden part could otherwise be found as the total minus the other brand owners.
        if hidden and not hides_enough(flagged[flagged["brand_owner"].isin(hidden)], "period", PERIODS):
            blanked.add((TOTAL, column))
    return blanked


def owners_with_type_split(base):
    """Brand owners whose every product type passes the floor in both periods."""
    allowed = []
    for owner, rows in base.groupby("brand_owner"):
        counts = households_by(rows, "product_type", "period", PERIODS)
        every_line_typed = rows["product_type"].notna().all()
        if owner != OTHER and every_line_typed and (counts >= FLOOR).all(axis=None):
            allowed.append(owner)
    return allowed


def owners_with_weekly_series(base):
    """Brand owners whose weekly series can be shown without exposing the ones left out."""
    counts = households_by(base, "brand_owner", "week", WEEKS)
    shown = [owner for owner in counts.index if (counts.loc[owner] >= FLOOR).all()]
    value = base.groupby("brand_owner")["value"].sum()
    while shown:
        hidden = base[~base["brand_owner"].isin(shown)]
        if hidden.empty or hides_enough(hidden, "week", WEEKS):
            break
        shown.remove(min(shown, key=lambda owner: value[owner]))
    return shown


# ---- audit of what was published -----------------------------------------------

def audit_suppression(tables, cache_dir):
    """Recalculate every published cell and remainder from the cache. Empty list = clean."""
    lines = load_lines(cache_dir)
    brand = tables["brand_period"]
    owners = set(brand["brand_owner"]) - {TOTAL}
    known = lines["brand_owner"].isin(owners)
    if OTHER in owners:
        base = lines.assign(brand_owner=lines["brand_owner"].where(known, OTHER))
    else:
        base = lines[known]
    return (
        _audit_brand_cells(brand, base)
        + _audit_base(brand)
        + _audit_measures(brand, base)
        + _audit_types(brand, base)
        + _audit_weeks(tables["brand_week"], base)
        + _audit_flows(tables["household_period"], base)
    )


def _thin(rows):
    """True if these lines exist but cover too few households or a single brand owner."""
    if rows.empty:
        return False
    return rows["household_id"].nunique() < FLOOR or rows["brand_owner"].nunique() < 2


def _audit_brand_cells(brand, base):
    leaks = []
    for row in brand.itertuples():
        cell = base[base["period"] == row.period]
        if row.brand_owner != TOTAL:
            cell = cell[cell["brand_owner"] == row.brand_owner]
        if row.product_type != "ALL":
            cell = cell[cell["product_type"] == row.product_type]
        if cell["household_id"].nunique() < FLOOR:
            leaks.append(f"brand_period: {row.brand_owner} {row.product_type} period {row.period} is under the floor")
    return leaks


def _audit_base(brand):
    """The category total must be exactly the published brand owners, with nothing left over."""
    leaks = []
    every_type = brand[brand["product_type"] == "ALL"]
    for period, rows in every_type.groupby("period"):
        is_total = rows["brand_owner"] == TOTAL
        left_over = rows.loc[is_total, "value"].sum() - rows.loc[~is_total, "value"].sum()
        if abs(left_over) > 0.005:
            leaks.append(f"brand_period: category value in period {period} exposes an unpublished remainder")
    return leaks


def _audit_measures(brand, base):
    leaks = []
    every_type = brand[brand["product_type"] == "ALL"]
    related = {**MEASURES, "regular_value_on_deal": "on_deal"}
    for column, flag in related.items():
        for period in PERIODS:
            shown = set(every_type.loc[(every_type["period"] == period) & every_type[column].notna(), "brand_owner"])
            lines = base[(base["period"] == period) & base[flag]]
            households = lines.groupby("brand_owner")["household_id"].nunique()
            for owner in sorted(shown - {TOTAL}):
                if households.get(owner, 0) < FLOOR:
                    leaks.append(f"{column}: {owner} period {period} is under the floor")
            if TOTAL in shown and _thin(lines[~lines["brand_owner"].isin(shown)]):
                leaks.append(f"{column}: period {period} total exposes a hidden brand owner")
    return leaks


def _audit_types(brand, base):
    leaks = []
    typed = brand[brand["product_type"] != "ALL"]
    if (typed["brand_owner"] == TOTAL).any():
        leaks.append("brand_period: category totals by product type are published")
    for (owner, period), rows in typed.groupby(["brand_owner", "period"]):
        mine = base[(base["brand_owner"] == owner) & (base["period"] == period)]
        if not mine["product_type"].isin(rows["product_type"]).all():
            leaks.append(f"brand_period: {owner} period {period} split leaves out a product type")
    return leaks


def _audit_weeks(weekly, base):
    leaks = []
    for week, rows in weekly.groupby("week"):
        shown = set(rows["brand_owner"])
        lines = base[base["week"] == week]
        households = lines.groupby("brand_owner")["household_id"].nunique()
        for owner in sorted(shown - {TOTAL}):
            if households.get(owner, 0) < FLOOR:
                leaks.append(f"brand_week: {owner} week {week} is under the floor")
        if TOTAL in shown and lines["household_id"].nunique() < FLOOR:
            leaks.append(f"brand_week: category week {week} is under the floor")
        if TOTAL in shown and _thin(lines[~lines["brand_owner"].isin(shown)]):
            leaks.append(f"brand_week: week {week} total exposes hidden brand owners")
    return leaks


def _audit_flows(household, base):
    leaks = []
    columns = ["gained_households", "lost_households", "retained_households", "gained_value"]
    for row in household[household["brand_owner"] != TOTAL].itertuples():
        if all(pd.isna(getattr(row, column)) for column in columns):
            continue
        flows = household_flows(base[base["brand_owner"] == row.brand_owner])
        if min(len(group) for group in flows.values()) < FLOOR:
            leaks.append(f"household_period: {row.brand_owner} shows a flow under the floor")
    return leaks


def household_flows(rows):
    """Households that started, stopped or kept buying one brand owner."""
    before, after = (set(rows.loc[rows["period"] == period, "household_id"]) for period in PERIODS)
    return {"gained": after - before, "lost": before - after, "retained": before & after}
