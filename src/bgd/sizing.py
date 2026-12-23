"""What closing part of a penetration gap could be worth, or why it cannot be sized."""
import re

from bgd.results import active_households, values_of
from bgd.suppress import FLOOR

CLOSURES = (0.25, 0.50, 0.75)
LABEL = "illustrative, panel-level scenario"
CAVEATS = {
    "self_history": "ignores seasonal differences between the two periods",
    "peer": "ignores differences in product type between the two brand owners",
}
BRIEF_FIELDS = ["category", "focus_brand_owner", "period_1", "period_2", "data_source", "question"]
BENCHMARK_FIELDS = ["type", "benchmark_id", "rationale", "gap_closure"]
SCENARIO = "scenario"   # the "period" of every sizing entry


# ---- the brief -----------------------------------------------------------------

def read_brief(raw, results):
    """Check the brief against the results. Anything wrong here is an input error, not a refusal."""
    if not isinstance(raw, dict):
        raise SystemExit("brief.yaml: expected named fields")
    missing = [name for name in BRIEF_FIELDS if not str(raw.get(name) or "").strip()]
    if missing:
        raise SystemExit(f"brief.yaml: missing {', '.join(missing)}")
    brief = {name: str(raw[name]).strip() for name in BRIEF_FIELDS}
    category = results["metrics"][0]["category"]
    if brief["category"] != category:
        raise SystemExit(f"brief.yaml: category is {brief['category']}, but the results are for {category}")
    if brief["focus_brand_owner"] not in results["flags"]:
        raise SystemExit(f"brief.yaml: no published figures for brand owner {brief['focus_brand_owner']}")
    first, last = week_range(brief["period_1"])[1], week_range(brief["period_2"])[0]
    if first >= last:
        raise SystemExit("brief.yaml: period_1 must end before period_2 starts")
    return brief


def week_range(text):
    match = re.fullmatch(r"weeks (\d+)\s*(?:-|–|to)\s*(\d+)", text.strip(), re.IGNORECASE)
    if not match or int(match[1]) > int(match[2]):
        raise SystemExit(f"brief.yaml: write each period as 'weeks 2-26', not '{text}'")
    return int(match[1]), int(match[2])


def weeks_in(text):
    first, last = week_range(text)
    return last - first + 1


# ---- the calculation -------------------------------------------------------------

def size_gap(values, focus, kind, benchmark_id):
    """Return (figures, None) or (None, reason)."""
    benchmark_period = "1" if kind == "self_history" else "2"
    if ("2", focus, "penetration") not in values:
        return None, "no household table, so there is no penetration to compare"
    benchmark = values.get((benchmark_period, benchmark_id, "penetration"))
    if benchmark is None or values[benchmark_period, benchmark_id, "buying_households"] < FLOOR:
        return None, f"benchmark {benchmark_id} is not published: it may have fewer than {FLOOR} buying households"
    gained = values.get(("change", focus, "gained_households"))
    if gained is None or gained < FLOOR:
        return None, f"fewer than {FLOOR} gained households, or the figure is suppressed"
    gap = benchmark - values["2", focus, "penetration"]
    if gap <= 0:
        return None, "the benchmark's penetration is not above the brand owner's period 2 penetration"

    spend = values["change", focus, "gained_value"] / gained
    figures = {"penetration_gap": gap, "spend_per_gained_household": spend}
    for closure in CLOSURES:
        households = gap / 100 * closure * active_households(values, 2)
        worth = households * spend
        name = f"{closure:.0%}".rstrip("%")
        figures[f"extra_households_{name}"] = households
        figures[f"sizing_value_{name}"] = worth
        figures[f"sizing_pct_{name}"] = 100 * worth / values["2", focus, "value"]
    return figures, None


def refusal_before_sizing(brief, benchmark, flags):
    """Reasons that do not depend on the size of the gap."""
    if not isinstance(benchmark, dict):
        return "the brief has no benchmark block"
    missing = [name for name in BENCHMARK_FIELDS if not benchmark.get(name)]
    if missing:
        return f"the benchmark block is incomplete: {', '.join(missing)}"
    kind, benchmark_id, focus = benchmark["type"], str(benchmark["benchmark_id"]), brief["focus_brand_owner"]
    if kind not in CAVEATS:
        return "benchmark type must be self_history or peer"
    if kind == "self_history" and benchmark_id != focus:
        return "a self_history benchmark must be the focus brand owner itself"
    if kind == "peer" and benchmark_id == focus:
        return "a peer benchmark must be another brand owner"
    if kind == "peer" and benchmark_id not in flags:
        return f"benchmark {benchmark_id} is not a published brand owner in this category"
    if kind == "self_history" and weeks_in(brief["period_1"]) != weeks_in(brief["period_2"]):
        return "a self_history benchmark needs two periods of equal length"
    if benchmark["gap_closure"] != list(CLOSURES):
        return "gap_closure must be 0.25, 0.50 and 0.75"
    if flags[focus]["no_clear_change"] is None:
        return "there is no range for the share change, so it cannot be called clear"
    if flags[focus]["no_clear_change"]:
        return "the share change is not clear: its range includes zero"
    return None


def add_sizing(results, raw_brief):
    """Record the brief, then add the sizing entries or the reason for refusing. Safe to run again."""
    brief = read_brief(raw_brief, results)
    benchmark = raw_brief.get("benchmark")
    focus = brief["focus_brand_owner"]
    kept = [entry for entry in results["metrics"] if entry["period"] != SCENARIO]
    results = {**results, "metrics": kept, "brief": brief}

    figures, reason = None, refusal_before_sizing(brief, benchmark, results["flags"])
    if reason is None:
        figures, reason = size_gap(values_of(results), focus, benchmark["type"], str(benchmark["benchmark_id"]))
    if reason is not None:
        return {**results, "sizing": {"refused": reason}}

    kind, benchmark_id = benchmark["type"], str(benchmark["benchmark_id"])
    results["sizing"] = {
        "refused": None, "label": LABEL, "type": kind, "benchmark_id": benchmark_id,
        "rationale": str(benchmark["rationale"]).strip(), "gap_closure": list(CLOSURES), "caveat": CAVEATS[kind],
    }
    results["metrics"] = kept + _entries(figures, kept, brief, kind, benchmark_id)
    return results


# ---- how each number is presented --------------------------------------------------

def _entries(figures, kept, brief, kind, benchmark_id):
    last = max(int(entry["id"][1:]) for entry in kept)
    focus = brief["focus_brand_owner"]
    period = "1" if kind == "self_history" else "2"
    result = []
    for number, (name, value) in enumerate(figures.items(), start=last + 1):
        unit, shown, formula = _present(name, value)
        rows = f"brand_owner={focus}; period=2"
        if name != "spend_per_gained_household":
            rows += f" | brand_owner={benchmark_id}; period={period}"
        result.append({
            "id": f"M{number:04d}", "category": brief["category"], "brand_owner": focus, "period": SCENARIO,
            "metric": name, "value": value, "unit": unit, "display": shown, "formula": formula,
            "source_table": "household_period.csv", "source_rows": rows,
        })
    return result


def _present(name, value):
    if name == "penetration_gap":
        return "percentage points", f"{value:+.1f} pts", "benchmark penetration - period 2 penetration"
    if name == "spend_per_gained_household":
        return "panel dollars", f"${value:.2f}", "gained value / gained households"
    closure = name.rsplit("_", 1)[1]
    if name.startswith("extra_households"):
        return "households", f"{value:,.0f}", f"penetration gap * {closure}% * period 2 active households"
    if name.startswith("sizing_value"):
        return "panel dollars", f"${value:,.0f}", f"extra_households_{closure} * spend per gained household"
    return "%", f"{value:.1f}%", f"100 * sizing_value_{closure} / period 2 value"
