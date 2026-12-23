"""Build diagnostic.xlsx: the decomposition and sizing as live formulas, checked against metrics.json.

Every formula is stored with the value the scripts calculated, so previews that do not
recalculate still show the right figure.
"""
import xlsxwriter
from xlsxwriter.utility import xl_rowcol_to_cell as cell

from bgd.metrics import BASIC_TERMS, HOUSEHOLD_TERMS
from bgd.results import active_households, values_of
from bgd.sizing import CLOSURES
from bgd.suppress import TOTAL

FONT = "Calibri"
HEADER_FILL = "#1F3864"
INPUT_BLUE = "#0000FF"

COUNT, MONEY, RATE, PERCENT, TERM = "#,##0", "$#,##0.00", "0.00", "0.0%", "+0.0;-0.0;0.0"
INPUTS = ["value", "units", "buying_households", "trips"]
# level: (numerator, denominator, number format)
LEVELS = {
    "penetration": ("buying_households", "active_households", PERCENT),
    "trips_per_hh": ("trips", "buying_households", RATE),
    "units_per_trip": ("units", "trips", RATE),
    "price_per_unit": ("value", "units", MONEY),
}
TITLES = {
    "value": "Value ($)", "units": "Units", "buying_households": "Buying households", "trips": "Trips",
    "active_households": "Active households", "penetration": "Penetration",
    "trips_per_hh": "Trips per buying household", "units_per_trip": "Units per trip",
    "price_per_unit": "Price per unit ($)",
}
TERM_TITLES = {"penetration": "Penetration", "trips": "Trips", "units": "Units per trip", "price": "Price",
               "total_units": "Total units"}


class Book:
    """A workbook in one font, with the few cell styles this file needs."""

    def __init__(self, path):
        self.file = xlsxwriter.Workbook(path)
        self.file.formats[0].set_font_name(FONT)
        self.styles = {}

    def style(self, **options):
        key = tuple(sorted(options.items()))
        if key not in self.styles:
            self.styles[key] = self.file.add_format({"font_name": FONT, "font_size": 11, **options})
        return self.styles[key]

    def header(self, page, row, titles, labels):
        """White on dark. The first `labels` titles sit left, the rest right, over their figures."""
        for column, title in enumerate(titles):
            page.write_string(row, column, title, self.style(
                bold=True, font_color="#FFFFFF", bg_color=HEADER_FILL, text_wrap=True, valign="top",
                align="left" if column < labels else "right"))

    def sheet(self, name, title, note, widths):
        page = self.file.add_worksheet(name)
        page.hide_gridlines(2)
        page.set_landscape()
        page.fit_to_pages(1, 0)
        for column, width in enumerate(widths):
            page.set_column(column, column, width)
        page.write_string(0, 0, title, self.style(bold=True, font_size=14))
        page.write_string(1, 0, note, self.style(italic=True, font_color="#595959"))
        return page


def build_workbook(path, results):
    if "sizing" not in results:
        raise SystemExit("metrics.json holds no brief: run sizing.py first")
    values = values_of(results)
    has_households = ("2", TOTAL, "penetration") in values
    owners = [TOTAL] + [owner for owner in dict.fromkeys(e["brand_owner"] for e in results["metrics"])
                        if owner != TOTAL]
    book = Book(path)
    _summary(book, results, values)
    # The assumptions come before the sheets that use them.
    places = _assumptions(book, results)
    inputs = _inputs(book, values, owners, has_households)
    _decomposition(book, values, owners, inputs, has_households)
    if not results["sizing"]["refused"]:
        _sizing(book, results, values, inputs, places)
    _metrics(book, results)
    book.file.close()


def _summary(book, results, values):
    brief, sizing = results["brief"], results["sizing"]
    focus = brief["focus_brand_owner"]
    flags = results["flags"][focus]
    shown = {(e["period"], e["brand_owner"], e["metric"]): f"{e['display']} [{e['id']}]" for e in results["metrics"]}
    clear = {None: "Not known: no range supplied", True: "No clear change (range includes zero)",
             False: "Clear change (range excludes zero)"}[flags["no_clear_change"]]
    page = book.sheet("Summary", f"Brand growth diagnostic: brand owner {focus}",
                      "Association only, not cause. Panel households, not the market. Needs analyst review before use.",
                      [34, 95])
    lines = [
        ("Question", brief["question"]), ("Category", brief["category"]),
        ("Period 1", brief["period_1"]), ("Period 2", brief["period_2"]), ("Data source", brief["data_source"]),
        ("Share, period 1", shown["1", focus, "share"]), ("Share, period 2", shown["2", focus, "share"]),
        ("Share change", shown["change", focus, "share_change"]),
    ]
    if ("change", focus, "share_low") in shown:
        lines.append(("95% range", f"{shown['change', focus, 'share_low']} to {shown['change', focus, 'share_high']}"))
    lines += [
        ("Is the change clear?", clear),
        ("Lead driver", ", ".join(TERM_TITLES[name] for name in flags["lead_drivers"]) or "None named"),
        ("Material offsets", ", ".join(TERM_TITLES[name] for name in flags["material_offsets"]) or "None"),
        ("Price and mix", "Cannot be separated here" if flags["mix_not_separable"] else "See price per pack size"),
        ("Sizing", f"Refused: {sizing['refused']}" if sizing["refused"] else sizing["label"].capitalize()),
        ("How to read this file", "Blue figures are inputs from the panel tables or assumptions. "
                                  "Black figures are live formulas."),
    ]
    book.header(page, 3, ["Item", "Detail"], 2)
    for row, (name, detail) in enumerate(lines, start=4):
        page.write_string(row, 0, name, book.style(bold=True, valign="top"))
        page.write_string(row, 1, detail, book.style(text_wrap=True, valign="top"))


def _assumptions(book, results):
    """Return the cell address of each closure."""
    sizing = results["sizing"]
    page = book.sheet("Assumptions", "Assumptions",
                      "Change the blue closures to test other scenarios; the Sizing sheet follows.", [34, 95])
    book.header(page, 3, ["Assumption", "Setting"], 2)
    places, row = {}, 4
    if sizing["refused"]:
        page.write_string(row, 0, "Sizing refused", book.style(bold=True))
        page.write_string(row, 1, sizing["refused"], book.style(text_wrap=True))
        return places
    for closure in CLOSURES:
        page.write_string(row, 0, f"Gap closed, scenario {len(places) + 1}", book.style(bold=True))
        page.write_number(row, 1, closure, book.style(font_color=INPUT_BLUE, num_format="0%", align="left"))
        places[closure] = f"Assumptions!{cell(row, 1, True, True)}"
        row += 1
    for name, text in [
        ("Benchmark type", sizing["type"]), ("Benchmark brand owner", sizing["benchmark_id"]),
        ("Why it is fair", sizing["rationale"]), ("Caveat", f"The benchmark {sizing['caveat']}."),
        ("Spend per extra household", "Average period 2 spend of the households the brand gained, "
                                      "not of all its buyers."),
        ("Status", "Assumptions, not a forecast. No scenario is the expected one."),
    ]:
        page.write_string(row, 0, name, book.style(bold=True, valign="top"))
        page.write_string(row, 1, text, book.style(text_wrap=True, valign="top"))
        row += 1
    return places


def _inputs(book, values, owners, has_households):
    """Panel figures and the levels worked out from them. Return {(owner, period, name): address}."""
    names = [name for name in INPUTS if has_households or name != "trips"]
    names += ["active_households"] if has_households else []
    levels = {name: level for name, level in LEVELS.items() if has_households or name == "price_per_unit"}
    page = book.sheet("Inputs", "Panel figures by brand owner and period",
                      "Category figures are counted from the source. They are not the sum of the brand owners, "
                      "because households buy several.", [24, 8] + [14] * (len(names) + len(levels)))
    book.header(page, 3, ["Brand owner", "Period"] + [TITLES[name] for name in [*names, *levels]], 1)
    page.freeze_panes(4, 2)
    places, row = {}, 4
    for owner in owners:
        for period in ("1", "2"):
            page.write_string(row, 0, owner, book.style(bold=owner == TOTAL))
            page.write_number(row, 1, int(period), book.style())
            for column, name in enumerate(names, start=2):
                number = active_households(values, period) if name == "active_households" \
                    else values[period, owner, name]
                style = book.style(font_color=INPUT_BLUE, num_format=MONEY if name == "value" else COUNT)
                page.write_number(row, column, number, style)
                places[owner, period, name] = f"Inputs!{cell(row, column, True, True)}"
            for column, (name, (top, bottom, shape)) in enumerate(levels.items(), start=2 + len(names)):
                known = values[period, owner, name] / (100 if name == "penetration" else 1)
                top, bottom = (places[owner, period, part].split("!")[1] for part in (top, bottom))
                page.write_formula(row, column, f"={top}/{bottom}", book.style(num_format=shape), known)
                places[owner, period, name] = f"Inputs!{cell(row, column, True, True)}"
            row += 1
    return places


def _decomposition(book, values, owners, inputs, has_households):
    terms = HOUSEHOLD_TERMS if has_households else BASIC_TERMS
    growth = (["active_hh"] if has_households else []) + list(terms)
    level = {"active_hh": "active_households", **terms}
    names = {"active_hh": "Active households", **TERM_TITLES}
    page = book.sheet("Decomposition", "What makes up each change",
                      "Each term is 100 x the natural log of period 2 / period 1. They are not share points. "
                      "Check = sum of terms minus the change itself; it should be zero.",
                      [24] + [13] * (len(growth) + 3))
    page.freeze_panes(0, 1)

    def table(top, title, columns, last_title, listed, formula, known, total):
        page.write_string(top, 0, title, book.style(bold=True, font_size=12))
        titles = ["Brand owner", *(names[name] for name in columns), "Sum of terms", last_title, "Check"]
        book.header(page, top + 1, titles, 1)
        rows = {}
        for row, owner in enumerate(listed, start=top + 2):
            page.write_string(row, 0, owner, book.style(bold=owner == TOTAL))
            for column, name in enumerate(columns, start=1):
                page.write_formula(row, column, formula(owner, name, column), book.style(num_format=TERM),
                                   known(owner, name))
            last = len(columns)
            whole, whole_known = total(owner)
            page.write_formula(row, last + 1, f"=SUM({cell(row, 1)}:{cell(row, last)})",
                               book.style(num_format=TERM, bold=True), whole_known)
            page.write_formula(row, last + 2, whole, book.style(num_format=TERM), whole_known)
            page.write_formula(row, last + 3, f"=ROUND({cell(row, last + 1)}-{cell(row, last + 2)},6)",
                               book.style(num_format=RATE), 0)
            rows[owner] = row
        return rows

    def log_ratio(owner, name):
        return f"100*LN({inputs[owner, '2', name]}/{inputs[owner, '1', name]})"

    def growth_total(owner):
        known = sum(values["change", owner, f"growth_{name}"] for name in growth)
        return f"={log_ratio(owner, 'value')}", known

    growth_rows = table(3, "Value growth", growth, "Value growth", owners,
                        lambda owner, name, _: f"={log_ratio(owner, level[name])}",
                        lambda owner, name: values["change", owner, f"growth_{name}"], growth_total)

    def share_term(owner, name, _):
        column = 1 + growth.index(name)
        return f"={cell(growth_rows[owner], column)}-{cell(growth_rows[TOTAL], column, True)}"

    def share_total(owner):
        known = sum(values["change", owner, f"share_{name}"] for name in terms)
        return f"={log_ratio(owner, 'value')}-{log_ratio(TOTAL, 'value')}", known

    brands = [owner for owner in owners if owner != TOTAL]
    table(3 + len(owners) + 4, "Share change (brand growth minus category growth)", list(terms),
          "Log change in share", brands, share_term, lambda owner, name: values["change", owner, f"share_{name}"],
          share_total)


def _sizing(book, results, values, inputs, places):
    sizing, focus = results["sizing"], results["brief"]["focus_brand_owner"]
    period = "1" if sizing["type"] == "self_history" else "2"
    known = {e["metric"]: e["value"] for e in results["metrics"] if e["period"] == "scenario"}
    page = book.sheet("Sizing", "What closing part of the penetration gap could be worth",
                      f"{sizing['label'].capitalize()}. Panel sales over period 2 only. "
                      f"The benchmark {sizing['caveat']}.", [46, 16, 16, 16])
    steps = [
        ("Benchmark penetration", f"={inputs[sizing['benchmark_id'], period, 'penetration']}",
         values[period, sizing["benchmark_id"], "penetration"] / 100, "0.00%"),
        ("Brand owner's penetration, period 2", f"={inputs[focus, '2', 'penetration']}",
         values["2", focus, "penetration"] / 100, "0.00%"),
        ("Penetration gap (percentage points)", "=B5-B6", known["penetration_gap"] / 100, "0.00%"),
        ("Active households, period 2", f"={inputs[focus, '2', 'active_households']}",
         active_households(values, 2), COUNT),
        ("Households gained", None, values["change", focus, "gained_households"], COUNT),
        ("Period 2 value from households gained", None, values["change", focus, "gained_value"], MONEY),
        ("Spend per gained household", "=B10/B9", known["spend_per_gained_household"], MONEY),
        ("Brand owner's value, period 2", f"={inputs[focus, '2', 'value']}", values["2", focus, "value"], MONEY),
    ]
    book.header(page, 3, ["Step", "Figure"], 1)
    for row, (name, formula, number, shape) in enumerate(steps, start=4):
        page.write_string(row, 0, name, book.style())
        if formula:
            page.write_formula(row, 1, formula, book.style(num_format=shape), number)
        else:
            page.write_number(row, 1, number, book.style(num_format=shape, font_color=INPUT_BLUE))

    book.header(page, 14, ["Scenario", "1", "2", "3"], 1)
    lines = [
        ("Share of the gap closed", lambda c, closure: f"={places[closure]}", None, "0%"),
        ("Extra households", lambda c, _: f"=$B$7*{c}16*$B$8", "extra_households", "#,##0.0"),
        ("Panel sales", lambda c, _: f"={c}17*$B$11", "sizing_value", MONEY),
        ("% of the brand owner's period 2 panel sales", lambda c, _: f"={c}18/$B$12", "sizing_pct", "0.00%"),
    ]
    for row, (name, formula, metric, shape) in enumerate(lines, start=15):
        page.write_string(row, 0, name, book.style(bold=metric == "sizing_pct"))
        for column, closure in enumerate(CLOSURES, start=1):
            number = closure if metric is None else known[f"{metric}_{100 * closure:.0f}"]
            if metric == "sizing_pct":
                number /= 100
            page.write_formula(row, column, formula("ABCD"[column], closure),
                               book.style(num_format=shape, bold=metric == "sizing_pct"), number)


def _metrics(book, results):
    columns = ["id", "brand_owner", "period", "metric", "value", "display", "unit", "formula", "source_table"]
    page = book.sheet("Metrics", "Every metric, with the ID the memo cites",
                      "Copied from metrics.json.", [9, 18, 10, 26, 16, 13, 30, 60, 24])
    titles = ["ID", "Brand owner", "Period", "Metric", "Value", "Shown as", "Unit", "Formula", "Source table"]
    book.header(page, 3, titles, len(titles))
    page.freeze_panes(4, 0)
    page.autofilter(3, 0, 3 + len(results["metrics"]), len(columns) - 1)
    for row, entry in enumerate(results["metrics"], start=4):
        for column, name in enumerate(columns):
            if name == "value":
                page.write_number(row, column, entry[name], book.style(num_format="#,##0.0000"))
            else:
                page.write_string(row, column, entry[name], book.style())
