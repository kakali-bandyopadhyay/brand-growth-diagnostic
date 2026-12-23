# Decision rules

Work down the list. The flags in `metrics.json` already apply rules 1–3; use the rules to explain them.

## 1. Is there a real change?
`no_clear_change` is true when the 95% range includes zero. Write "no clear change", give the range, and stop, even if the user asks for one driver: no driver, no "our best guess", no sizing, no recommendation to fix something. The useful next step is what would settle it, such as more weeks or a larger panel.

## 2. What is the lead driver?
Only share terms that move **the same way as the share** can be drivers. `lead_drivers` holds the largest one, plus the next if it is at least 80% of its size. If there are two, name both and do not rank them.

## 3. What worked against it?
`material_offsets` holds terms moving the other way, at least 25% of the lead driver's size. Report them as offsets. An offset is never the driver, even when it is the largest number on the page.

*Example:* penetration −8, trips −6, units +10, price +1. Share fell. Lead driver: penetration. Trips is under 80% of it, so it is not named. Units per trip is a material offset.

## 4. How should a price term be read?

| Evidence | Say |
|---|---|
| `mix_not_separable` is true | "Average price per unit fell; price and mix cannot be separated here" |
| Price per unit moved; price per pack size moved less than a quarter as much, in percentage terms | "Consistent with a change in product or pack mix" |
| Both moved the same way | "Average price fell per unit and per ounce." Then note that deals and product mix can still explain it |
| They moved in opposite directions | Report both. Draw no price conclusion |

Judge "a quarter as much" from the published figures by eye, and put no calculated percentage in the memo. If it is close, use the more cautious row. Never write that the brand raised or cut prices.

## 5. Did promotion change?
Set share on deal and discount depth beside the driver, as something that happened at the same time. A brand that lost buyers while its share on deal fell shows **association**. The next test, not this data, would show whether one led to the other.

## 6. Did distribution change?
If sales and panel-observed distribution both fall, write: "availability and demand cannot be told apart here", and name what would settle it: store-level stock or listing data. Above about 95%, do not discuss small moves.

## 7. Private label
Compare private label's share change and lead driver with the focus brand's. Two changes in the same period do not show that households switched. Say "over the same period", not "taken from".

## 8. Sizing
- Benchmark is `self_history` (win back part of the brand's own earlier penetration) or `peer` (reach part of another brand owner's). It comes from the brief, with a reason. "It is the largest brand" is not a reason.
- Always show all three closures (25%, 50%, 75%). They are assumptions, not a forecast; do not pick one as expected.
- **Lead with the percentage of the brand's period 2 panel sales.** Panel dollars are small and easily misread.
- Label it "illustrative, panel-level scenario".
- Give the caveat: `self_history` ignores seasonal differences between the periods; `peer` ignores differences in product type.
- If sizing penetration when penetration is not a lead driver, say so.
- Refused means the memo says why, and what would be needed.

## 9. Recommendation and next test
Tie the recommendation to the lead driver.

| Lead driver | Usual direction |
|---|---|
| Penetration | Win new or lapsed households: reach, visibility, trial, entry packs |
| Trips | Give buyers more reasons and reminders to come back |
| Units per trip | Pack size, multi-buys, range |
| Price | First separate price from mix. Do not recommend a price move from this data alone |

Then name **one** test: what changes, for whom, compared with what, the measure, and the result that would change your mind.
