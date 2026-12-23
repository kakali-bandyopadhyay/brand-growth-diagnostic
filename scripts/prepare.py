"""Cache -> the four aggregated tables, with small cells suppressed and audited."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bgd.source import CACHE, DERIVED, folder_name, refuse_holdout  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--category", required=True)
    category = parser.parse_args().category
    refuse_holdout(category)

    from bgd.lines import load_households, load_lines
    from bgd.suppress import audit_suppression
    from bgd.tables import build_tables

    cache = CACHE / folder_name(category)
    if not cache.exists():
        raise SystemExit(f"no cache for {category}: run scripts/build_cache.py first")
    household_ids, active = load_households(cache)
    tables, rule = build_tables(load_lines(cache), category, household_ids, active)

    leaks = audit_suppression(tables, cache)
    if leaks:
        raise SystemExit("suppression audit failed, nothing written:\n" + "\n".join(leaks))

    folder = DERIVED / folder_name(category)
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(folder / f"{name}.csv", index=False, encoding="utf-8", lineterminator="\n")
    print(f"{category}: residual rule branch {rule['branch']}, "
          f"{len(rule['published'])} published brand owners, {len(rule['moved'])} moved, audit clean")


if __name__ == "__main__":
    main()
