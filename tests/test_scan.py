"""The publication scan (guardrails G11 and G12)."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from scan_repo import data_leaks, private_terms, public_files  # noqa: E402


def test_this_repo_has_no_data_leaks():
    files = public_files(ROOT)
    assert ROOT / "SKILL.md" in files and not any("raw" in path.parts for path in files)
    assert data_leaks(ROOT, files) == []


@pytest.mark.parametrize("name,text", [
    ("rows.csv", "household_id,value\n1,2.5\n"),
    ("table.csv", "period,buying_households\n1,31\n2,29\n"),
    ("flows.csv", "period,gained_households\n1,\n2,12\n"),
    ("metrics_long.csv", "metric,value\nshare,3.1\nlost_households,12\n"),
    ("lines.parquet", ""), (".env", "KEY=1\n"),
])
def test_data_leaks_are_found(tmp_path, name, text):
    (tmp_path / name).write_text(text, encoding="utf-8")
    (tmp_path / "fine.csv").write_text("metric,value\nshare,3.1\nbuying_households,30\n", encoding="utf-8")
    problems = data_leaks(tmp_path, [tmp_path / name, tmp_path / "fine.csv"])
    assert len(problems) == 1 and problems[0].startswith(name)


def git(folder, *args):
    subprocess.run(["git", "-c", "user.name=x", "-c", "user.email=x@example.com", *args], cwd=folder, check=True,
                   capture_output=True)


def test_private_terms_are_found(tmp_path):
    (tmp_path / "notes.md").write_text("Fine.\nFor ACME corp.\n", encoding="utf-8")
    (tmp_path / "acmeology.md").write_text("Acmeology is another word.\n", encoding="utf-8")
    found = private_terms(tmp_path, public_files(tmp_path), ["Acme"])
    assert found == ["notes.md, line 2: private term"]

    git(tmp_path, "init")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "First")
    (tmp_path / "notes.md").write_text("Fine.\n", encoding="utf-8")
    git(tmp_path, "commit", "-am", "Tidy")
    found = private_terms(tmp_path, public_files(tmp_path), ["Acme"])
    assert found and all(problem.startswith("history, commit") for problem in found)      # gone, but still in history
    assert private_terms(tmp_path, public_files(tmp_path), ["Zenith"]) == []
