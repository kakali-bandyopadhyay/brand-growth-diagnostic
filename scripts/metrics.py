"""Tables -> metrics.json and metrics_long.csv."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from bgd.metrics import calculate, entries, read_tables  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="folder with the aggregated tables")
    parser.add_argument("--out", type=Path, required=True, help="folder for the results")
    args = parser.parse_args()

    tables = read_tables(args.data)
    category = tables["brand_period"]["category"].iloc[0]
    values, flags = calculate(tables)
    listed = entries(values, category, tables["household_period"] is not None)

    args.out.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"metrics": listed, "flags": flags}, indent=1, allow_nan=False)
    (args.out / "metrics.json").write_text(text, encoding="utf-8", newline="\n")
    long = pd.DataFrame(listed)[["category", "period", "brand_owner", "metric", "value"]]
    long.to_csv(args.out / "metrics_long.csv", index=False, encoding="utf-8", lineterminator="\n")
    print(f"{category}: {len(listed)} metrics, {len(flags)} brand owners")


if __name__ == "__main__":
    main()
