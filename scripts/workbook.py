"""Write diagnostic.xlsx from metrics.json."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bgd.results import load_results  # noqa: E402
from bgd.workbook import build_workbook  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="folder with metrics.json")
    run = parser.parse_args().run
    path = run / "diagnostic.xlsx"
    build_workbook(path, load_results(run))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
