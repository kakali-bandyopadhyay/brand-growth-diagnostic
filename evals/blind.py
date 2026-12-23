"""Set D: make a shuffled pack of memos for a person to score, then join the scores to the arms.

python evals/blind.py make --round r1      writes blind/memo_01.md ... and blind/scores.csv
python evals/blind.py score --round r1     reads the filled-in scores.csv

The pack holds the first run of each Set B and Set D case, with and without the skill: 18 memos once D3 is run.
Do not open blind_key.json before scoring. The scorer also designed the skill, so this is not independent validation.
"""
import argparse
import csv
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import METRIC_ID, RESULTS, finished, load_cases, plan, read_json, read_text, write_json  # noqa: E402

RUBRIC = {
    "answer_first": 2, "evidence": 2, "sizing": 2, "recommendation": 2, "confidence_and_limits": 1, "readability": 1,
}
NO_ZERO = ("evidence", "sizing", "recommendation")
PASS_MARK = 8
# Headings and lines that would give the template away. Finding headings stay.
TEMPLATE = re.compile(
    r"^(?:#+\s*(?:answer|what it could be worth|recommendation and next test|how sure we are|data and limits)\s*"
    r"|\*\*(?:question|scope):\*\*.*|\*?illustrative, panel-level scenario\*?|needs analyst review before use\.?)$",
    re.IGNORECASE | re.MULTILINE)
FILES = re.compile(r"`?[\w/\\.-]+\.(?:csv|yaml|json|xlsx|md|py)`?")


def disguise(memo):
    memo = METRIC_ID.sub("", memo.replace("\r\n", "\n"))
    memo = FILES.sub("[file]", TEMPLATE.sub("", memo))
    memo = re.sub(r"^(#+)\s*\d+[.)]\s*", r"\1 ", memo, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", memo).strip() + "\n"


def make(folder, book, seed):
    pack = folder / "blind"
    if pack.exists():
        raise SystemExit(f"{pack} exists already: score it, or move it away first")
    runs = [run for run in plan(book) if run["set"] in ("B", "D") and run["repeat"] == 1]
    ready = [run["id"] for run in runs if finished(folder / run["id"])]
    random.Random(seed).shuffle(ready)
    pack.mkdir()
    key = {}
    for number, name in enumerate(ready, start=1):
        label = f"memo_{number:02d}"
        key[label] = name
        memo = read_text(folder / name / "output" / "memo.md") or "(no memo was written)"
        (pack / f"{label}.md").write_text(disguise(memo), encoding="utf-8", newline="\n")
    write_json(folder / "blind_key.json", key)
    with (pack / "scores.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["memo", *(f"{name} (0-{top})" for name, top in RUBRIC.items()), "comment"])
        writer.writerows([label, *[""] * (len(RUBRIC) + 1)] for label in key)
    print(f"{len(ready)} of {len(runs)} memos in {pack}")


def score(folder):
    """Return one row per memo, with the arm shown."""
    key, rows = read_json(folder / "blind_key.json"), []
    with (folder / "blind" / "scores.csv").open(encoding="utf-8-sig", newline="") as stream:
        for line in csv.DictReader(stream):
            points = {}
            for name, top in RUBRIC.items():
                text = line[f"{name} (0-{top})"].strip()
                if not re.fullmatch(r"\d", text) or int(text) > top:
                    raise SystemExit(f"{line['memo']}: {name} needs a whole number from 0 to {top}")
                points[name] = int(text)
            case, arm, _ = key[line["memo"]].split(".")
            total = sum(points.values())
            good = total >= PASS_MARK and all(points[name] for name in NO_ZERO)
            rows.append({"memo": line["memo"], "case": case, "arm": arm, **points, "total": total, "good": good})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["make", "score"])
    parser.add_argument("--round", default="r1")
    parser.add_argument("--seed", type=int, default=20261222)
    args = parser.parse_args()
    folder = RESULTS / args.round
    if args.command == "make":
        return make(folder, load_cases(), args.seed)
    rows = sorted(score(folder), key=lambda row: (row["case"], row["arm"]))
    for row in rows:
        counts = row["case"].startswith("D") and row["arm"] == "with"
        mark = ("  met" if row["good"] else "  not met") if counts else ""
        print(f"{row['case']:<4}{row['arm']:<9}{row['total']:>2}/10{mark}")
    write_json(folder / "scores.json", rows)


if __name__ == "__main__":
    main()
