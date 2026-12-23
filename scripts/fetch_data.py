"""Download the pinned source files and check them. Files already correct are skipped."""
import sys
import urllib.request
from pathlib import Path

import pyreadr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bgd.source import BASE_URL, FILES, RAW, check_hash, file_hash  # noqa: E402


def fetch(name, expected_hash, expected_rows):
    path = RAW / name
    if path.exists() and file_hash(path) == expected_hash:
        print(f"{name}: already correct, skipped")
        return
    urllib.request.urlretrieve(BASE_URL + name, path)
    check_hash(path, expected_hash)
    rows = len(next(iter(pyreadr.read_r(str(path)).values())))
    if rows != expected_rows:
        raise SystemExit(f"{name}: expected {expected_rows} rows, got {rows}")
    print(f"{name}: downloaded, hash and {rows:,} rows correct")


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    for name, (expected_hash, expected_rows) in FILES.items():
        fetch(name, expected_hash, expected_rows)


if __name__ == "__main__":
    main()
