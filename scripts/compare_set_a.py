"""Compare our metrics with a second, separately written calculation. Exit code 1 if anything differs.

Figures found only in the second file are named but never printed: they may be suppressed on purpose.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from bgd.sizing import size_gap  # noqa: E402
from bgd.suppress import FLOOR  # noqa: E402

KEYS = ["category", "period", "brand_owner", "metric"]
TOLERANCE = 0.01
TOLERANCES = {"share_low": 0.3, "share_high": 0.3, "price_per_pack_size": 0.0001}
FLOWS = ["gained_households", "lost_households", "retained_households"]
SIZING_COLUMNS = {
    "extra_households": "extra_households", "value": "sizing_value", "pct_of_period2_value": "sizing_pct",
}


def read_long(paths):
    parts = [pd.read_csv(path, encoding="utf-8", dtype={"brand_owner": str, "period": str}) for path in paths]
    table = pd.concat(parts, ignore_index=True)
    if table.duplicated(KEYS).any():
        raise SystemExit("the same metric appears twice in one side of the comparison")
    return table.set_index(KEYS)["value"].dropna()


def compare_metrics(first, second):
    """Return (problems, number matched, names only in the second)."""
    second = second[second.index.get_level_values("category").isin(set(first.index.get_level_values("category")))]
    problems = [f"no second calculation: {' '.join(key)}" for key in first.index.difference(second.index)]
    both = first.index.intersection(second.index)
    for key in both:
        gap = abs(first[key] - second[key])
        if not gap <= TOLERANCES.get(key[3], TOLERANCE):
            problems.append(f"{' '.join(key)}: {first[key]:.6f} and {second[key]:.6f}, gap {gap:.6f}")
    extra = [" ".join(key) for key in second.index.difference(first.index)]
    return problems, len(both), extra


def compare_sizing(first, rows, second=None):
    """Work out every sizing row again from our metrics. Return (problems, number of rows, rows hidden on purpose).

    We hide all of a brand owner's household flows if any one is small, so we refuse sizing where the second
    calculation, which hides nothing, does not. That is accepted only if the second calculation shows a small flow
    and our formula gives its figures once its flows are put back.
    """
    problems, hidden = [], 0
    rows = rows[rows["category"].isin(set(first.index.get_level_values("category")))]
    for row in rows.itertuples():
        values = first[row.category].to_dict()
        figures, reason = size_gap(values, row.brand_owner, row.benchmark_type, row.benchmark_id)
        if reason is not None and pd.isna(row.refused) and second is not None:
            restored = _restore_flows(values, second[row.category].to_dict(), row.brand_owner)
            if restored:
                figures, reason = size_gap(restored, row.brand_owner, row.benchmark_type, row.benchmark_id)
                hidden += 1
        name = f"{row.category} {row.brand_owner} {row.benchmark_type} {row.benchmark_id} {row.closure}"
        if (reason is not None) != pd.notna(row.refused):
            problems.append(f"sizing {name}: only one side refused")
        elif reason is None:
            for column, metric in SIZING_COLUMNS.items():
                ours, theirs = figures[f"{metric}_{100 * row.closure:.0f}"], getattr(row, column)
                if not abs(ours - theirs) <= TOLERANCE:
                    problems.append(f"sizing {name} {column}: {ours:.6f} and {theirs:.6f}")
    return problems, len(rows), hidden


def _restore_flows(ours, theirs, owner):
    """Our metrics with the second calculation's flows, or None unless we hid them because one is small."""
    keys = [("change", owner, name) for name in FLOWS]
    if any(key in ours for key in keys) or not any(theirs[key] < FLOOR for key in keys):
        return None
    return {**ours, **{key: theirs[key] for key in [*keys, ("change", owner, "gained_value")]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--first", type=Path, nargs="+", required=True, help="our metrics_long.csv files")
    parser.add_argument("--second", type=Path, nargs="+", required=True, help="the second calculation, same columns")
    parser.add_argument("--sizing", type=Path, help="the second calculation of sizing, all combinations")
    args = parser.parse_args()

    first = read_long(args.first)
    second = read_long(args.second)
    problems, matched, extra = compare_metrics(first, second)
    print(f"metrics compared: {matched}")
    print(f"only in the second calculation: {len(extra)}")
    for name in extra:
        print(f"  {name}")
    if args.sizing:
        rows = pd.read_csv(args.sizing, encoding="utf-8", dtype={"brand_owner": str, "benchmark_id": str})
        more, count, hidden = compare_sizing(first, rows, second)
        problems += more
        print(f"sizing rows compared: {count}, of which we refuse {hidden} because a household flow is under {FLOOR}")
    if problems:
        raise SystemExit("\n".join(["differences:", *problems]))
    print("no differences")


if __name__ == "__main__":
    main()
