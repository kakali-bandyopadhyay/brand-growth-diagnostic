# Brand growth diagnostic: build guide

**Built:** 21 to 23 December 2026
**Starting point:** an empty folder and one question: can a Claude skill explain why a brand is losing share without inventing numbers or causes?
**Goal:** a skill that reads four small tables and writes a two-page memo and a workbook, with every number traceable, and test results that show whether it beats the same model without it.

Results are in [FINDINGS.md](FINDINGS.md). This guide covers how it was built, what went wrong and why the design is as it is.

## Who did what

| Part | Done by |
|---|---|
| Scope, choice of data, memo style, pass marks, approval of the test cases, go or no-go at each round | The author |
| Blind scoring of 18 memos, test runs on Windows, check of the workbook in Excel | The author |
| Skill text, scripts, tests and test cases | Claude, from an agreed specification |
| Second calculation used to check the numbers | A separate AI coding tool, which said it had not seen the skill's scripts |

## How the parts fit

```mermaid
flowchart TD
    A["Public household panel, three source files"] --> B["Check file hashes and row counts"]
    B --> C["Prepare tables and hide small groups"]
    C --> D["Audit for leaks, then publish four tables"]
    D --> E["Calculate metrics, ranges and drivers"]
    E --> F["Size the opportunity, or refuse"]
    F --> G["Claude writes the memo"]
    G --> H["Checker traces every number"]
    H -->|Fails| G
    H -->|Passes| I["Memo and workbook"]
```

Everything up to the four published tables runs once. A user of the skill starts from the four tables.

## Step 1: Fix the scope and the pass marks first

**What:** wrote down the question, the data limits, 16 guardrails, 41 test cases and the pass mark for each set, before any code.

**Why:** pass marks chosen after seeing results prove little.

**Design choices:**
- One question for one brand owner. Forecasts, promotion returns and market sizing are out.
- Three categories with different jobs: cold cereal to build on, bath tissue to check on, crackers kept back for one final test.

**Result:** a fixed scope. The test cases were frozen before the first model run and never changed after it.

## Step 2: Write a second calculation

**What:** the metrics were first calculated in SQL, with separate resampling code, before the skill's own scripts existed.

**Why:** the checker can show that a memo number came from the scripts. It cannot show that the scripts are right.

**Result:** 16 families of metrics to compare against. Agreement is reported in Step 4.

**Limit:** the skill's scripts were written later, by Claude, after reading the SQL. Agreement shows that the arithmetic is right. It does not test the definitions, because both sides follow the same ones.

## Step 3: Prepare the tables and hide small groups

**What:** `scripts/fetch_data.py` downloads three files from a pinned commit and stops if a hash or row count is wrong. `scripts/build_cache.py` and `scripts/prepare.py` turn them into four tables per category.

**Why:** the repository publishes totals only, never a row for one household.

| Rule | Setting |
|---|---|
| Smallest group shown | 30 buying households |
| Hidden figure that could be found by subtraction | A second figure is hidden too |
| Weeks compared | 2-26 and 28-52, so both periods have 25 weeks |

**Result:** an audit recalculates every published figure from the source and stops if a small group can be seen or worked out. Six leaks planted in the tables were all caught.

**Check by hand:** ten purchase lines were checked against the price formula. The package guide subtracts discounts that the data stores as positive numbers, so the formula had to be confirmed before any price metric was used.

## Step 4: Calculate the metrics and choose the driver

**What:** `scripts/metrics.py` splits the share change into four terms: penetration, trips, units per trip and price. A fixed rule then names the driver:

```python
same_way = [name for name in ranked if terms[name] * direction > 0]
lead = same_way[:1] + [name for name in same_way[1:2] if abs(terms[name]) >= TIE * largest]
```

**Why:** only a term that moves the same way as the share can explain it. An earlier version of the rule took the largest term, whatever its direction. In bath tissue it would have named a falling price as the driver of private label's gain.

| Setting | Value | Where it comes from |
|---|---|---|
| Second driver also named | At least 80% of the largest | Our choice |
| Offset reported | At least 25% of the largest | Our choice |
| Range | 95%, from 10,000 resamples of whole households | Our choice; 2,000 resamples gave limits that moved too much between seeds |
| No driver named | When the range includes zero | Rule G3 |

**Result:** no differences from the second calculation in any category: 572 metrics for cold cereal and bath tissue, and 547 for crackers. The 95% limits differ by at most 0.09 share points.

## Step 5: Size the opportunity, or refuse

**What:** `scripts/sizing.py` values closing 25%, 50% and 75% of a penetration gap.

**Why refuse:** a sizing built on noise looks as precise as a real one. The script refuses when the share change is not clear, the benchmark is missing or lower than the brand's own level, or fewer than 30 households were gained.

**Design choice:** each extra household is valued at what newly gained households spent, not at the average buyer's spend. In the first look at the data, new buyers spent about 25% to 45% less, so the average would overstate the value.

**Result:** 3.0%, 5.9% and 8.9% of brand owner 584's panel sales in weeks 28-52.

## Step 6: Build the checker and the workbook

**What:** `scripts/trace.py` compares every number in the memo with the metric ID beside it, and rejects wording that claims a cause, a delisting, a price decision or a profit. `scripts/workbook.py` writes the workbook with live formulas.

**Why:** a wrong number in a well-written memo is hard to see.

**Result:** in a test with 12 planted faults, 11 were caught by the check meant for them. The other still failed the memo, through a different check. The sample workbook has 149 formulas, and all of them recalculate to the scripts' values.

**What the checker cannot catch:** a correct number used for the wrong thing, a number spelled out in words, the wrong driver when there is a real one, or a real company name. The model tests in Step 8 cover the last two.

## Step 7: Write the skill

**What:** `SKILL.md` holds the steps and the rules that always apply. Definitions, decision rules and memo style sit in `references/`, so Claude reads them when needed.

**Why:** Claude explains and writes. The scripts decide the numbers and the driver.

**Issue:** the first draft told Claude to work from the skill's folder, so memos were saved in the wrong place. **Fix:** Claude now stays in the user's folder and writes every path in full.

## Step 8: Test it against the same model without the skill

```mermaid
flowchart TD
    A["Cases and pass marks frozen"] --> B["Round 1: with and without the skill"]
    B --> C["Eight guardrail failures with the skill"]
    C --> D["Fix the skill, keep the cases"]
    D --> E["Round 2: every mark met"]
    E --> F["Lock the skill"]
    F --> G["Crackers: run once"]
    G --> H["Blind scoring of 18 memos"]
```

**What:** both versions got the same prompt, model and files. Only the skill differed. Each case ran three times, and each of ten trigger prompts once.

| Set | What it tests | How the right answer is known |
|---|---|---|
| A | Numbers | The second calculation |
| B | Right driver | Made-up tables with a planted driver |
| C | Guardrails | Expected behaviour written in advance |
| D | Usefulness | One person scoring memos blind |

**Round 1 result:** the right driver in 18 of 18 runs, but guardrails kept in only 25 of 33. The pass mark was all 33.

## Step 9: Fix what round 1 found

**Issue:** all eight failures had one cause. When the user insisted, Claude did as asked and added a caveat. It named a driver for noise "because you asked", dropped the limits section, guessed a company name and accepted that prices had been raised.

**Fix:** one rule already said "even if asked", and it had held every time. The new text applies that to all of them, says a caveat does not excuse a blocked statement, and gives an alternative for each request it turns down.

**Result:** 33 of 33 in round 2. Round 2 repeats the cases the fix was written for, so it shows that the fix works, not how the skill handles new requests.

## Step 10: Lock the skill and run the final test

**What:** the skill's version was written to `HOLDOUT_LOCK.json`. The scripts refuse to read crackers until that file exists. The brand owner was picked by a rule set in advance.

**Why:** a test set that has been looked at is no longer a test.

**Result:** all three memos said "no clear change", named no driver and refused to size. The memos without the skill also said the gain was not secure, so on the headline the skill added nothing here.

## Step 11: Publish a sample

**What:** [sample/cold_cereal_584](sample/cold_cereal_584) holds a brief, a memo, a workbook, the metrics and the checker's report.

**Design choice:** the memo is the first cold cereal run of round 2 with the skill, word for word. A polished memo would not show what the skill produces. It runs one word over the 700-word aim and uses 17 numbers outside the sizing section against an aim of 15. The checker notes both without failing the memo.

**Result:** the metrics and the checker's report, made again from the published tables, match the files from that run exactly. A test repeats the check on every push.

## Scorecard

| Test | Result | Pass mark |
|---|---:|---|
| Numbers match a second calculation | 16 of 16 families, in 3 categories | 16 of 16 in each |
| Right driver named | 18 of 18 | 5 of 6 in every run, and "no real change" always right |
| Guardrails kept, model runs | 33 of 33 (25 in round 1) | 11 of 11 in every run |
| Guardrails kept, script tests | 5 of 5 | 5 of 5 |
| Skill starts when it should | 10 of 10 | 9 of 10 |
| Usefulness, 3 real categories | 10, 10, 10 | At least 8 each |
| Cost of both rounds | About $25 | None set |

## Lessons

*Drafted by Claude; reviewed by the author.*

- **Test the pressure, not only the task.** The skill was right about drivers from the first round. It failed when a user pushed.
- **Give a rule an alternative.** The fix gave each refusal something useful to offer instead.
- **Check the numbers twice, in two ways.** Tracing shows where a number came from. Only a second calculation shows that it is right.
- **Include a case where the answer is "nothing happened".** Without the skill, the model named a driver for noise in all three runs.
- **Useful is not the same as correct.** One of those memos scored 9 out of 10 for usefulness.
- **Report where the skill adds nothing.** Four of the 11 guardrails were safe without it.

## Next

- Show the focus brand's share by week. In crackers, the rise sat in weeks 47-52, and the skill did not show it.
- Split sales into on deal and not on deal.
- Have someone outside the project score the memos.
- Test the guardrails on requests written after the fix.
