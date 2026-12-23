"""Slow step, run once per category: keep only the lines that category needs."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
import pyreadr  # noqa: E402

from bgd.source import CACHE, PERIOD_WEEKS, RAW, folder_name, refuse_holdout  # noqa: E402

KEYS = ["product_id", "store_id", "week"]


def read_source(name):
    return next(iter(pyreadr.read_r(str(RAW / name)).values()))


def text_ids(table):
    """IDs are text and weeks are integers, so joins cannot fail on type."""
    for column in table.columns:
        if column.endswith("_id"):
            table[column] = table[column].astype("string")
    if "week" in table.columns:
        table["week"] = table["week"].astype("int64")
    return table


def household_table(transactions):
    """Active = any purchase line in the period, in any category, before any filter."""
    households = pd.DataFrame({"household_id": sorted(transactions["household_id"].unique())})
    for period, weeks in PERIOD_WEEKS.items():
        active = transactions.loc[transactions["week"].isin(weeks), "household_id"].unique()
        households[f"active_p{period}"] = households["household_id"].isin(active)
    return households


def category_lines(transactions, products):
    in_periods = transactions["week"].isin([week for weeks in PERIOD_WEEKS.values() for week in weeks])
    valid = (transactions["quantity"] > 0) & (transactions["sales_value"] > 0)
    return transactions[in_periods & valid].merge(products, on="product_id", how="inner", validate="many_to_one")


def promotion_table(product_ids):
    """One row per product, store and week: supported if any duplicate row is."""
    promotions = read_source("promotions.rds")
    promotions = text_ids(promotions[promotions["product_id"].isin(product_ids)].copy())
    promotions["display_supported"] = promotions["display_location"].astype(str) != "0"
    promotions["mailer_supported"] = promotions["mailer_location"].astype(str) != "0"
    return promotions.groupby(KEYS, as_index=False)[["display_supported", "mailer_supported"]].any()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", required=True)
    category = parser.parse_args().category
    refuse_holdout(category)

    products = text_ids(read_source("products.rda"))
    products = products[products["product_category"] == category]
    if products.empty:
        raise SystemExit(f"no products in category: {category}")
    transactions = text_ids(read_source("transactions.rds"))
    tables = {
        "households": household_table(transactions),
        "lines": category_lines(transactions, products),
        "promo": promotion_table(set(products["product_id"])),
    }
    folder = CACHE / folder_name(category)
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_parquet(folder / f"{name}.parquet", index=False)
        print(f"{name}: {len(table):,} rows")


if __name__ == "__main__":
    main()
