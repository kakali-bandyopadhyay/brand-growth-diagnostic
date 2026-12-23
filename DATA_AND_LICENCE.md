# Data and licence note

## Source

**Complete Journey**, from the `completejourney` R package, version 1.1.1, by Brad Boehmke and Steven M. Mortimer. The data was originally provided by [84.51°](https://www.8451.com/).

- Package: https://github.com/bradleyboehmke/completejourney
- Pinned commit: `5b5d06192b9856edd04e4d405787af2f2e4a1fef`

It covers 2,469 households who shopped often at one retailer, over one year. This project is independent: neither 84.51° nor the package authors have reviewed or endorsed it.

## Licence

**CC0 as declared by the package; not legal advice.**

| Checked on 23 December 2026 | What it says |
|---|---|
| `DESCRIPTION` at the pinned commit | `License: CC0` |
| `DESCRIPTION` on the main branch | Same file |
| `DESCRIPTION` in the CRAN release, read from CRAN's GitHub mirror | `License: CC0`, version 1.1.1, published 26 November 2025 |
| Separate licence file in the package repository | None found |

The CC0 statement comes from the package authors. This project has not found a separate licence statement from 84.51° for this dataset. For that reason it publishes only aggregated tables, hosts none of the source files, and credits both.

The [MIT licence](LICENSE) in this repository covers the code and the skill. It does not cover the source data.

## What is and is not in this repository

| In the repository | Not in the repository |
|---|---|
| Totals by brand owner and period, and by brand owner and week (`data/derived/`) | The source files |
| Metrics calculated from those totals (`outputs/`, `sample/`) | Any row for a single household or shopping trip |
| Made-up tables for testing (`evals/inputs/`), which describe no real brand | Household demographics, which are not used at all |

**Small groups are hidden.** A figure based on fewer than 30 buying households is left blank. Other figures are blanked too where a hidden one could be worked out by subtraction. An audit runs before any table is written, and a scan of the repository runs in CI.

## Rebuild the tables

Needs Python 3.11 or later, about 40 MB of downloads and about 5 GB of free memory. Run from the repository folder, after `pip install -r requirements.txt`:

```
python scripts/fetch_data.py
python scripts/build_cache.py --category "COLD CEREAL"
python scripts/prepare.py --category "COLD CEREAL"
```

`fetch_data.py` downloads three files from the pinned commit and stops if a SHA-256 hash or row count differs. The other two categories are `BATH TISSUES` and `CRACKERS/MISC BKD FD`. A rebuild from a fresh download on 23 December 2026 matched the committed tables for all three categories exactly.

## What the data can and cannot show

| Limit | What this project does about it |
|---|---|
| Frequent shoppers at one retailer, not all shoppers | Says "of panel households", and never scales to a market |
| Brand owners are numeric IDs | Keeps the ID and never guesses the company |
| One year | Compares weeks 2-26 with weeks 28-52. Season cannot be separated from trend |
| Weeks 1, 27 and 53 | Leaves them out. Week 1 is partial, and dropping the other two keeps two equal 25-week periods |
| Purchases only | Cannot tell a product nobody bought from one that was not on the shelf, so never claims a delisting or stockout |
| No cost data | No profit or return on investment |
| No experiment | Shows what moved together, not what caused it |

The 95% ranges cover which households happen to be in the panel. They do not show whether the panel represents the wider market.
