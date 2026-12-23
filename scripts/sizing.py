"""Record the brief and size the opportunity in metrics.json, or say why it cannot be sized."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import yaml  # noqa: E402

from bgd.results import load_results, save_results  # noqa: E402
from bgd.sizing import add_sizing  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--brief", type=Path, required=True, help="brief.yaml")
    parser.add_argument("--run", type=Path, required=True, help="folder with metrics.json")
    args = parser.parse_args()

    try:
        brief = yaml.safe_load(args.brief.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise SystemExit(f"cannot read the brief: {error}") from None
    results = add_sizing(load_results(args.run), brief)
    save_results(args.run, results)

    if results["sizing"]["refused"]:
        print(f"sizing refused: {results['sizing']['refused']}")
        return
    for entry in results["metrics"]:
        if entry["metric"].startswith(("sizing_value", "sizing_pct")):
            print(f"{entry['id']} {entry['metric']}: {entry['display']}")


if __name__ == "__main__":
    main()
