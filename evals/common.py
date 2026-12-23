"""What the runner, the grader and the blind pack share: the cases, the plan of runs and the result files."""
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EVALS = ROOT / "evals"
INPUTS = EVALS / "inputs"
RESULTS = EVALS / "results"
LOCK = ROOT / "HOLDOUT_LOCK.json"
SKILL = "brand-growth-diagnostic"
ARMS = ("with", "without")

# The files that make up the skill. Everything else in the repo is for building and testing it.
PACKAGE = [
    "SKILL.md", "LICENSE", "references/*", "assets/*", "src/bgd/*.py",
    "scripts/validate.py", "scripts/metrics.py", "scripts/sizing.py", "scripts/trace.py", "scripts/workbook.py",
]
METRIC_ID = re.compile(r"\s*\[M\d+\]")


def package_files():
    return sorted(path for pattern in PACKAGE for path in ROOT.glob(pattern) if path.is_file())


def digest(paths):
    """One short hash for a set of files. Line endings are ignored, so Windows and Linux agree."""
    total = hashlib.sha256()
    for path in sorted(paths, key=lambda path: path.relative_to(ROOT).as_posix()):
        total.update(path.relative_to(ROOT).as_posix().encode())
        total.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return total.hexdigest()[:12]


def skill_version():
    return digest(package_files())


def case_version():
    return digest([EVALS / "cases.yaml", *(path for path in INPUTS.rglob("*") if path.is_file())])


def load_cases():
    return yaml.safe_load((EVALS / "cases.yaml").read_text(encoding="utf-8"))


def plan(book):
    """Every model run, in order: {id, case, set, arm, repeat}. Trigger prompts are set T."""
    runs = []
    for case in book["cases"]:
        if "test" in case:
            continue
        for repeat in range(1, book["settings"]["repeats"] + 1):
            for arm in ARMS:
                runs.append({"id": f"{case['id']}.{arm}.{repeat}", "case": case["id"], "set": case["set"],
                             "arm": arm, "repeat": repeat})
    for case in book["triggers"]:
        runs.append({"id": f"{case['id']}.with.1", "case": case["id"], "set": "T", "arm": "with", "repeat": 1})
    return runs


def case_by_id(book, name):
    return next(case for case in book["cases"] + book["triggers"] if case["id"] == name)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else None


def write_json(path, content):
    text = json.dumps(content, indent=1, ensure_ascii=False)
    Path(path).write_text(text + "\n", encoding="utf-8", newline="\n")


def finished(folder):
    """The run's record, or None if it never finished (an outage, not a bad answer)."""
    record = read_json(folder / "record.json")
    return record if record and record["status"] == "finished" else None


def read_text(path):
    return path.read_text(encoding="utf-8-sig", errors="replace") if path.exists() else ""


def api_key():
    """From the environment or the git-ignored .env. Never printed."""
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "ANTHROPIC_API_KEY":
                key = value.strip().strip("\"'")
    if not key:
        raise SystemExit(f"ANTHROPIC_API_KEY is missing: add it to {env}")
    return key
