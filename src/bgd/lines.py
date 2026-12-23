"""Read the cached purchase lines and add the fields every calculation needs."""
import numpy as np
import pandas as pd

from bgd.source import PERIOD_WEEKS

OUNCES = r"^\s*(\d+(?:\.\d+)?)\s*OZ\s*$"


def load_lines(cache_dir):
    lines = pd.read_parquet(cache_dir / "lines.parquet")
    promo = pd.read_parquet(cache_dir / "promo.parquet")
    keys = ["product_id", "store_id", "week"]
    lines = lines.merge(promo, on=keys, how="left", validate="many_to_one")

    lines["period"] = np.where(lines["week"].isin(PERIOD_WEEKS[1]), 1, 2)
    lines["brand_owner"] = lines["manufacturer_id"].astype(str).where(lines["brand"] != "Private", "PL")
    lines["value"] = lines["sales_value"]
    lines["units"] = lines["quantity"]

    # Discounts are stored as positive numbers, so the regular value adds them back.
    lines["regular_value"] = lines["sales_value"] + lines["retail_disc"] + lines["coupon_match_disc"]
    lines["on_deal"] = lines["retail_disc"] > 0
    # No matching promotion row means the item was not supported.
    lines["on_display"] = lines["display_supported"].eq(True)
    lines["in_mailer"] = lines["mailer_supported"].eq(True)

    ounces = lines["package_size"].astype("string").str.extract(OUNCES, expand=False)
    lines["volume"] = pd.to_numeric(ounces).astype(float) * lines["quantity"]
    return lines


def load_households(cache_dir):
    """All panel households, and the number active in each period."""
    households = pd.read_parquet(cache_dir / "households.parquet")
    ids = sorted(households["household_id"].astype(str))
    active = {period: int(households[f"active_p{period}"].sum()) for period in PERIOD_WEEKS}
    return ids, active
