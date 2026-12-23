# Definitions

## Tables

Period is 1 (earlier) or 2 (later). Rows named `CATEGORY_TOTAL` are counted from the source, not added up from brands, because households buy several brands. A blank means suppressed or not available; it never means zero.

| Table | Fields |
|---|---|
| `brand_period.csv` | period, category, product_type (`ALL` or one type), brand_owner, private_label, value, units, buying_households, value_on_deal, regular_value_on_deal, display_value, mailer_value, value_with_size, volume_with_size, panel_distribution |
| `brand_week.csv` | week, category, brand_owner, value, buying_households. For the trend only |
| `household_period.csv` | period, brand_owner, active_households, buying_households, trips, units, value, gained_households, gained_value, lost_households, retained_households |
| `share_range.csv` | brand_owner, share_change, low, high, confidence, resamples, seed |

## Metrics

| Metric | Meaning |
|---|---|
| Active households | Panel households that bought anything at all in the period |
| Share | Brand value ÷ category value |
| Penetration | Buying households ÷ active households |
| Trips per buying household | How often buyers bought |
| Units per trip | How much they bought each time |
| Price per unit | Value ÷ units. An average: it moves with price, deals **and** product or pack mix |
| Price per pack size | Value ÷ ounces, for items with a usable weight. Left out when over 10% of value has none |
| Growth terms | Active households, penetration, trips, units per trip, price: 100 × log change. They add up to value growth |
| Share terms | The brand's growth term minus the category's. Active households cancel out. The four terms add up to the log change in share. **They are not share points**; call them contributions |
| Gained / lost / retained households | Bought in period 2 only / period 1 only / both |
| Share on deal | Value bought at a retailer discount ÷ value |
| Discount depth | Average discount on items bought on deal |
| Display / mailer share | Value bought while the item was on display / in the mailer ÷ value |
| Panel-observed distribution | Category spend in stores where the panel bought the brand ÷ all category spend. Weighted by panel spend, not store sales. Close to its ceiling for large brands, so small moves mean little |
| Velocity proxy | Value per point of panel-observed distribution |
| Penetration gap | Sizing only: benchmark penetration minus the brand's period 2 penetration |
| Spend per gained household | Sizing only: gained value ÷ gained households |
| Extra households, sizing value, sizing % | Sizing only, for 25%, 50% and 75% of the gap: gap × closure × active households in period 2; × spend per gained household; ÷ the brand's period 2 value |
| Share range | 95% range for the share change, from resampling households. Covers who happens to be in the panel; not whether the panel represents the market |

If `household_period.csv` is missing, growth has two terms only: total units and average price.

`display` is the only text a memo may use for a number. In `flags`, `no_clear_change` is empty when there is no range to test: describe the change and claim nothing more.

## Suppression

Any figure based on fewer than 30 buying households is blank. Other figures are blanked where the small one could be found by subtraction. Very small brand owners may be left out of the category; then say only that published brand owners cover over 99% of category panel spend.
