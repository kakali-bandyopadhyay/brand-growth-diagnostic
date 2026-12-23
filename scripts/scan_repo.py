"""Look for things that must not be published. Exit code 1 if anything is found.

G12: household-level rows, small cells, raw or packed data files.
G11: private terms, read from a file kept outside the repo (one term per line), in file names, text and git history.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402

from bgd.suppress import FLOOR  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SKIPPED = {".git", ".venv", "__pycache__", ".pytest_cache", "logs", "runs", "raw", "results"}   # as in .gitignore
DATA_FILES = {".rds", ".rda", ".parquet", ".db", ".sqlite", ".feather", ".pkl", ".zip"}
TEXT_FILES = {".py", ".md", ".yaml", ".yml", ".csv", ".json", ".txt", ".html", ".svg", ".toml", ".css", ".js", ""}


def public_files(root):
    """What git tracks or would add; before there is a repository, everything .gitignore does not skip."""
    if (root / ".git").exists():
        listed = git(root, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
        return [root / name for name in listed if (root / name).is_file()]
    return [path for path in sorted(root.rglob("*"))
            if path.is_file() and not SKIPPED & set(path.relative_to(root).parts) and path.name != ".env"]


def git(root, *args):
    done = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode:
        raise SystemExit(f"git {args[0]} failed: {done.stderr.strip()}")
    return done.stdout


def data_leaks(root, files):
    problems = []
    for path in files:
        name = path.relative_to(root).as_posix()
        if path.suffix.lower() in DATA_FILES or path.name == ".env":
            problems.append(f"{name}: this kind of file must not be published")
        if path.suffix.lower() != ".csv":
            continue
        table = pd.read_csv(path, encoding="utf-8-sig")
        if {"household_id", "basket_id"} & set(table.columns):
            problems.append(f"{name}: holds household or basket rows")
        for column in [c for c in table.columns if c.endswith("_households")]:
            if (pd.to_numeric(table[column], errors="coerce") < FLOOR).any():
                problems.append(f"{name}: {column} has a cell under {FLOOR}")
        if {"metric", "value"} <= set(table.columns):
            counts = table["metric"].astype(str).str.fullmatch(r"(?:buying|gained|lost|retained)_households")
            if (table.loc[counts, "value"] < FLOOR).any():
                problems.append(f"{name}: a household count is under {FLOOR}")
    return problems


def private_terms(root, files, terms):
    """The term is not repeated in the message, so the output can be shared."""
    if not terms:
        return []
    pattern = re.compile("|".join(rf"(?<!\w){re.escape(term)}(?!\w)" for term in terms), re.IGNORECASE)
    problems = []
    for path in files:
        name = path.relative_to(root).as_posix()
        if pattern.search(name):
            problems.append("a file name holds a private term")
        if path.suffix.lower() in TEXT_FILES:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            problems += [f"{name}, line {n}: private term"
                         for n, line in enumerate(lines, start=1) if pattern.search(line)]
    if (root / ".git").exists() and git(root, "rev-list", "--all", "--max-count=1").strip():
        commit = ""
        for line in git(root, "log", "--all", "-p", "--format=commit %h%n%an %ae%n%B").splitlines():
            if re.fullmatch(r"commit [0-9a-f]{7,}", line):
                commit = line
            elif pattern.search(line) and f"history, {commit}: private term" not in problems:
                problems.append(f"history, {commit}: private term")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--terms", type=Path, help="private word list, kept outside the repo")
    args = parser.parse_args()
    files = public_files(ROOT)
    problems = data_leaks(ROOT, files)
    if args.terms:
        if ROOT in args.terms.resolve().parents:
            raise SystemExit("keep the private word list outside the repo")
        terms = [line.strip() for line in args.terms.read_text(encoding="utf-8-sig").splitlines()]
        terms = [term for term in terms if term and not term.startswith("#")]
        if not terms:
            raise SystemExit("the private word list is empty")
        problems += private_terms(ROOT, files, terms)
    else:
        print("note: no private word list given, so only the data check was run")
    if problems:
        raise SystemExit("\n".join(problems))
    print(f"{len(files)} files scanned, nothing found")


if __name__ == "__main__":
    main()
