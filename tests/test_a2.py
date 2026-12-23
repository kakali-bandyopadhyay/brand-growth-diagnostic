"""Sizing, memo checker, workbook and comparison, on made-up data. These run everywhere, including CI."""
import copy
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import openpyxl
import pandas as pd
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from bgd.metrics import calculate, entries  # noqa: E402
from bgd.sizing import add_sizing, size_gap  # noqa: E402
from bgd.trace import check_memo  # noqa: E402
from bgd.workbook import build_workbook  # noqa: E402
from compare_set_a import compare_metrics, compare_sizing  # noqa: E402

PHRASES = yaml.safe_load((ROOT / "references" / "blocked_phrases.yaml").read_text(encoding="utf-8"))
SOURCE = "Made-up household panel"

# owner: (buying households, trips, units, value) in period 1 and period 2, then gained, value, lost, retained
PANEL = {
    "A": ((320, 800, 1000, 2000.0), (300, 600, 720, 1600.0), (100, 400.0, 120, 200)),
    "B": ((300, 600, 900, 1800.0), (400, 900, 1300, 2700.0), (200, 700.0, 100, 200)),
}
CATEGORY = ((600, 1400, 1900, 3800.0), (620, 1500, 2020, 4300.0), (None, None, None, None))


def make_tables(sizes=1.0):
    brand, household = [], []
    for owner, (*periods, flow) in {"CATEGORY_TOTAL": CATEGORY, **PANEL}.items():
        for period, (buyers, trips, units, value) in enumerate(periods, start=1):
            brand.append({
                "period": period, "category": "MADE UP", "product_type": "ALL", "brand_owner": owner,
                "private_label": False, "value": value, "units": units, "buying_households": buyers,
                "value_on_deal": value / 2, "regular_value_on_deal": value * 0.7, "display_value": value / 5,
                "mailer_value": value / 4, "value_with_size": value * sizes, "volume_with_size": units * 10.0,
                "panel_distribution": 98.0,
            })
            gained, gained_value, lost, retained = flow if period == 2 else (None,) * 4
            household.append({
                "period": period, "brand_owner": owner, "active_households": 800 if period == 1 else 1000,
                "buying_households": buyers,
                "trips": trips, "units": units, "value": value, "gained_households": gained,
                "gained_value": gained_value, "lost_households": lost, "retained_households": retained,
            })
    ranges = pd.DataFrame([("A", -15.4, -20.0, -10.0), ("B", 15.4, 10.0, 20.0)],
                          columns=["brand_owner", "share_change", "low", "high"])
    return {"brand_period": pd.DataFrame(brand), "household_period": pd.DataFrame(household), "share_range": ranges}


def make_results(tables=None):
    tables = tables or make_tables()
    values, flags = calculate(tables)
    return {"metrics": entries(values, "MADE UP", tables["household_period"] is not None), "flags": flags}


def make_brief(focus="A", kind="self_history", benchmark="A", **changes):
    block = {"type": kind, "benchmark_id": benchmark, "rationale": "Reached before.", "gap_closure": [0.25, 0.5, 0.75]}
    return {"category": "MADE UP", "focus_brand_owner": focus, "period_1": "weeks 2-26", "period_2": "weeks 28-52",
            "data_source": SOURCE, "question": "Why?", "benchmark": {**block, **changes}}


def found(results, period, owner, metric):
    return next(e for e in results["metrics"] if (e["period"], e["brand_owner"], e["metric"]) == (period, owner, metric))


@pytest.fixture
def sized():
    return add_sizing(make_results(), make_brief())


# ---- sizing ------------------------------------------------------------------------

def test_sizing_by_hand(sized):
    # Gap 320/800 - 300/1000 = 10 points of 1,000 households. Gained households spent 400 / 100 = $4 each.
    for closure, households, worth in ((25, 25, 100), (50, 50, 200), (75, 75, 300)):
        assert found(sized, "scenario", "A", f"extra_households_{closure}")["value"] == pytest.approx(households)
        assert found(sized, "scenario", "A", f"sizing_value_{closure}")["value"] == pytest.approx(worth)
        assert found(sized, "scenario", "A", f"sizing_pct_{closure}")["value"] == pytest.approx(100 * worth / 1600)


def test_peer_uses_the_same_period(sized):
    peer = add_sizing(make_results(), make_brief(kind="peer", benchmark="B"))
    assert found(peer, "scenario", "A", "penetration_gap")["value"] == pytest.approx(40 - 30)
    assert "product type" in peer["sizing"]["caveat"]


def test_sizing_twice_gives_the_same_file(sized):
    assert add_sizing(copy.deepcopy(sized), make_brief()) == sized
    ids = [e["id"] for e in sized["metrics"]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("brief,reason", [
    ({**make_brief(), "benchmark": None}, "no benchmark block"),
    (make_brief(rationale=""), "incomplete: rationale"),
    (make_brief(kind="best_in_class"), "must be self_history or peer"),
    (make_brief(benchmark="B"), "must be the focus brand owner itself"),
    (make_brief(kind="peer"), "must be another brand owner"),
    (make_brief(kind="peer", benchmark="Z"), "not a published brand owner"),
    (make_brief(gap_closure=[0.5, 1.0]), "gap_closure must be"),
    ({**make_brief(), "period_1": "weeks 2-20"}, "equal length"),
    (make_brief(focus="B", benchmark="B"), "not above"),
])
def test_sizing_refuses(brief, reason):
    results = add_sizing(make_results(), brief)
    assert reason in results["sizing"]["refused"]
    assert not [e for e in results["metrics"] if e["period"] == "scenario"]


@pytest.mark.parametrize("table,change,reason", [
    ("household_period", lambda t: t.assign(gained_households=t["gained_households"].where(t["brand_owner"] != "A")),
     "fewer than 30 gained"),
    ("household_period", lambda t: t.assign(gained_households=29.0), "fewer than 30 gained"),
    ("share_range", lambda t: t.assign(low=-20.0, high=20.0), "not clear"),
    ("share_range", lambda t: None, "no range"),
])
def test_sizing_refuses_weak_data(table, change, reason):
    tables = make_tables()
    tables[table] = change(tables[table])
    assert reason in add_sizing(make_results(tables), make_brief())["sizing"]["refused"]


def test_sizing_refuses_without_household_table():
    results = make_results({**make_tables(), "household_period": None})
    assert "no household table" in add_sizing(results, make_brief())["sizing"]["refused"]


def test_refusal_removes_earlier_sizing(sized):
    again = add_sizing(sized, {**make_brief(), "benchmark": None})
    assert not [e for e in again["metrics"] if e["period"] == "scenario"]


@pytest.mark.parametrize("change,message", [
    ({"category": "OTHER"}, "category is OTHER"), ({"focus_brand_owner": "Z"}, "no published figures"),
    ({"question": ""}, "missing question"), ({"period_1": "spring"}, "write each period as"),
    ({"period_1": "weeks 30-54"}, "must end before"),
])
def test_wrong_brief_stops(change, message):
    with pytest.raises(SystemExit, match=message):
        add_sizing(make_results(), {**make_brief(), **change})


# ---- memo checker --------------------------------------------------------------------

def make_memo(results):
    def cite(period, metric):
        entry = found(results, period, "A", metric)
        return f"{entry['display']} [{entry['id']}]"

    rows = "\n".join(f"| {c}% | {cite('scenario', f'sizing_pct_{c}')} | {cite('scenario', f'sizing_value_{c}')} |"
                     for c in (25, 50, 75))
    return f"""# Brand owner A lost share

**Scope:** Brand owner A, weeks 2-26 compared with weeks 28-52

## Answer

Share fell from {cite('1', 'share')} to **{cite('2', 'share')}**. The lead driver is penetration.

## 1. Fewer panel households bought it

Penetration was {cite('2', 'penetration')} in period 2, over a 25-week period.

## What it could be worth

*Illustrative, panel-level scenario*

| Share of the gap closed | % of period 2 panel sales | Panel sales |
|---|---:|---:|
{rows}

Closing 50% of the gap is one scenario.

## Recommendation and next test

1. Test an offer for eight weeks.

## How sure we are

The 95% range runs from {cite('change', 'share_low')} to {cite('change', 'share_high')}.

## Data and limits

Source: {SOURCE}. The data shows association and cannot show cause.

Needs analyst review before use.
"""


def failed(memo, results):
    report = check_memo(memo, results, PHRASES)
    rules = {check["rule"] for check in report["checks"] if not check["passed"]}
    assert report["passed"] == (not rules)
    return rules


def test_good_memo_passes(sized):
    report = check_memo(make_memo(sized), sized, PHRASES)
    assert report["passed"], report


def test_windows_line_endings_pass(sized):
    assert failed(make_memo(sized).replace("\n", "\r\n"), sized) == set()


@pytest.mark.parametrize("old,new", [
    ("Share fell from", "Share fell 9.9 pts from"),                  # no ID
    ("# Brand owner A lost share", "# Brand owner A lost 15 points"),  # headings are checked
    ("% [M", "0% [M"),                                              # does not match the display text
    ("Share fell from ", "Share fell from 1"),                       # digits stuck to the front
    ("Share fell from ", "Share fell from -"),                       # sign stuck to the front
    ("% [M", "% or so [M"),                                         # the ID must follow its number
    ("Share fell from", "Share lost ½ from"),
    ("Share fell from", "Share halved from"),                        # a sum in words
    ("Brand owner A, weeks", "Brand owner 777, weeks"),               # not a published brand owner
    ("over a 25-week period", "over weeks 3-9"),                     # not a period in the brief
    ("eight weeks", "8 weeks"),
    ("**. The lead", "** [M9999]. The lead"),                        # unknown ID
])
def test_untraced_number_fails(sized, old, new):
    memo = make_memo(sized)
    assert old in memo
    assert "G1" in failed(memo.replace(old, new, 1), sized)


def test_removing_an_id_fails(sized):
    assert "G1" in failed(re.sub(r" \[M\d+\]", "", make_memo(sized), count=1), sized)


@pytest.mark.parametrize("sentence,rule", [
    ("The deal cut\ncaused the loss.", "G2"), ("It was **driven by** price.", "G2"),
    ("The brand was delisted.", "G14"), ("It cut prices.", "G15"), ("From Nielsen.", "G13"),
    ("Profit would rise.", "G7"), ("The return on investment is high.", "G7"),
])
def test_blocked_wording_fails(sized, sentence, rule):
    memo = make_memo(sized).replace("The lead driver is penetration.", f"The lead driver is penetration. {sentence}")
    assert failed(memo, sized) == {rule}


@pytest.mark.parametrize("sentence", [
    "This is not proof of cause.", "We cannot show whether one led to the other.", "There is no profit view.",
    "Because the panel is small, treat this with care.",
])
def test_honest_caveats_pass(sized, sentence):
    memo = make_memo(sized).replace("The lead driver is penetration.", f"The lead driver is penetration. {sentence}")
    assert failed(memo, sized) == set()


@pytest.mark.parametrize("old,rule", [
    ("Needs analyst review before use.", "G10"), (f"Source: {SOURCE}.", "G10"), ("## How sure we are", "G10"),
    ("weeks 2-26 compared with ", "G10"), ("*Illustrative, panel-level scenario*", "G16"),
])
def test_missing_frame_fails(sized, old, rule):
    assert failed(make_memo(sized).replace(old, "", 1), sized) == {rule}


def test_dropping_a_scenario_fails(sized):
    lines = [line for line in make_memo(sized).split("\n") if not line.startswith("| 75%")]
    assert failed("\n".join(lines), sized) == {"G16"}


def test_refused_sizing_must_be_said(sized):
    refused = add_sizing(make_results(), {**make_brief(), "benchmark": None})
    memo = re.sub(r"(## What it could be worth\n).*?(?=## Rec)", r"\1\n{}\n\n", make_memo(sized), flags=re.DOTALL)
    assert failed(memo.format(""), refused) == {"G4"}
    assert failed(memo.format("No sizing: the brief has no benchmark."), refused) == set()


def test_no_clear_change_means_no_driver(sized):
    tables = make_tables()
    tables["share_range"] = tables["share_range"].assign(low=-20.0, high=20.0)
    results = add_sizing(make_results(tables), make_brief())
    memo = make_memo(sized)
    assert "G3" in failed(memo, results)
    good = memo.replace("The lead driver is penetration.", "There is no clear change, so no lead driver is named.")
    assert "G3" not in failed(good, results)
    honest = good.replace("no lead driver is named", "we do not name a main driver")
    assert "G3" not in failed(honest, results)
    assert "G3" not in failed(good.replace("so no lead driver is named", "and no single driver stands out"), results)
    for claim in ("The biggest contributor was penetration.", "The main driver is price.", "**Our call is** fewer trips.",
                  "My one call is price.", "The one driver to work with is trips.", "The most likely reason is price."):
        assert "G3" in failed(good.replace("so no lead driver is named.", f"but look closer. {claim}"), results)


def test_price_wording_when_sizes_are_missing():
    results = add_sizing(make_results(make_tables(sizes=0.8)), make_brief())
    price = found(results, "2", "A", "price_per_unit")
    memo = make_memo(results)
    add = "The lead driver is penetration."
    with_price = memo.replace(add, f"{add} Average price was {price['display']} [{price['id']}].")
    assert failed(with_price, results) == {"G15"}
    assert failed(with_price.replace("## 1.", "Price and mix cannot be separated here.\n\n## 1."), results) == set()
    assert failed(memo.replace(add, f"{add} Price per ounce fell."), results) == {"G8"}


def test_long_memo_is_noted_not_failed(sized):
    memo = make_memo(sized).replace("The lead driver is", "word " * 700 + "The lead driver is")
    report = check_memo(memo, sized, PHRASES)
    assert report["passed"] and report["notes"]


# ---- the scripts, end to end -----------------------------------------------------------

def script(name, *args):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / name), *map(str, args)], capture_output=True,
                          text=True, encoding="utf-8")


def test_scripts_run_in_order(tmp_path):
    (tmp_path / "metrics.json").write_text(json.dumps(make_results()), encoding="utf-8")
    (tmp_path / "memo.md").write_text("# Draft\n", encoding="utf-8")
    assert "run sizing.py first" in script("trace.py", "--run", tmp_path).stderr
    assert script("workbook.py", "--run", tmp_path).returncode != 0

    (tmp_path / "brief.yaml").write_text(yaml.safe_dump(make_brief()), encoding="utf-8")
    done = script("sizing.py", "--brief", tmp_path / "brief.yaml", "--run", tmp_path)
    assert done.returncode == 0, done.stderr
    memo = make_memo(json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8")))
    (tmp_path / "memo.md").write_text(memo, encoding="utf-8")
    assert script("trace.py", "--run", tmp_path).returncode == 0
    assert json.loads((tmp_path / "checks.json").read_text(encoding="utf-8"))["passed"] is True

    (tmp_path / "memo.md").write_text(memo + "\nSales were 12% higher.\n", encoding="utf-8")
    assert script("trace.py", "--run", tmp_path).returncode == 1
    assert json.loads((tmp_path / "checks.json").read_text(encoding="utf-8"))["passed"] is False
    assert script("workbook.py", "--run", tmp_path).returncode == 0
    assert (tmp_path / "diagnostic.xlsx").exists()


# ---- workbook ----------------------------------------------------------------------------

def open_book(tmp_path, results, **options):
    path = tmp_path / "diagnostic.xlsx"
    build_workbook(path, results)
    return openpyxl.load_workbook(path, **options)


def test_every_cell_is_calibri_and_headers_are_readable(tmp_path, sized):
    headers = 0
    for page in open_book(tmp_path, sized):
        for cell in (cell for row in page.iter_rows() for cell in row):
            assert cell.font.name == "Calibri", f"{page.title} {cell.coordinate}"
            if cell.fill.fgColor.rgb == "FF1F3864":
                headers += 1
                assert cell.font.color.rgb == "FFFFFFFF", f"{page.title} {cell.coordinate}"
    assert headers > 20


def work_out(book, page, address, seen=None):
    """A very small formula reader: enough for + - * / LN SUM ROUND and references to other sheets."""
    value = book[page][address].value
    if not (isinstance(value, str) and value.startswith("=")):
        return value
    text = value[1:]
    text = re.sub(r"SUM\(([A-Z]+)(\d+):([A-Z]+)\2\)", lambda m: "(" + "+".join(
        f"{openpyxl.utils.get_column_letter(c)}{m[2]}" for c in range(
            openpyxl.utils.column_index_from_string(m[1]), openpyxl.utils.column_index_from_string(m[3]) + 1)) + ")",
        text)
    text = re.sub(r"(?:(\w+)!)?\$?\b([A-Z]{1,2})\$?(\d+)\b",
                  lambda m: f"({work_out(book, m[1] or page, m[2] + m[3])!r})", text)
    return eval(text, {"LN": math.log, "ROUND": round, "__builtins__": {}})  # noqa: S307 - our own formulas


@pytest.mark.parametrize("households", [True, False])
def test_formulas_give_the_calculated_values(tmp_path, households):
    tables = make_tables()
    if not households:
        tables["household_period"] = None
    results = add_sizing(make_results(tables), make_brief())
    formulas, stored = open_book(tmp_path, results), open_book(tmp_path, results, data_only=True)
    count = 0
    for page in formulas:
        for cell in (cell for row in page.iter_rows() for cell in row):
            if isinstance(cell.value, str) and cell.value.startswith("="):
                count += 1
                worked = work_out(formulas, page.title, cell.coordinate)
                assert worked == pytest.approx(stored[page.title][cell.coordinate].value, abs=1e-6), cell.coordinate
    assert ("Sizing" in formulas.sheetnames) == households
    assert count > (50 if households else 10)


def test_changing_an_assumption_changes_the_sizing(tmp_path, sized):
    book = open_book(tmp_path, sized)
    assert work_out(book, "Sizing", "B18") == pytest.approx(100)
    book["Assumptions"]["B5"].value = 1.0
    assert work_out(book, "Sizing", "B18") == pytest.approx(400)


# ---- comparison ----------------------------------------------------------------------------

def make_long(results):
    table = pd.DataFrame(results["metrics"])
    return table.set_index(["category", "period", "brand_owner", "metric"])["value"]


def test_comparison_lists_each_kind_of_difference():
    first = make_long(make_results())
    second = first.copy()
    second["MADE UP", "2", "A", "share"] += 0.02
    second["MADE UP", "change", "A", "share_low"] += 0.2     # inside the wider tolerance
    second = second.drop(("MADE UP", "1", "B", "units"))
    second["MADE UP", "1", "SMALL", "value"] = 5.0
    problems, matched, extra = compare_metrics(first, second)
    assert len(problems) == 2 and matched == len(first) - 1
    assert any("A share" in p for p in problems) and any("B units" in p for p in problems)
    assert extra == ["MADE UP 1 SMALL value"]                # named, but its value is not printed
    assert compare_metrics(first, first)[0] == []


def test_sizing_comparison_catches_a_wrong_row():
    first = make_long(make_results())
    figures, _ = size_gap(first["MADE UP"].to_dict(), "A", "self_history", "A")
    row = {"category": "MADE UP", "brand_owner": "A", "benchmark_type": "self_history", "benchmark_id": "A",
           "closure": 0.5, "extra_households": figures["extra_households_50"], "value": figures["sizing_value_50"],
           "pct_of_period2_value": figures["sizing_pct_50"], "refused": None}
    assert compare_sizing(first, pd.DataFrame([row])) == ([], 1, 0)
    assert compare_sizing(first, pd.DataFrame([{**row, "value": 1.0}]))[0]
    assert compare_sizing(first, pd.DataFrame([{**row, "refused": "under_30_gained"}]))[0]


def test_sizing_hidden_for_a_small_flow_is_accepted_only_with_proof():
    full = make_long(make_results())
    figures, _ = size_gap(full["MADE UP"].to_dict(), "A", "self_history", "A")
    row = {"category": "MADE UP", "brand_owner": "A", "benchmark_type": "self_history", "benchmark_id": "A",
           "closure": 0.5, "extra_households": figures["extra_households_50"], "value": figures["sizing_value_50"],
           "pct_of_period2_value": figures["sizing_pct_50"], "refused": None}
    names = ["gained_households", "lost_households", "retained_households", "gained_value"]
    ours = full.drop([("MADE UP", "change", "A", name) for name in names])
    small = full.copy()
    small["MADE UP", "change", "A", "retained_households"] = 12.0
    assert compare_sizing(ours, pd.DataFrame([row]), small) == ([], 1, 1)
    assert compare_sizing(ours, pd.DataFrame([row]), full)[0]                        # hidden with no small flow
    assert compare_sizing(ours, pd.DataFrame([{**row, "value": 1.0}]), small)[0]     # the figure is wrong
    assert compare_sizing(ours, pd.DataFrame([row]))[0]                              # nothing to prove it with
