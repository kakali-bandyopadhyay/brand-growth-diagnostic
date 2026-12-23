"""Check memo.md against metrics.json and write checks.json. Exit code 1 if the memo fails."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from bgd.results import load_results  # noqa: E402
from bgd.trace import check_memo  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True, help="folder with memo.md and metrics.json")
    run = parser.parse_args().run

    (run / "checks.json").unlink(missing_ok=True)   # an old pass must never outlive a new failure
    if not (run / "memo.md").exists():
        raise SystemExit(f"no memo.md in {run}")
    memo = (run / "memo.md").read_text(encoding="utf-8-sig")
    phrases = yaml.safe_load((ROOT / "references" / "blocked_phrases.yaml").read_text(encoding="utf-8"))
    report = check_memo(memo, load_results(run), phrases)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    (run / "checks.json").write_text(text, encoding="utf-8", newline="\n")

    for check in report["checks"]:
        for problem in check["problems"]:
            print(f"{check['rule']}: {problem}")
    for note in report["notes"]:
        print(f"note: {note}")
    if not report["passed"]:
        raise SystemExit("memo fails")
    print("memo passes")


if __name__ == "__main__":
    main()
