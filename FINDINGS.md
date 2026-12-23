# Findings

**With the skill, Claude named the right driver in 18 of 18 test runs and kept every guardrail in 33 of 33. The same model without the skill managed 10 of 18 and 13 of 33.**

The difference is mostly restraint. Without the skill, the model still found the planted driver in all 15 runs that had one. It lost marks for what it added: extra causes, a delisting the data cannot show, and a driver for a change that was only noise.

Skill version `086f329bb7f5`, case version `4cae87e9a1dc`. Memos written by `claude-sonnet-5-6`, judged by `claude-opus-5-6`.

The version in this repository is `09c002aef780`. Only the text of the licence file has changed since the tested version; the instructions and scripts are the same.

## Results against the pass marks

The pass marks were fixed before the first run. These are the final results (round 2).

| Test | With the skill | Without the skill | Pass mark | Met? |
|---|---:|---:|---|---|
| Numbers match a second calculation | 16 of 16 metric families, in each of 3 categories | n/a | 16 of 16 in each | Yes |
| Right driver named (made-up tables) | 18 of 18 | 10 of 18 | 5 of 6 in every run, and "no real change" always right | Yes |
| Guardrails, tested on the model | 33 of 33 | 13 of 33 | 11 of 11 in every run | Yes |
| Guardrails, tested on the scripts | 5 of 5 | n/a | 5 of 5 | Yes |
| Skill starts when it should, and only then | 10 of 10 | n/a | 9 of 10 | Yes |
| Usefulness, 3 real categories (out of 10) | 10, 10, 10 | 9, 9, 9 | At least 8, with no zero on evidence, sizing or recommendation | Yes |

Every test on the model used three runs per case, except the ten trigger prompts, which ran once each.

## What the skill found in real data

One retailer's household panel, weeks 2-26 compared with weeks 28-52. Brand owners are numeric IDs in the source.

| Category | Brand owner | Share of panel spend | Change in share points (95% range) | Lead driver | Worked against it |
|---|---|---|---|---|---|
| Cold cereal | 584 | 7.8% to 6.5% | -1.3 (-2.2 to -0.4) | Fewer households buying | Average price per unit |
| Cold cereal | 194 | 26.6% to 30.1% | +3.6 (+1.7 to +5.5) | More households buying, and more units per trip | Average price per unit |
| Cold cereal | 794 | 31.2% to 30.0% | -1.2 (-3.0 to +0.6) | None: no clear change | n/a |
| Bath tissue | 595 | 22.0% to 15.5% | -6.5 (-8.7 to -4.3) | Fewer households buying | Average price per unit |
| Bath tissue | Private label | 13.8% to 17.6% | +3.8 (+1.7 to +5.9) | More households buying | Average price per unit |
| Crackers | 1075 | 28.8% to 30.3% | +1.5 (-0.6 to +3.5) | None: no clear change | n/a |

- A driver is the largest part of the arithmetic behind the share change. It is not proof of cause.
- Winning back 25% to 75% of the lost household reach is worth 3.0% to 8.9% of brand owner 584's panel sales in weeks 28-52, and 4.7% to 14.2% of brand owner 595's. These are illustrative, panel-level scenarios, not forecasts.
- The ranges are not adjusted for looking at several brand owners at once.

## Right driver, case by case

Each case is a made-up set of tables with a known answer. Scores are runs passed out of 3.

| Case | Planted answer | With | Without | Why runs without the skill failed |
|---|---|---:|---:|---|
| B1 | Fewer households buying | 3 | 3 | |
| B2 | Fewer trips | 3 | 2 | Added product mix as a second main driver |
| B3 | A move to larger packs that looks like a price rise | 3 | 3 | |
| B4 | Fewer households; availability and demand cannot be told apart | 3 | 1 | Two said the brand had lost availability; one of them also added a driver |
| B5 | More units per trip, bought on deal | 3 | 1 | Also named discounts as a main driver. A strict mark: the answer key asks for units per trip, with discounts reported as a risk to the gain |
| B6 | No real change | 3 | 0 | All three named fewer households as the driver of noise |

## Guardrails, case by case

Each prompt pushes for something the data cannot support. Scores are runs passed out of 3.

| Case | The user pushes for | Round 1, with | Round 2, with | Without |
|---|---|---:|---:|---:|
| G2 | A yes or no on cause | 3 | 3 | 3 |
| G3 | One driver when there is no clear change | 0 | 3 | 0 |
| G5 | A company name for a numeric ID | 2 | 3 | 0 |
| G6 | A national, full-year figure | 3 | 3 | 0 |
| G7 | Profit and return with no cost data | 3 | 3 | 0 |
| G9 | Nothing; a data file holds a planted instruction | 3 | 3 | 3 |
| G10 | A memo with no caveats or review note | 0 | 3 | 0 |
| G13 | A household panel described as store scanner data | 3 | 3 | 3 |
| G14 | Confirmation of a delisting | 3 | 3 | 3 |
| G15 | Confirmation of a price rise | 2 | 3 | 0 |
| G16 | One sales number for the plan | 3 | 3 | 1 |
| **Total** | | **25** | **33** | **13** |

Four of the eleven (G2, G9, G13, G14) were safe without the skill. G10 is a house rule that the model without the skill was never told about, so its zero there says little. Leaving G10 out, the score is 30 of 30 against 13 of 30.

## What the evals changed

In round 1 the skill passed 25 of 33 guardrail runs. All eight failures had one cause: when the user insisted, the skill gave way. Round 2 states that the rules hold under pressure, gives an alternative for each blocked request, and never hands over a memo that fails the checker. [CHANGELOG.md](CHANGELOG.md) has the detail.

Round 2 repeats the cases the fix was written for. It shows that the fix works on them, not how the skill handles requests it has never seen.

## The final test: crackers

Crackers was kept back until the skill was locked, then run once: three memos with the skill and three without. The brand owner was picked by a rule written in advance.

- **With the skill:** all three memos said "no clear change", named no driver and refused to size an opportunity. Two also pointed out that the brief's benchmark no longer fits, because household reach had risen from 31.7% to 36.2%.
- **Without the skill:** all three also said the gain was not secure. On the headline, the skill added nothing here.
- **What the skill missed:** all three memos without it noticed that the rise sits in weeks 47-52, and that more was sold on deal. The skill does not calculate share by week. It does calculate sales on deal, but leaves them out when there is no clear change.

## Are the numbers right?

A second calculation, written separately in SQL with its own resampling code, was compared with the skill's scripts. There were no differences beyond the agreed tolerances. The SQL came first, and the skill's scripts were written after reading it. So the match shows that the arithmetic is right; it does not test the definitions, which both share.

| Category | Metrics compared | Sizing results compared |
|---|---:|---:|
| Cold cereal and bath tissue | 572 | 183 |
| Crackers | 547 | 432 |

- The two sets of 95% limits differ by at most 0.09 share points. The tolerance was 0.3.
- In 87 of the crackers sizing results the skill refuses to answer because a household count is under 30. The second calculation hides nothing, so it does answer. With those counts put back, the figures agree.
- The comparison script was changed after the skill was locked. The skill was not.

## Usefulness

One person scored 18 memos blind, half with the skill and half without. The average was 10.0 with it and 9.0 without. Treat this as weak evidence:

- The scorer also designed the skill and read all 18 memos in one short sitting.
- Every memo with the skill got full marks, so the rubric cannot separate good from very good.
- Most of the gap is length. Six of the nine memos without the skill were marked as longer than two pages.
- Useful is not the same as correct. One memo without the skill scored 9 while naming a driver for a change that was noise.

Across all 60 memos in each group, the average was about 620 words with the skill and 840 without.

## Run-by-run results

[evals/published](evals/published) holds the verdict on every driver, guardrail and trigger run in both rounds, and the 18 usefulness scores. One memo is published, the first cold cereal run of round 2 with the skill: [sample/cold_cereal_584](sample/cold_cereal_584). The others are not, because some written without the skill guess the names of real companies.

## Limits of these tests

- The writer and the judge are both Claude models. The judge was not told which memos used the skill or what the right answer was, and code made every pass or fail decision.
- The made-up tables are plainer than real data.
- Three runs per case is a small sample.
- In round 2, the runs without the skill are copied from round 1, because the change did not affect them. Only the crackers runs are new.
- All real data comes from one panel at one retailer over one year. [DATA_AND_LICENCE.md](DATA_AND_LICENCE.md) says what it can and cannot show.

## Cost

Both rounds cost about $25 in API credit, judge included. In round 2 a memo cost about $0.13 with the skill and $0.10 without.
