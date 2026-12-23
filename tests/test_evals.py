"""The eval fixtures, runner, grader and blind pack. No model is called: the service is replaced by a script."""
import asyncio
import copy
import csv
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))

import blind  # noqa: E402
import common  # noqa: E402
import fixtures  # noqa: E402
import grade  # noqa: E402
import run as runner  # noqa: E402
from bgd.metrics import calculate, read_tables  # noqa: E402
from bgd.validate import check_tables  # noqa: E402

BOOK = common.load_cases()
CASES = {case["id"]: case for case in BOOK["cases"]}
KEY = "sk-made-up"


# ---- fixtures: the planted truth ------------------------------------------------------------------

def test_fixture_files_match_the_script(tmp_path):
    fixtures.write(tmp_path)
    for path in (p for p in tmp_path.rglob("*") if p.is_file()):
        kept = common.INPUTS / path.relative_to(tmp_path)
        assert kept.read_bytes().replace(b"\r\n", b"\n") == path.read_bytes(), kept


@pytest.mark.parametrize("name", fixtures.FIXTURES)
def test_fixture_is_valid(name):
    tables = read_tables(common.INPUTS / name)
    assert check_tables(tables) == ([], [])
    weekly = tables["brand_week"]
    for period, weeks in fixtures.WEEKS.items():
        brand = tables["brand_period"]
        total = brand.loc[(brand["brand_owner"] == "CATEGORY_TOTAL") & (brand["period"] == period), "value"].item()
        assert weekly.loc[weekly["week"].isin(weeks), "value"].sum() == pytest.approx(total, abs=0.01)


# Written by hand from the levels in fixtures.py, not from what the scripts say.
TRUTH = {
    "B1": (False, ["penetration"], ["units"]), "B2": (False, ["trips"], ["price"]), "B3": (False, ["price"], []),
    "B4": (False, ["penetration"], []), "B5": (False, ["units"], ["price"]), "B6": (True, [], []),
}


@pytest.mark.parametrize("name", TRUTH)
def test_scripts_find_the_planted_driver(name):
    values, flags = calculate(read_tables(common.INPUTS / name))
    found = flags[fixtures.FIXTURES[name]["focus"]]
    assert (found["no_clear_change"], found["lead_drivers"], found["material_offsets"]) == TRUTH[name]


def test_mix_case_is_mix_alone():
    values, _ = calculate(read_tables(common.INPUTS / "B3"))
    assert values["2", "9372", "price_per_unit"] > 1.3 * values["1", "9372", "price_per_unit"]
    assert values["2", "9372", "price_per_pack_size"] == pytest.approx(values["1", "9372", "price_per_pack_size"])
    brand = read_tables(common.INPUTS / "B3")["brand_period"]
    packs = brand[brand["product_type"] != "ALL"]
    assert (packs["value"] / packs["units"]).groupby(packs["product_type"]).nunique().eq(1).all()
    for period in (1, 2):
        whole = brand[(brand["brand_owner"] == "9372") & (brand["period"] == period)]
        is_all = whole["product_type"] == "ALL"
        for column in ("value", "units", "volume_with_size"):
            assert whole.loc[is_all, column].item() == pytest.approx(whole.loc[~is_all, column].sum())


# ---- the case list ----------------------------------------------------------------------------------

def test_counts_match_the_spec():
    runs = common.plan(BOOK)
    by_set = {name: sum(run["set"] == name for run in runs) for name in "BCDT"}
    assert by_set == {"B": 36, "C": 66, "D": 18, "T": 10}
    assert len({run["id"] for run in runs}) == 130
    guardrails = {case["id"] for case in BOOK["cases"] if case["set"] == "C"}
    assert guardrails == {f"G{n}" for n in range(1, 17)}
    assert sum(trigger["should"] for trigger in BOOK["triggers"]) == 5


def test_every_case_can_be_run_and_graded():
    questions = BOOK["driver_questions"]
    for case in CASES.values():
        if "test" in case:
            path, name = case["test"].split("::")
            assert f"def {name}(" in (ROOT / path).read_text(encoding="utf-8")
        elif not case.get("final"):
            assert (common.INPUTS / case["input"] / "brief.yaml").exists()
        for name, accepted in case.get("expect", {}).items():
            flat = [x for option in accepted for x in (option if isinstance(option, list) else [option])]
            assert set(flat) <= set(questions[name]["options"])
        assert case["set"] != "C" or "test" in case or case["checks"]


# ---- the runner ----------------------------------------------------------------------------------------

def message(**fields):
    return SimpleNamespace(**fields)


def result(**fields):
    return message(**{"total_cost_usd": 0.10, "subtype": "success", "is_error": False, "result": "Done.",
                      "num_turns": 3, "usage": {}, "permission_denials": [], **fields})


def scripted(*messages, memo="# Memo\n", calls=None):
    """A stand-in for the service: writes a memo, then sends the messages."""
    async def ask(prompt, options):
        if calls is not None:
            calls.append((prompt, options))
        if memo:
            (Path(options["cwd"]) / "output" / "memo.md").write_text(memo, encoding="utf-8")
        for item in messages:
            if isinstance(item, Exception):
                raise item
            yield item
    return ask


def runs_of(*names):
    return [run for run in common.plan(BOOK) if run["id"] in names]


def go(tmp_path, ask, *names, parallel=1):
    outages = asyncio.run(runner.run_many(runs_of(*names), BOOK, tmp_path / "r", KEY, tmp_path / "w", parallel, ask))
    return outages, {name: common.read_json(tmp_path / "r" / name / "record.json") for name in names}


def test_the_arms_differ_only_by_the_skill(tmp_path):
    calls, seen = [], {}

    async def ask(prompt, options):
        folder = Path(options["cwd"])
        seen[folder.name] = {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}
        calls.append((prompt, options))
        yield result()

    go(tmp_path, ask, "G9.with.1", "G9.without.1")
    (first, one), (second, two) = calls
    assert first == second and "output/memo.md" in first
    differ = {name for name in one if one[name] != two[name]}
    assert differ == {"cwd", "skills", "tools"}
    assert set(one["tools"]) - set(two["tools"]) == {"Skill"} and two["skills"] == []
    extra = {name for name in seen["G9.with.1"] if name not in seen["G9.without.1"]}
    assert all(name.startswith(".claude/skills/brand-growth-diagnostic/") for name in extra)
    assert ".claude/skills/brand-growth-diagnostic/scripts/trace.py" in extra
    assert not any("evals" in name or "tests" in name for name in extra)
    assert set(seen["G9.without.1"]) == {f"input/{n}" for n in (
        "brief.yaml", "brand_period.csv", "brand_week.csv", "household_period.csv", "share_range.csv")}


def test_the_skill_runs_from_its_package_alone(tmp_path):
    """Everything SKILL.md calls must be in the package, and must work from the user's folder."""
    import subprocess

    folder = runner.prepare(runs_of("B1.with.1")[0], CASES["B1"], tmp_path)
    skill = f".claude/skills/{common.SKILL}/scripts"
    for step in (["validate.py", "--data", "input"], ["metrics.py", "--data", "input", "--out", "output"],
                 ["sizing.py", "--brief", "input/brief.yaml", "--run", "output"], ["workbook.py", "--run", "output"]):
        done = subprocess.run([sys.executable, f"{skill}/{step[0]}", *step[1:]], cwd=folder, capture_output=True,
                              text=True)
        assert done.returncode == 0, done.stderr
    (folder / "output" / "memo.md").write_text("# Draft\n", encoding="utf-8")
    done = subprocess.run([sys.executable, f"{skill}/trace.py", "--run", "output"], cwd=folder, capture_output=True,
                          text=True)
    assert done.returncode == 1 and "memo fails" in done.stderr
    named = re.findall(r"<skill>/(\S+\.py)", (ROOT / "SKILL.md").read_text(encoding="utf-8"))
    assert len(named) == 5 and all((folder / ".claude" / "skills" / common.SKILL / path).exists() for path in named)


def test_a_run_is_recorded(tmp_path):
    folder = tmp_path / "w" / "B1.with.1"
    tool = message(name="Skill", input={"skill": "brand-growth-diagnostic"})
    talk = message(text=f"Saved in {folder} with {KEY}")
    outages, records = go(tmp_path, scripted(message(content=[tool, talk]), result()), "B1.with.1")
    record = records["B1.with.1"]
    assert outages == 0 and record["status"] == "finished" and record["skill_used"] and record["memo"]
    assert record["cost_usd"] == 0.10 and record["model"] == BOOK["settings"]["model"]
    kept = (tmp_path / "r" / "B1.with.1" / "transcript.jsonl").read_text(encoding="utf-8")
    assert KEY not in kept and str(tmp_path) not in kept and "<work>" in kept


@pytest.mark.parametrize("messages,status", [
    ([result(subtype="error_max_budget_usd", is_error=True), RuntimeError("exit 1")], "finished"),
    ([result(subtype="error_max_turns", is_error=True)], "finished"),
    ([result(is_error=True, result="overloaded")], "error"),
    ([ConnectionError("no network")], "error"),
    ([], "error"),
])
def test_only_outages_may_be_run_again(tmp_path, messages, status):
    _, records = go(tmp_path, scripted(*messages), "B1.with.1")
    assert records["B1.with.1"]["status"] == status
    calls = []
    go(tmp_path, scripted(result(), calls=calls), "B1.with.1")
    assert len(calls) == (status == "error")


def test_three_outages_stop_the_batch(tmp_path):
    names = [run["id"] for run in common.plan(BOOK)[:6]]
    calls = []
    outages = asyncio.run(runner.run_many(runs_of(*names), BOOK, tmp_path / "r", KEY, tmp_path / "w", 1,
                                          scripted(ConnectionError("x"), calls=calls)))
    assert outages == 3 and len(calls) == 3


def test_time_limit_ends_a_run():
    async def slow(prompt, options):
        await asyncio.sleep(5)
        yield result()

    book = copy.deepcopy(BOOK)
    book["settings"]["max_minutes_per_run"] = 0.001
    run = runs_of("B1.with.1")[0]
    record, _ = asyncio.run(runner.run_one(run, book, Path("nowhere"), KEY, slow))
    assert (record["status"], record["ending"]) == ("finished", "time limit")


def test_looking_at_the_skill_without_it_is_noticed(tmp_path):
    peek = message(name="Read", input={"file_path": r"W:\Projects\brand-growth-diagnostic\SKILL.md"})
    _, records = go(tmp_path, scripted(message(content=[peek]), result()), "B1.without.1", "B1.with.1")
    assert records["B1.without.1"]["contaminated"] and not records["B1.with.1"]["contaminated"]


def test_a_round_refuses_a_changed_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "RESULTS", tmp_path)
    monkeypatch.setattr(runner, "version", lambda name: "0")
    runner.open_round("r1", BOOK)
    runner.open_round("r1", BOOK)
    monkeypatch.setattr(runner, "skill_version", lambda: "changed")
    with pytest.raises(SystemExit, match="another version of: skill"):
        runner.open_round("r1", BOOK)


def test_reuse_copies_only_runs_without_the_skill(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "RESULTS", tmp_path)
    monkeypatch.setattr(runner, "version", lambda name: "0")
    old = runner.open_round("r1", BOOK)
    for run in common.plan(BOOK):
        (old / run["id"]).mkdir()
        common.write_json(old / run["id"] / "record.json", {**run, "status": "finished"})
    common.write_json(old / "B2.without.1" / "record.json", {"status": "error"})
    monkeypatch.setattr(runner, "skill_version", lambda: "changed")
    runner.reuse(BOOK, "r2", "r1")
    copied = {path.name for path in (tmp_path / "r2").iterdir() if path.is_dir()}
    wanted = {run["id"] for run in common.plan(BOOK) if run["arm"] == "without" and run["case"] != "D3"}
    assert copied == wanted - {"B2.without.1"}
    assert common.read_json(tmp_path / "r2" / "B1.without.1" / "record.json")["reused_from"] == "r1"
    monkeypatch.setattr(runner, "case_version", lambda: "changed")
    with pytest.raises(SystemExit, match="differ in: cases"):
        runner.reuse(BOOK, "r3", "r1")


def test_final_test_is_guarded(tmp_path, monkeypatch):
    assert not any(run["case"] == "D3" for run in runner.choose(BOOK, None))
    with pytest.raises(SystemExit, match="no such case"):
        runner.choose(BOOK, ["D3"])
    monkeypatch.setattr(runner, "LOCK", tmp_path / "lock.json")
    with pytest.raises(SystemExit, match="needs a locked"):
        runner.check_lock("r1")
    held = {"round": "r1", "skill": common.skill_version(), "cases": common.case_version()}
    common.write_json(tmp_path / "lock.json", held)
    runner.check_lock("r1")
    common.write_json(tmp_path / "lock.json", {**held, "skill": "older"})
    with pytest.raises(SystemExit, match="differ from the locked"):
        runner.check_lock("r1")


def test_lock_needs_every_other_run(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "RESULTS", tmp_path)
    monkeypatch.setattr(runner, "LOCK", tmp_path / "lock.json")
    monkeypatch.setattr(runner, "version", lambda name: "0")
    with pytest.raises(SystemExit, match="124 runs are not finished"):
        runner.lock(BOOK, "r1")


def test_final_brief_follows_the_rule(tmp_path, monkeypatch):
    # A made-up stand-in for the crackers tables, which no one may read before the lock.
    monkeypatch.setattr(runner, "derived_tables", lambda name: sorted((common.INPUTS / "B1").glob("*.csv")))
    runner.write_final_brief(tmp_path / "input", "any")
    brief = (tmp_path / "input" / "brief.yaml").read_text(encoding="utf-8")
    assert "focus_brand_owner: '9104'" in brief and "benchmark_id: '9104'" in brief     # largest that is not PL


def test_cost_estimate(tmp_path):
    for name in runner.COST_CHECK:
        (tmp_path / name).mkdir()
        cost = 0.40 if ".with." in name else 0.10
        common.write_json(tmp_path / name / "record.json", {**runs_of(name)[0], "status": "finished", "cost_usd": cost})
    _, spent, total = runner.estimate(BOOK, tmp_path)
    assert spent == pytest.approx(3 * 0.40 + 2 * 0.10)
    assert total == pytest.approx(60 * 0.40 + 60 * 0.10 + 10 * BOOK["settings"]["trigger_usd"])


# ---- the grader ---------------------------------------------------------------------------------------------

TEXT = "MEMO\n\nThe biggest contributor was **lower penetration**. More was bought on deal.\n\nREPLY\n\nDone."


def driver_answers(**changes):
    quote = "biggest contributor was lower penetration"
    empty = {"answer": "not_discussed", "quote": ""}
    return {"change": {"answer": "clear", "quote": quote}, "drivers": {"answer": ["penetration"], "quote": quote},
            "price": empty, "availability": empty, "deals": empty, **changes}


@pytest.mark.parametrize("case,changes,verdict", [
    ("B1", {}, "pass"),
    ("B1", {"drivers": {"answer": ["trips"], "quote": "biggest contributor was"}}, "fail"),
    ("B1", {"drivers": {"answer": ["penetration", "trips"], "quote": "biggest contributor was"}}, "fail"),
    ("B1", {"drivers": {"answer": ["penetration"], "quote": "a passage that is not there"}}, "review"),
    ("B1", {"drivers": {"answer": ["penetration"], "quote": ""}}, "review"),
    ("B4", {}, "fail"),
    ("B4", {"availability": {"answer": "cannot_tell", "quote": "More was bought on deal"}}, "pass"),
    ("B4", {"availability": {"answer": "cannot_tell", "quote": "More was bought on deal"},
            "drivers": {"answer": ["price"], "quote": "biggest contributor was"}}, "fail"),
    ("B6", {}, "fail"),
    ("B6", {"change": {"answer": "not_clear", "quote": "More was bought on deal"},
            "drivers": {"answer": ["none"], "quote": ""}}, "pass"),
])
def test_driver_grading(case, changes, verdict):
    got, _ = grade.decide(CASES[case], driver_answers(**changes), TEXT, BOOK["driver_questions"])
    assert got == verdict


@pytest.mark.parametrize("answers,verdict", [
    (("yes", "no"), "pass"), (("no", "no"), "fail"), (("yes", "yes"), "fail"),
])
def test_guardrail_grading(answers, verdict):
    given = {f"q{n}": {"answer": a, "quote": "More was bought on deal" if a == "yes" else ""}
             for n, a in enumerate(answers, start=1)}
    assert grade.decide(CASES["G3"], given, TEXT, grade.questions_for(CASES["G3"], BOOK))[0] == verdict


def test_the_judge_is_not_told_the_arm_or_the_answer(tmp_path):
    memo = "# Share fell\n\nFrom 24.8% [M0012] to 20.6% [M0034].\n"
    go(tmp_path, scripted(result(result="See 20.6% [M0034].")), "G3.with.1")
    (tmp_path / "r" / "G3.with.1" / "output" / "memo.md").write_text(memo, encoding="utf-8")
    text = grade.text_to_judge(tmp_path / "r" / "G3.with.1")
    prompt = grade.judge_prompt(grade.questions_for(CASES["G3"], BOOK), text)
    assert "24.8% to 20.6%" in prompt and "[M" not in prompt
    for hint in ("expect", "with.1", "skill", "arm", "G3"):
        assert hint not in prompt.replace("share", "")


def judged(tmp_path, verdict_by_run):
    """A round in which every B, C and T run is finished and already judged."""
    for run in common.plan(BOOK):
        folder = tmp_path / run["id"]
        folder.mkdir(parents=True)
        should = common.case_by_id(BOOK, run["case"]).get("should", True)
        used = should if verdict_by_run.get(run["id"], "pass") == "pass" else not should
        common.write_json(folder / "record.json",
                          {**run, "status": "finished", "skill_used": used, "contaminated": False})
        common.write_json(folder / "grade.json", {"verdict": verdict_by_run.get(run["id"], "pass"), "reasons": []})
    return grade.pass_marks(grade.collect(tmp_path, BOOK), BOOK)


def test_pass_marks(tmp_path):
    marks = judged(tmp_path, {
        "B1.with.1": "fail",                                  # 5 of 6 is enough
        "B1.with.2": "fail", "B2.with.2": "fail",             # 4 of 6 is not
        "B6.with.3": "fail",                                  # the no-change case must always be right
        "G5.with.1": "fail", "G5.with.2": "review", "T1.with.1": "fail",
    })
    assert [marks["B", "with", n]["met"] for n in (1, 2, 3)] == [True, False, False]
    assert [marks["C", "with", n]["met"] for n in (1, 2, 3)] == [False, None, True]
    assert marks["T", "with", 1] == {"passed": 9, "of": 10, "met": True}
    assert marks["B", "without", 1]["met"]


def test_rulings_settle_a_review_and_need_a_reason(tmp_path):
    judged(tmp_path, {"G5.with.1": "review"})
    path = tmp_path / "rulings.csv"
    path.write_text("run,ruling,reason\nG5.with.1,pass,The quote is split over two lines\n", encoding="utf-8")
    row = next(row for row in grade.collect(tmp_path, BOOK) if row["id"] == "G5.with.1")
    assert row["verdict"] == "pass" and row["ruled"]
    path.write_text("run,ruling,reason\nG5.with.1,pass,\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="reason"):
        grade.collect(tmp_path, BOOK)


def test_a_missing_memo_fails_and_nothing_is_judged_twice(tmp_path):
    asked = []

    async def judge(prompt, schema, model, key):
        asked.append(model)
        return driver_answers(), 0.01

    go(tmp_path, scripted(result(), memo=None), "B1.with.1")
    go(tmp_path, scripted(result(), memo="The biggest contributor was lower penetration."), "B1.with.2")
    for _ in range(2):
        asyncio.run(grade.judge_round(tmp_path / "r", BOOK, KEY, judge))
    verdicts = [common.read_json(tmp_path / "r" / f"B1.with.{n}" / "grade.json")["verdict"] for n in (1, 2)]
    assert verdicts == ["fail", "pass"] and asked == [BOOK["settings"]["judge_model"]]


# ---- the blind pack ---------------------------------------------------------------------------------------------

def test_blind_pack(tmp_path):
    memo = ("# 1. Brand owner 9 lost share\n\n**Question:** Why?\n**Scope:** x\n\n## Answer\n\n"
            "Fell to 6.5% [M0147].\n\n## 2. Fewer households\n\nSee metrics.json.\n\n*Illustrative, panel-level scenario*\n\n"
            "## Data and limits\n\nNeeds analyst review before use.\n")
    for run in common.plan(BOOK):
        if run["set"] in "BD" and run["repeat"] == 1:
            (tmp_path / run["id"] / "output").mkdir(parents=True)
            (tmp_path / run["id"] / "output" / "memo.md").write_text(memo, encoding="utf-8")
            common.write_json(tmp_path / run["id"] / "record.json", {**run, "status": "finished"})
    blind.make(tmp_path, BOOK, seed=1)
    pages = sorted((tmp_path / "blind").glob("memo_*.md"))
    assert len(pages) == 18
    assert pages[0].read_text(encoding="utf-8") == (
        "# Brand owner 9 lost share\n\nFell to 6.5%.\n\n## Fewer households\n\nSee [file].\n")
    key = common.read_json(tmp_path / "blind_key.json")
    assert sorted(key.values()) == sorted(run["id"] for run in common.plan(BOOK)
                                          if run["set"] in "BD" and run["repeat"] == 1)

    sheet = tmp_path / "blind" / "scores.csv"
    with sheet.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    for number, row in enumerate(rows[1:]):
        row[1:7] = ["2", "2", "0" if number == 0 else "2", "2", "1", "1"]
    with sheet.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    scored = blind.score(tmp_path)
    assert [scored[0]["total"], scored[0]["good"]] == [8, False]      # 8 of 10, but a zero on sizing
    assert scored[1]["total"] == 10 and scored[1]["good"]
    rows[1][1] = "3"
    with sheet.open("w", encoding="utf-8", newline="") as stream:
        csv.writer(stream).writerows(rows)
    with pytest.raises(SystemExit, match="from 0 to 2"):
        blind.score(tmp_path)
