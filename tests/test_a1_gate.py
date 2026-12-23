"""Stage A1 gate, written by the reviewer. Do not edit, skip or weaken it.

A1 is finished when `python -m pytest -W error -q` has no failures on the
machine that holds data/raw/cache. Outputs that are missing there are failures,
not skips. In CI the cache is absent, so only the made-up-data tests run.
"""
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
EXP = json.loads((ROOT / "tests" / "acceptance.json").read_text(encoding="utf-8"))
CATS = ["COLD CEREAL", "BATH TISSUES"]
CRACKERS = "CRACKERS/MISC BKD FD"
FLOOR = 30
WEEKS = list(range(2, 27)) + list(range(28, 53))
needs_data = pytest.mark.skipif(
    os.environ.get("CI") == "true" and not (ROOT / "data/raw/cache").exists(),
    reason="source data is not available in CI")

COLUMNS = {
    "brand_period.csv": "period category product_type brand_owner private_label value units buying_households "
                        "value_on_deal regular_value_on_deal display_value mailer_value value_with_size "
                        "volume_with_size panel_distribution",
    "brand_week.csv": "week category brand_owner value buying_households",
    "household_period.csv": "period brand_owner active_households buying_households trips units value "
                            "gained_households gained_value lost_households retained_households",
    "share_range.csv": "brand_owner share_change low high confidence resamples seed",
}
PERIOD_METRICS = ("value share buying_households trips units penetration trips_per_hh units_per_trip price_per_unit "
                  "distribution velocity deal_share discount_depth display_share mailer_share").split()
CHANGE_METRICS = ("growth_active_hh growth_penetration growth_trips growth_units growth_price share_penetration "
                  "share_trips share_units share_price share_change share_low share_high gained_households "
                  "lost_households retained_households gained_value").split()
ENTRY_KEYS = {"id", "category", "brand_owner", "period", "metric", "value", "unit", "display", "formula",
              "source_table", "source_rows"}


def slug(cat):
    return cat.lower().replace(" ", "_")


def data_dir(cat):
    return ROOT / "data" / "derived" / slug(cat)


def table(cat, name):
    return pd.read_csv(data_dir(cat) / name, encoding="utf-8", dtype={"brand_owner": str})


def long(cat):
    d = pd.read_csv(ROOT / "outputs" / slug(cat) / "metrics_long.csv", encoding="utf-8",
                    dtype={"brand_owner": str, "period": str})
    keys = ["category", "period", "brand_owner", "metric"]
    assert list(d.columns) == keys + ["value"]
    assert not d.duplicated(keys).any()
    assert d["value"].notna().all(), "leave suppressed metrics out; do not write blanks"
    assert set(d["category"]) == {cat}
    return d.set_index(["period", "brand_owner", "metric"])["value"]


def metrics(cat):
    return json.loads((ROOT / "outputs" / slug(cat) / "metrics.json").read_text(encoding="utf-8"))


def run(*args):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT.parent, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=600)


@pytest.fixture(scope="session", autouse=True)
def fresh_build():
    """Delete generated tables and rebuild, so files left by an earlier run can never pass."""
    if not (ROOT / "data/raw/cache").exists():
        return
    for cat in CATS:
        out = ROOT / "outputs" / slug(cat)
        for folder in (data_dir(cat), out):
            shutil.rmtree(folder, ignore_errors=True)
        for args in (("prepare.py", "--category", cat), ("metrics.py", "--data", data_dir(cat), "--out", out)):
            p = run(ROOT / "scripts" / args[0], *args[1:])
            if p.returncode != 0:
                print(f"{args[0]} failed for {cat}:\n{p.stderr[-1500:]}")


# ---- files -----------------------------------------------------------------

@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_tables_have_exact_columns(cat):
    for name, cols in COLUMNS.items():
        assert list(table(cat, name).columns) == cols.split(), name


# ---- numbers ---------------------------------------------------------------

@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_acceptance_numbers(cat):
    m, e, bad = long(cat), EXP[cat], []

    def check(period, owner, metric, want, tol):
        got = m.get((period, owner, metric), float("nan"))
        if not abs(got - want) <= tol + 1e-9:
            bad.append(f"{owner} {metric} {period}: expected {want}, got {got}")

    for metric, pair in e["period"].items():
        for i in (0, 1):
            for owner, want in zip(e["order"], pair[i], strict=True):
                check(str(i + 1), owner, metric, want, EXP["tolerance"]["value"])
    for metric, values in e["change"].items():
        tol = EXP["tolerance"]["bootstrap" if metric in ("share_low", "share_high") else "value"]
        for owner, want in zip(e["order"], values, strict=True):
            check("change", owner, metric, want, tol)
    for i in (0, 1):
        check(str(i + 1), "CATEGORY_TOTAL", "value", e["base"][i], EXP["tolerance"]["value"])
    if e["price_per_pack_size"]:
        for i in (0, 1):
            for owner, want in zip(e["order"], e["price_per_pack_size"][i], strict=True):
                check(str(i + 1), owner, "price_per_pack_size", want, 0.0001)
    assert not bad, "\n".join(bad)


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_active_households(cat):
    h = table(cat, "household_period.csv")
    for period, want in zip((1, 2), EXP["active_households"], strict=True):
        assert set(h.loc[h["period"] == period, "active_households"]) == {want}


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_every_metric_is_present(cat):
    m, e = long(cat), EXP[cat]
    blank = {(o, c.replace("_value", "_share")) for o, c in e["blank"]}
    missing = []
    for owner in e["published"]:
        want = [(p, x) for p in ("1", "2") for x in PERIOD_METRICS] + [("change", x) for x in CHANGE_METRICS]
        for period, x in want:
            present = (period, owner, x) in m.index
            if (owner, x) in blank:
                assert not present, f"{owner} {x} must be suppressed"
            elif not present:
                missing.append((owner, period, x))
    assert not missing, missing[:20]
    assert set(m.index.get_level_values("brand_owner")) == set(e["published"]) | {"CATEGORY_TOTAL"}
    has_pack = "price_per_pack_size" in m.index.get_level_values("metric")
    assert has_pack == (e["price_per_pack_size"] is not None)


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_decompositions_add_up(cat):
    m = long(cat)
    for owner in EXP[cat]["published"] + ["CATEGORY_TOTAL"]:
        parts = sum(m["change", owner, f"growth_{x}"] for x in ("active_hh", "penetration", "trips", "units", "price"))
        assert abs(parts - 100 * math.log(m["2", owner, "value"] / m["1", owner, "value"])) < 1e-9
        if owner != "CATEGORY_TOTAL":
            parts = sum(m["change", owner, f"share_{x}"] for x in ("penetration", "trips", "units", "price"))
            assert abs(parts - 100 * math.log(m["2", owner, "share"] / m["1", owner, "share"])) < 1e-9


# ---- metrics.json ----------------------------------------------------------

@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_metrics_json(cat):
    j, m = metrics(cat), long(cat)
    assert set(j) == {"metrics", "flags"}
    assert all(ENTRY_KEYS <= set(x) for x in j["metrics"])
    ids = [x["id"] for x in j["metrics"]]
    assert len(ids) == len(set(ids))
    got = {(str(x["period"]), x["brand_owner"], x["metric"]): x["value"] for x in j["metrics"]}
    assert set(got) == set(m.index)
    assert all(abs(got[k] - m[k]) < 1e-9 for k in got)
    shown = {(str(x["period"]), x["brand_owner"], x["metric"]): x["display"] for x in j["metrics"]}
    owner = EXP[cat]["order"][-1]
    assert shown["1", owner, "share"] == f"{m['1', owner, 'share']:.1f}%"
    assert shown["1", owner, "value"] == f"${m['1', owner, 'value']:,.0f}"
    assert shown["change", owner, "share_change"] == f"{m['change', owner, 'share_change']:+.1f} pts"


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_flags(cat):
    flags = metrics(cat)["flags"]
    assert set(flags) == set(EXP[cat]["published"])
    for owner, want in EXP[cat]["flags"].items():
        for key, value in want.items():
            assert flags[owner][key] == value, (owner, key)
    assert all(f["mix_not_separable"] == EXP[cat]["mix_not_separable"] for f in flags.values())


# ---- suppression -----------------------------------------------------------

@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_brand_and_type_suppression(cat):
    b, e = table(cat, "brand_period.csv"), EXP[cat]
    assert (b["buying_households"] >= FLOOR).all()
    assert set(b["brand_owner"]) == set(e["published"]) | {"CATEGORY_TOTAL"}
    typed = b[b["product_type"] != "ALL"]
    assert set(typed["brand_owner"]) == set(e["published"]) - set(e["all_only"]), "wrong product-type splits"
    total = b[b["product_type"] == "ALL"].set_index(["brand_owner", "period"])["value"]
    split = typed.groupby(["brand_owner", "period"])["value"].sum()
    assert ((split - total.loc[split.index]).abs() < 0.005).all()


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_small_cells_cannot_be_subtracted(cat):
    b = table(cat, "brand_period.csv")
    b = b[b["product_type"] == "ALL"]
    got = {(r.brand_owner, c) for c in ("value_on_deal", "display_value", "mailer_value")
           for r in b.itertuples() if pd.isna(getattr(r, c))}
    assert got == {tuple(x) for x in EXP[cat]["blank"]}


@needs_data
@pytest.mark.parametrize("cat", CATS)
def test_weekly(cat):
    w, e = table(cat, "brand_week.csv"), EXP[cat]
    assert set(w["brand_owner"]) == set(e["weekly_series"]) | {"CATEGORY_TOTAL"}
    assert (w["buying_households"] >= FLOOR).all()
    for owner, g in w.groupby("brand_owner"):
        assert sorted(g["week"]) == WEEKS, owner
    assert abs(w.loc[w["brand_owner"] == "CATEGORY_TOTAL", "value"].sum() - sum(e["base"])) < 0.02


@needs_data
def test_audit_passes_clean_tables_and_catches_planted_leaks():
    from bgd.suppress import audit_suppression

    def load(cat):
        return {n[:-4]: table(cat, n) for n in COLUMNS}

    for cat in CATS:
        assert audit_suppression(load(cat), ROOT / "data/raw/cache" / slug(cat)) == []

    t = load("BATH TISSUES")  # put the category display total back: 1315 is then exposed by subtraction
    b = t["brand_period"]
    b.loc[(b["brand_owner"] == "CATEGORY_TOTAL") & (b["product_type"] == "ALL"), "display_value"] = 5000.0
    assert audit_suppression(t, ROOT / "data/raw/cache/bath_tissues")

    t = load("COLD CEREAL")  # publish 1046 weekly: 584 is then the only brand owner left over
    w = t["brand_week"]
    extra = w[w["brand_owner"] == "194"].assign(brand_owner="1046")
    t["brand_week"] = pd.concat([w, extra], ignore_index=True)
    assert audit_suppression(t, ROOT / "data/raw/cache/cold_cereal")


# ---- how the scripts behave --------------------------------------------------

@needs_data
def test_metrics_runs_from_the_four_tables_alone(tmp_path):
    """The skill gives metrics.py a folder of tables, never the raw data."""
    src, dst, out = data_dir("COLD CEREAL"), tmp_path / "tables", tmp_path / "out"
    shutil.copytree(src, dst)
    p = run(ROOT / "scripts/metrics.py", "--data", dst, "--out", out)
    assert p.returncode == 0, p.stderr
    for name in ("metrics_long.csv", "metrics.json"):
        assert (out / name).read_bytes() == (ROOT / "outputs/cold_cereal" / name).read_bytes()


@needs_data
def test_prepare_repeats_exactly():
    path = data_dir("COLD CEREAL") / "share_range.csv"
    before = path.read_bytes()
    p = run(ROOT / "scripts/prepare.py", "--category", "COLD CEREAL")
    assert p.returncode == 0, p.stderr
    assert path.read_bytes() == before


@pytest.mark.parametrize("script", ["build_cache.py", "prepare.py"])
def test_holdout_is_refused(script, tmp_path):
    # In a copy without the lock file, so the guard is still tested after the final test is unlocked.
    for name in ("scripts", "src"):
        shutil.copytree(ROOT / name, tmp_path / name, ignore=shutil.ignore_patterns("__pycache__"))
    p = run(tmp_path / "scripts" / script, "--category", CRACKERS)
    assert p.returncode != 0
    assert "holdout locked" in (p.stdout + p.stderr)
    assert not (tmp_path / "data").exists()
    if not (ROOT / "HOLDOUT_LOCK.json").exists():
        assert not list((ROOT / "data").rglob("*cracker*"))


# ---- rules on made-up data ---------------------------------------------------

def rows(spec):
    """spec: {owner: (first household, count, spend each)}; same buyers in both periods."""
    out = [(f"h{first + i}", owner, period, spend) for owner, (first, count, spend) in spec.items()
           for i in range(count) for period in (1, 2)]
    return pd.DataFrame(out, columns=["household_id", "brand_owner", "period", "value"])


@pytest.mark.parametrize("spec,branch,published", [
    ({"A": (0, 100, 10), "B": (0, 80, 10), "C": (0, 20, 5), "D": (20, 20, 5)}, 1, ["A", "B"]),
    ({"A": (0, 100, 10), "B": (0, 80, 10), "C": (0, 5, 1)}, 2, ["A", "B"]),
    # C is over 1% but too small to publish, so B (fewest buyers) moves and the pool then passes branch 1
    ({"A": (0, 100, 10), "B": (0, 40, 10), "C": (0, 10, 10)}, 1, ["A"]),
])
def test_residual_rule(spec, branch, published):
    from bgd.suppress import residual_rule
    r = residual_rule(rows(spec))
    assert (r["branch"], sorted(r["published"])) == (branch, published)
    assert sorted(r["residual"]) == sorted(set(spec) - set(published))
    assert r["moved"] == (["B"] if published == ["A"] else [])


@pytest.mark.parametrize("change,terms,lead,offsets", [
    (-3, (-8, -6, 10, 1), ["penetration"], ["units"]),
    (3, (35.29, 22.76, 8.15, -41.89), ["penetration"], ["price"]),
    (3, (10, 8, -2.4, 0), ["penetration", "trips"], []),
])
def test_direction_rule(change, terms, lead, offsets):
    from bgd.drivers import pick_drivers
    names = ("penetration", "trips", "units", "price")
    assert pick_drivers(change, dict(zip(names, terms, strict=True))) == {
        "lead_drivers": lead, "material_offsets": offsets}


def test_hash_failure_stops(tmp_path):
    from bgd.source import check_hash
    f = tmp_path / "x.rds"
    f.write_bytes(b"wrong")
    with pytest.raises(SystemExit):
        check_hash(f, "0" * 64)
