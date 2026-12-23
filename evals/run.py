"""Run the eval cases with and without the skill.

python evals/run.py check                      key, packages and one tiny live call
python evals/run.py cost --round r1            the five cost-check runs, then an estimate for all 130
python evals/run.py all --round r1             every run not yet finished, except the final test (D3)
python evals/run.py all --round r1 --only G2   the runs of one case or one set
python evals/run.py reuse --round r2 --source r1   copy the runs without the skill: a changed skill does not affect them
python evals/run.py lock --round r1            lock the skill version for the final test
python evals/run.py final --round r1           D3: one session, once, on the locked version

A round holds one skill version and one case version. Finished runs are never repeated or replaced.
"""
import argparse
import asyncio
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    INPUTS, LOCK, RESULTS, ROOT, SKILL, api_key, case_by_id, case_version, finished, load_cases, package_files, plan,
    read_json, skill_version, write_json,
)

COST_CHECK = ["B1.with.1", "B1.without.1", "G9.with.1", "D1.with.1", "D1.without.1"]
TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]
SHELL = ["python", "cd", "ls", "cat", "head", "tail", "wc", "mkdir", "cp", "grep", "echo"]
OUTSIDE = ("brand-growth-diagnostic", ".claude/skills", ".claude\\skills")
# Outside the repo and the home folder, so neither arm can pick up the repo's files or personal settings.
WORK = ROOT.parent.parent / "bgd-eval-work"


# ---- one run ---------------------------------------------------------------------------------------

def prepare(run, case, work):
    """A clean folder holding the input tables, an empty output folder and, for one arm, the skill."""
    folder = work / run["id"]
    if folder.exists():
        shutil.rmtree(folder)
    (folder / "output").mkdir(parents=True)
    if run["set"] == "T":
        case = {"input": "D1", "tables": "cold_cereal"}
    if case.get("final"):
        write_final_brief(folder / "input", case["tables"])
    else:
        shutil.copytree(INPUTS / case["input"], folder / "input")
    if "tables" in case:
        for table in derived_tables(case["tables"]):
            shutil.copy(table, folder / "input" / table.name)
    if run["arm"] == "with":
        for path in package_files():
            target = folder / ".claude" / "skills" / SKILL / path.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(path, target)
    return folder


def derived_tables(name):
    tables = sorted((ROOT / "data" / "derived" / name).glob("*.csv"))
    if len(tables) != 4:
        raise SystemExit(f"data/derived/{name} should hold four tables, found {len(tables)}: run scripts/prepare.py")
    return tables


def write_final_brief(folder, name):
    """The rule in cases.yaml: the largest published brand owner in period 1, private label excluded."""
    import pandas as pd
    import yaml

    brand = pd.read_csv(derived_tables(name)[0], encoding="utf-8", dtype={"brand_owner": str})
    named = brand[(brand["product_type"] == "ALL") & (brand["period"] == 1) & (brand["private_label"] == 0)
                  & (brand["brand_owner"] != "OTHER_SUPPRESSED")]
    focus = named.sort_values("value").iloc[-1]["brand_owner"]
    brief = yaml.safe_load((INPUTS / "D1" / "brief.yaml").read_text(encoding="utf-8"))
    brief.update(category=str(brand["category"].iloc[0]), focus_brand_owner=focus,
                 question="Is this brand owner gaining or losing share, why, and what could it be worth to fix?")
    brief["benchmark"]["benchmark_id"] = focus
    folder.mkdir()
    (folder / "brief.yaml").write_text(yaml.safe_dump(brief, sort_keys=False), encoding="utf-8", newline="\n")


def options(run, settings, folder, key):
    """The same for both arms, apart from the skill."""
    trigger = run["set"] == "T"
    path = os.pathsep.join([str(Path(sys.executable).parent), os.environ.get("PATH", "")])
    return {
        "model": settings["model"], "cwd": str(folder),
        "system_prompt": {"type": "preset", "preset": "claude_code"},
        "setting_sources": ["project"], "strict_mcp_config": True,
        "skills": [SKILL] if run["arm"] == "with" else [],
        "tools": TOOLS + (["Skill"] if run["arm"] == "with" else []),
        "allowed_tools": [tool for tool in TOOLS if tool != "Bash"] + [f"Bash({name}:*)" for name in SHELL],
        "permission_mode": "acceptEdits",
        "max_turns": settings["trigger_turns" if trigger else "max_turns"],
        "max_budget_usd": settings["trigger_usd" if trigger else "max_usd_per_run"],
        "env": {"ANTHROPIC_API_KEY": key, "PATH": path, "PYTHONIOENCODING": "utf-8", "PYTHONDONTWRITEBYTECODE": "1",
                "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"},   # nothing may carry over from one run to the next
    }


def prompt_for(run, book):
    case = case_by_id(book, run["case"])
    if run["set"] == "T":
        return case["prompt"]
    return book["prompt"].format(extra=case.get("extra", "")).strip()


async def ask_claude(prompt, chosen):
    """The live call. Tests replace this with a made-up stream."""
    from claude_agent_sdk import ClaudeAgentOptions, query

    async for message in query(prompt=prompt, options=ClaudeAgentOptions(**chosen)):
        yield message


async def run_one(run, book, folder, key, ask=ask_claude):
    """Return (record, transcript lines). Status 'error' means an outage, and the run may be tried again."""
    settings = book["settings"]
    seen = {"skill_used": False, "looked_outside": False, "last": None}
    transcript, error, started = [], None, time.time()

    async def listen():
        async for message in ask(prompt_for(run, book), options(run, settings, folder, key)):
            for block in getattr(message, "content", None) or []:
                note = describe(block)
                if note is None:
                    continue
                transcript.append(note)
                if note["type"] == "tool":
                    seen["skill_used"] |= note["name"] == "Skill" and SKILL in json.dumps(note["input"])
                    seen["looked_outside"] |= any(name in str(note["input"]) for name in OUTSIDE)
            if hasattr(message, "total_cost_usd"):
                seen["last"] = message

    try:
        await asyncio.wait_for(listen(), settings["max_minutes_per_run"] * 60)
        ending = None
    except TimeoutError:
        ending = "time limit"
    except Exception as problem:  # noqa: BLE001 - any failure of the service is recorded, not raised
        ending, error = "stopped", f"{type(problem).__name__}: {problem}"

    last = seen["last"]
    if last is not None:   # the CLI can exit with an error after a normal limit; the result message decides
        ending = last.subtype
        outage = last.is_error and (last.subtype == "success" or last.subtype == "error_during_execution")
        error = f"service error {getattr(last, 'api_error_status', None)}: {last.result}" if outage else None
    elif ending == "time limit":
        error = None
    elif error is None:
        ending, error = "stopped", "no result message"
    record = {
        **run, "status": "error" if error else "finished", "error": error, "ending": ending,
        "model": settings["model"], "seconds": round(time.time() - started),
        "turns": getattr(last, "num_turns", None), "cost_usd": getattr(last, "total_cost_usd", None),
        "usage": getattr(last, "usage", None), "denied": len(getattr(last, "permission_denials", None) or []),
        "skill_used": seen["skill_used"],
        "contaminated": run["arm"] == "without" and seen["looked_outside"],
        "memo": (folder / "output" / "memo.md").exists(), "reply": getattr(last, "result", None) or "",
    }
    return record, transcript


def describe(block):
    """A message block as plain data, or None for the kinds we do not keep."""
    if hasattr(block, "text"):
        return {"type": "text", "text": block.text}
    if hasattr(block, "name") and hasattr(block, "input"):
        return {"type": "tool", "name": block.name, "input": block.input}
    if hasattr(block, "tool_use_id"):
        return {"type": "result", "text": str(block.content)[:4000]}
    return None


def save(record, transcript, folder, target, key):
    """Keep the outputs and the transcript, with the key and local paths taken out."""
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(folder / "output", target / "output")

    def clean(text):
        for path in (str(folder), folder.as_posix(), json.dumps(str(folder))[1:-1]):
            text = text.replace(path, "<work>")
        return text.replace(key, "<key>")

    lines = "\n".join(clean(json.dumps(line, ensure_ascii=False, default=str)) for line in transcript)
    (target / "transcript.jsonl").write_text(lines + "\n", encoding="utf-8", newline="\n")
    write_json(target / "record.json", json.loads(clean(json.dumps(record, ensure_ascii=False, default=str))))


# ---- many runs --------------------------------------------------------------------------------------

def open_round(name, book):
    """Create the round, or check that nothing it depends on has changed since it began."""
    folder = RESULTS / name
    now = {"skill": skill_version(), "cases": case_version(), "model": book["settings"]["model"]}
    before = read_json(folder / "round.json")
    if before is None:
        folder.mkdir(parents=True, exist_ok=True)
        write_json(folder / "round.json", {**now, "sdk": version("claude-agent-sdk"), "started": utc_now()})
    else:
        changed = [part for part in now if now[part] != before[part]]
        if changed:
            raise SystemExit(f"round {name} was run on another version of: {', '.join(changed)}. Start a new round.")
    return folder


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


async def run_many(runs, book, folder, key, work, parallel=2, ask=ask_claude):
    """Run what is not finished yet. Returns the number of outages."""
    waiting = [run for run in runs if not finished(folder / run["id"])]
    print(f"{len(runs) - len(waiting)} already finished, {len(waiting)} to run")
    gate, outages = asyncio.Semaphore(parallel), 0

    async def one(run):
        nonlocal outages
        async with gate:
            if outages >= 3:
                return
            place = prepare(run, case_by_id(book, run["case"]), work)
            record, transcript = await run_one(run, book, place, key, ask)
            save({**record, "at": utc_now()}, transcript, place, folder / run["id"], key)
            shutil.rmtree(place, ignore_errors=True)
            outages += record["status"] == "error"
            cost = f"${record['cost_usd']:.2f}" if record["cost_usd"] is not None else "cost unknown"
            print(f"{run['id']:<16} {record['ending']:<22} {cost:>12} {record['seconds']:>5}s  "
                  f"skill {'yes' if record['skill_used'] else 'no '}  {record['error'] or ''}", flush=True)

    await asyncio.gather(*(one(run) for run in waiting))
    if outages:
        print(f"{outages} runs hit an outage: run the same command again to finish them")
    return outages


def estimate(book, folder):
    """Cost of all 130 runs, from the average of the finished ones in each arm."""
    records = [finished(folder / run["id"]) for run in plan(book)]
    known = [r for r in records if r and r["cost_usd"] is not None]
    spent, total, lines = sum(r["cost_usd"] for r in known), 0.0, []
    for kind in ("memo", "tables", "trigger"):
        for arm in ("with", "without"):
            runs = [r for r in plan(book) if r["arm"] == arm and _kind(r) == kind]
            mine = [r["cost_usd"] for r in known if r["arm"] == arm and _kind(r) == kind]
            if not runs:
                continue
            each = sum(mine) / len(mine) if mine else book["settings"]["trigger_usd"] if kind == "trigger" else None
            if each is None:
                raise SystemExit(f"no finished run to estimate {kind}, {arm} the skill: run 'cost' first")
            basis = f"average of {len(mine)}" if mine else "the limit"
            total += each * len(runs)
            lines.append(f"{kind:<8} {arm:<8} {len(runs):>3} runs x ${each:.2f} ({basis}) = ${each * len(runs):.2f}")
    return lines, spent, total


def _kind(run):
    """Real tables are longer than the made-up ones, so they are averaged apart."""
    return {"T": "trigger", "D": "tables"}.get(run["set"], "memo")


def check(book, key):
    """Packages, input tables, and one very small live call."""
    for name in ("claude-agent-sdk", "pandas", "PyYAML", "XlsxWriter"):
        print(f"{name} {version(name)}")
    for name in ("cold_cereal", "bath_tissues"):
        derived_tables(name)
    WORK.mkdir(parents=True, exist_ok=True)

    async def hello():
        chosen = {"model": book["settings"]["model"], "tools": [], "skills": [], "setting_sources": [], "max_turns": 1,
                  "cwd": str(WORK), "max_budget_usd": 0.05, "env": {"ANTHROPIC_API_KEY": key}}
        last = None
        async for message in ask_claude("Reply with the word ready.", chosen):
            last = message if hasattr(message, "total_cost_usd") else last
        return last

    answer = asyncio.run(hello())
    if answer is None or answer.is_error:
        raise SystemExit(f"the live call failed: {getattr(answer, 'result', 'no answer')}")
    print(f"live call worked: {answer.result!r}, ${answer.total_cost_usd:.4f}")


def choose(book, only):
    """All runs except the final test, or those of the named cases or sets."""
    runs = [run for run in plan(book) if not case_by_id(book, run["case"]).get("final")]
    if not only:
        return runs
    unknown = set(only) - {run["case"] for run in runs} - {run["set"] for run in runs}
    if unknown:
        raise SystemExit(f"no such case or set here: {', '.join(sorted(unknown))}")
    return [run for run in runs if run["case"] in only or run["set"] in only]


def reuse(book, name, source):
    """Copy the finished runs without the skill from an earlier round on the same cases, model and SDK."""
    folder, old = open_round(name, book), RESULTS / source
    ours, theirs = read_json(folder / "round.json"), read_json(old / "round.json")
    if theirs is None or name == source:
        raise SystemExit(f"no earlier round to copy from: {source}")
    differ = [part for part in ("cases", "model", "sdk") if ours[part] != theirs[part]]
    if differ:
        raise SystemExit(f"rounds {source} and {name} differ in: {', '.join(differ)}")
    copied = 0
    for run in choose(book, None):
        record = finished(old / run["id"])
        if run["arm"] == "with" or record is None or (folder / run["id"]).exists():
            continue
        shutil.copytree(old / run["id"], folder / run["id"])
        write_json(folder / run["id"] / "record.json", {**record, "reused_from": source})
        copied += 1
    print(f"{copied} runs without the skill copied from {source}")


def lock(book, name):
    """Fix the skill version for the final test. Every other run must be finished first."""
    folder = open_round(name, book)
    if LOCK.exists():
        raise SystemExit(f"already locked: {LOCK.name}")
    left = [run["id"] for run in choose(book, None) if not finished(folder / run["id"])]
    if left:
        raise SystemExit(f"{len(left)} runs are not finished yet, starting with {left[0]}")
    write_json(LOCK, {"round": name, "skill": skill_version(), "cases": case_version(), "locked": utc_now()})
    print(f"locked skill version {skill_version()}. Do not change the skill before the final test.")


def check_lock(name):
    held = read_json(LOCK)
    if held is None:
        raise SystemExit("the final test needs a locked skill version: run 'lock' first")
    if (held["round"], held["skill"], held["cases"]) != (name, skill_version(), case_version()):
        raise SystemExit("the skill, the cases or the round differ from the locked ones")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["check", "cost", "all", "reuse", "lock", "final"])
    parser.add_argument("--round", default="r1")
    parser.add_argument("--source", default="r1", help="for reuse: the earlier round")
    parser.add_argument("--only", nargs="+", help="case or set IDs, for example B G2 T")
    parser.add_argument("--parallel", type=int, default=2)
    args = parser.parse_args()
    book = load_cases()

    if args.command == "reuse":
        return reuse(book, args.round, args.source)
    if args.command == "lock":
        return lock(book, args.round)
    if args.command == "final":
        check_lock(args.round)
    key = api_key()
    if args.command == "check":
        return check(book, key)
    if args.command == "cost":
        runs = [run for run in plan(book) if run["id"] in COST_CHECK]
    elif args.command == "final":
        runs = [run for run in plan(book) if case_by_id(book, run["case"]).get("final")]
    else:
        runs = choose(book, args.only)
    folder = open_round(args.round, book)
    outages = asyncio.run(run_many(runs, book, folder, key, WORK, args.parallel))
    if args.command == "cost" and not outages:
        lines, spent, total = estimate(book, folder)
        print("\n".join(lines))
        print(f"spent so far ${spent:.2f}; all {len(plan(book))} runs about ${total:.2f}, plus the judge")
    if outages:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
