"""Read and write metrics.json, the only file the later steps share."""
import json

from bgd.suppress import TOTAL


def load_results(run):
    path = run / "metrics.json"
    if not path.exists():
        raise SystemExit(f"no metrics.json in {run}: run metrics.py first")
    return json.loads(path.read_text(encoding="utf-8"))


def save_results(run, results):
    text = json.dumps(results, indent=1, allow_nan=False)
    (run / "metrics.json").write_text(text, encoding="utf-8", newline="\n")


def values_of(results):
    """{(period, brand owner, metric): value}"""
    return {(e["period"], e["brand_owner"], e["metric"]): e["value"] for e in results["metrics"]}


def active_households(values, period):
    """Panel households that bought anything. Penetration is defined from it, so this recovers it exactly."""
    period = str(period)
    if (period, TOTAL, "penetration") not in values:
        return None
    return round(100 * values[period, TOTAL, "buying_households"] / values[period, TOTAL, "penetration"])
