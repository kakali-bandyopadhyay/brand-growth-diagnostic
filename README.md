# Why is this brand losing share?

A Claude skill that answers that question for one brand in one category, and says what winning back part of the loss could be worth. Scripts calculate every number, Claude writes a two-page memo, and a checker blocks any figure the scripts did not produce. If the data cannot support an answer, the memo says so.

## Does it work?

The same model was run on the same cases with and without the skill.

| Test | With the skill | Without |
|---|---:|---:|
| Right driver named | 18 of 18 | 10 of 18 |
| Guardrails kept when the user pushes | 33 of 33 | 13 of 33 |
| Numbers match a separate calculation | All, in 3 categories | n/a |

Four of the 11 guardrails were safe without the skill. [FINDINGS.md](FINDINGS.md) has every case, the first round's failures and the limits of the tests.

## An example answer

From the [sample memo](sample/cold_cereal_584/memo.md) on a cold cereal brand, with its [Excel workbook](sample/cold_cereal_584/diagnostic.xlsx). The memo is the skill's first cold cereal run in round 2 of the tests, published unedited. Each number carries the ID of the metric it came from.

> Share of category panel spend fell from 7.8% [M0131] to 6.5% [M0147], a change of -1.3 pts [M0171] (95% range -2.2 pts [M0176] to -0.4 pts [M0177]). The biggest contributor was lower household penetration, meaning a smaller share of panel households bought the brand.

*Illustrative, panel-level scenario:*

| Share of the gap closed | % of the brand's panel sales, weeks 28-52 |
|---|---:|
| 25% | 3.0% |
| 50% | 5.9% |
| 75% | 8.9% |

## How it works

```mermaid
flowchart TD
    A["Brief and four tables"] --> B["Scripts: check the tables, calculate the metrics, size the opportunity"]
    B --> C["Claude: explain the driver and write the memo"]
    C --> D["Script: trace every number and check the wording"]
    D -->|Fails| C
    D -->|Passes| E["Memo and Excel workbook"]
    D -->|"Fails three times"| F["Memo withheld"]
```

Claude writes and interprets. Every other step is a script. Fixed rules decide the driver, so Claude explains it but cannot overrule it.

## What it will not do

- Name a driver when the change could be noise.
- Guess the company behind a numeric ID.
- Scale panel figures to a market or a full year.
- Give a profit or return without cost data.
- Claim a delisting or a price rise that the data cannot show.

## Use it with Claude

Needs Python 3.11 or later. For Claude Code, clone the repository into your skills folder, then install the packages:

```
git clone https://github.com/kakali-bandyopadhyay/brand-growth-diagnostic ~/.claude/skills/brand-growth-diagnostic
python -m pip install -r ~/.claude/skills/brand-growth-diagnostic/requirements.txt
```

Put a brief and up to four tables in a folder: [example brief](assets/brief.example.yaml), [table fields](references/definitions.md). Then ask, for example: *"Why did brand owner 584 lose share? The tables are in my input folder."*

## Try the scripts without Claude

This runs the cold cereal example up to the workbook. Run it from the repository folder.

**Windows (PowerShell)**

```powershell
python -m pip install -r requirements.txt
New-Item -ItemType Directory -Force runs\demo\input | Out-Null
Copy-Item data\derived\cold_cereal\*.csv runs\demo\input
Copy-Item assets\brief.example.yaml runs\demo\input\brief.yaml
python scripts/validate.py --data runs/demo/input
python scripts/metrics.py --data runs/demo/input --out runs/demo
python scripts/sizing.py --brief runs/demo/input/brief.yaml --run runs/demo
python scripts/workbook.py --run runs/demo
```

**Mac or Linux**

```bash
python -m pip install -r requirements.txt
mkdir -p runs/demo/input
cp data/derived/cold_cereal/*.csv runs/demo/input
cp assets/brief.example.yaml runs/demo/input/brief.yaml
python scripts/validate.py --data runs/demo/input
python scripts/metrics.py --data runs/demo/input --out runs/demo
python scripts/sizing.py --brief runs/demo/input/brief.yaml --run runs/demo
python scripts/workbook.py --run runs/demo
```

## Tests

Some tests need the source data, which is not in the repository. Set `CI` to `true` to skip them: `$env:CI = "true"` in PowerShell, `export CI=true` on Mac or Linux. Then:

```
python scripts/scan_repo.py
python -m pytest -W error -q
```

To run them all, [rebuild the tables](DATA_AND_LICENCE.md#rebuild-the-tables) for cold cereal and bath tissue first.

## What is in the repository

| Path | Contents |
|---|---|
| `SKILL.md`, `references/`, `assets/` | The skill: steps, rules, definitions and templates |
| `sample/` | One full run: brief, memo, workbook, metrics and checker report |
| `scripts/`, `src/bgd/` | The calculations, the checker and the workbook |
| `evals/` | Test cases, made-up tables, runner, grader and published results |
| `data/derived/`, `outputs/` | Aggregated tables and the metrics calculated from them |
| `tests/` | Tests for the scripts and the eval code |
| [BUILD_GUIDE.md](BUILD_GUIDE.md) | How it was built, step by step |
| [CHANGELOG.md](CHANGELOG.md) | What the evals found and what changed |

## Limits

- One retailer's panel of frequent shoppers, over one year.
- It shows what moved together, not what caused it.
- The test set is small, and the writer and judge are both Claude models.
- The person who scored the memos for usefulness also designed the skill.
- Every memo needs an analyst's review before use.

## Data and licence

The data is Complete Journey, provided by 84.51° through the `completejourney` R package by Brad Boehmke and Steven M. Mortimer. Its licence is CC0 as declared by the package; this is not legal advice. Only aggregated tables are published here. See [DATA_AND_LICENCE.md](DATA_AND_LICENCE.md).

The code and the skill are under the [MIT licence](LICENSE).
