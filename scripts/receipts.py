"""Ten on-deal cereal lines for checking the price formula by hand. Kept out of git."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from bgd.lines import load_lines  # noqa: E402
from bgd.source import CACHE, ROOT  # noqa: E402


def main():
    lines = load_lines(CACHE / "cold_cereal")
    on_deal = lines[lines["on_deal"]]
    # Coupon-match lines first, so every part of the formula is seen at least once.
    with_coupon = on_deal[on_deal["coupon_match_disc"] > 0].head(3)
    several_units = on_deal[(on_deal["coupon_match_disc"] == 0) & (on_deal["quantity"] > 1)].head(4)
    single_unit = on_deal[(on_deal["coupon_match_disc"] == 0) & (on_deal["quantity"] == 1)].head(3)
    text = []
    chosen = pd.concat([with_coupon, several_units, single_unit])
    for number, row in enumerate(chosen.itertuples(), 1):
        text.append(
            f"{number:>2}. paid {row.sales_value:.2f} + retail discount {row.retail_disc:.2f} "
            f"+ coupon match {row.coupon_match_disc:.2f} = regular {row.regular_value:.2f} | "
            f"units {row.quantity:.0f} | price paid per unit {row.sales_value / row.quantity:.4f} | "
            f"regular price per unit {row.regular_value / row.quantity:.4f}"
        )
    path = ROOT / "logs" / "receipts.txt"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
