"""Check a folder of aggregated tables. Exit code 1 means stop."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bgd.metrics import read_tables  # noqa: E402
from bgd.validate import check_tables  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="folder with the aggregated tables")
    errors, notes = check_tables(read_tables(parser.parse_args().data))
    for note in notes:
        print(f"note: {note}")
    if errors:
        raise SystemExit("\n".join(f"error: {error}" for error in errors))
    print("tables are valid")


if __name__ == "__main__":
    main()
