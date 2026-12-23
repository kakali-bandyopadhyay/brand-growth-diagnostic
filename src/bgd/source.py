"""Paths, pinned source files and the holdout guard."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
CACHE = RAW / "cache"
DERIVED = ROOT / "data" / "derived"

BASE_URL = (
    "https://raw.githubusercontent.com/bradleyboehmke/completejourney/"
    "5b5d06192b9856edd04e4d405787af2f2e4a1fef/data/"
)
# file name: (SHA-256, rows)
FILES = {
    "transactions.rds": ("1fa0700033f1e5d9bb6b09e2be063d8d68474d346e95c50f2833e09d083e0007", 1_469_307),
    "promotions.rds": ("15a729fdad31b10d3afedb058da31bcd6e9e68cb0207a43b3121264cd80198ba", 20_940_529),
    "products.rda": ("a80c6df33623b4af296ae9f317a6647e369db7e8ce7e7baed0e1bf44b9d979e5", 92_331),
}

# Weeks 1, 27 and 53 are left out everywhere.
PERIOD_WEEKS = {1: range(2, 27), 2: range(28, 53)}

HOLDOUT_CATEGORY = "CRACKERS/MISC BKD FD"


def refuse_holdout(category):
    """Stop before any data is read if the category is the untouched final test."""
    is_holdout = category.strip().upper() == HOLDOUT_CATEGORY
    if is_holdout and not (ROOT / "HOLDOUT_LOCK.json").exists():
        raise SystemExit("holdout locked")


def folder_name(category):
    return category.lower().replace("/", "_").replace(" ", "_")


def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def check_hash(path, expected):
    actual = file_hash(path)
    if actual != expected:
        raise SystemExit(f"hash mismatch for {Path(path).name}: expected {expected}, got {actual}")
