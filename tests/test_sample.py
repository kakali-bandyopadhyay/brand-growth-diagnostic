"""The published sample must stay a true run: made from the published tables, and passing the checker."""
import shutil
import subprocess
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample" / "cold_cereal_584"


def script(name, *args):
    subprocess.run([sys.executable, ROOT / "scripts" / f"{name}.py", *map(str, args)], check=True)


def text(path):
    return path.read_text(encoding="utf-8")


def cells(path, values):
    book = openpyxl.load_workbook(path, data_only=values)
    return {(sheet.title, cell.coordinate): cell.value for sheet in book for row in sheet for cell in row}


def test_sample_can_be_made_again(tmp_path):
    script("metrics", "--data", ROOT / "data" / "derived" / "cold_cereal", "--out", tmp_path)
    script("sizing", "--brief", SAMPLE / "brief.yaml", "--run", tmp_path)
    shutil.copy(SAMPLE / "memo.md", tmp_path)
    script("trace", "--run", tmp_path)   # exits 1 if the memo fails
    script("workbook", "--run", tmp_path)

    for name in ("metrics.json", "checks.json"):
        assert text(tmp_path / name) == text(SAMPLE / name), name
    for values in (True, False):
        assert cells(tmp_path / "diagnostic.xlsx", values) == cells(SAMPLE / "diagnostic.xlsx", values)
