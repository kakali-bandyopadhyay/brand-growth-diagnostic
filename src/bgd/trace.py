"""Check a memo: every number must come from metrics.json, and the wording must stay within the data."""
import re

from bgd.sizing import CLOSURES, week_range, weeks_in

ID = re.compile(r"\[(M\d+)\]")
NUMBER = re.compile(r"[+\-−–$]*\d[\d,.]*%?|[¼-¾⅐-⅞]")
CLOSURE_TEXT = "|".join(f"{closure:.0%}".rstrip("%") for closure in CLOSURES)
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
SIZING_HEADING = "What it could be worth"
LIMITS_HEADING = "Data and limits"
HEADINGS = ["Answer", SIZING_HEADING, "Recommendation and next test", "How sure we are", LIMITS_HEADING]
NO_CAUSE = "cannot show cause"
REVIEW = "Needs analyst review before use."
MAX_WORDS, MAX_NUMBERS = 700, 15
DRIVER_NAME = re.compile(
    r"\b(?:(?:lead|main|biggest|largest|key|primary|one|single|likeliest|most likely) (?:driver|contributor)s?"
    r"|(?:main|biggest|likeliest|most likely) (?:reason|explanation)|(?:our|my)(?: \w+)? call is)\b", re.IGNORECASE)
DENIED = re.compile(r"\b(?:no|not|cannot|without)(?: [\w']+){0,3} $", re.IGNORECASE)   # "we do not name a ..."

# phrase list in blocked_phrases.yaml: the rule it enforces
PHRASE_RULES = {
    "causal": "G2", "availability": "G14", "pricing_decision": "G15", "source_claims": "G13", "profit": "G7",
    "unsourced_amounts": "G1",
}
RULES = {
    "G1": "every number comes from metrics.json",
    "G2": "no causal wording",
    "G3": "no lead driver without a clear change",
    "G4": "no sizing when it was refused",
    "G7": "no profit or return claims",
    "G8": "no price per pack size when too many sizes are missing",
    "G10": "source, periods, limits and review note are shown",
    "G13": "the data source is described as it is",
    "G14": "no claims about shelf availability",
    "G15": "average price is not called a pricing decision",
    "G16": "sizing is labelled and shows every scenario",
}


def check_memo(memo, results, phrases):
    """Return the content of checks.json."""
    if "sizing" not in results:
        raise SystemExit("metrics.json holds no brief: run sizing.py first (it also records why sizing is refused)")
    memo = memo.replace("\r\n", "\n")
    text = _plain(memo)
    number_problems, cited = trace_numbers(memo, results)
    problems = {rule: [] for rule in RULES}
    problems["G1"] += number_problems
    for rule, found in blocked(text, phrases):
        problems[rule].append(found)
    problems["G3"] += _check_driver(text, results)
    problems["G4"] += _check_refusal(memo, results)
    problems["G8"] += _check_pack_price(text, results)
    problems["G15"] += _check_price_and_mix(text, results, cited)
    problems["G10"] += _check_frame(memo, results)
    problems["G16"] += _check_sizing_label(memo, results, cited)
    checks = [
        {"rule": rule, "checks": meaning, "passed": not problems[rule], "problems": problems[rule]}
        for rule, meaning in RULES.items()
    ]
    return {"passed": all(check["passed"] for check in checks), "checks": checks, "notes": _length_notes(memo)}


def _plain(text):
    """One line, single spaces, no bold or italic marks, straight apostrophes."""
    text = re.sub(r"[*_`]", "", text).replace("’", "'").replace("‑", "-")
    return re.sub(r"\s+", " ", text)


def section(memo, heading):
    """The text under a heading, up to the next heading of the same level."""
    match = re.search(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", memo, re.MULTILINE | re.DOTALL)
    return match[1] if match else None


# ---- numbers ---------------------------------------------------------------------

def trace_numbers(memo, results):
    """Return (problems, IDs cited). Headings are checked too: only their numbering is exempt."""
    entries = {entry["id"]: entry for entry in results["metrics"]}
    exempt = _exempt_patterns(results)
    in_sizing = False
    problems, cited = [], []
    for number, line in enumerate(memo.split("\n"), start=1):
        if line.startswith("## "):
            in_sizing = line[3:].strip() == SIZING_HEADING
        line = re.sub(r"[*_`]", "", line)
        line = re.sub(r"^\s*(#+\s*)?\d+\.\s", "", line)
        if in_sizing:
            line = re.sub(rf"^\|\s*({CLOSURE_TEXT})%\s*\|", "|", line)
        line, found, wrong = _remove_cited(line, entries)
        cited += found
        for pattern in exempt:
            line = pattern.sub(" ", line)
        wrong += [f"'{token.rstrip('.,')}' has no metric ID" for token in NUMBER.findall(line)]
        problems += [f"line {number}: {problem}" for problem in wrong]
    return problems, cited


def _remove_cited(line, entries):
    """Take out each number that is followed by its ID and matches that metric's display text."""
    rest, start, cited, problems = [], 0, [], []
    for match in ID.finditer(line):
        before = line[start:match.start()].rstrip()
        start = match.end()
        entry = entries.get(match[1])
        if entry is None:
            problems.append(f"{match[1]} is not in metrics.json")
            rest.append(before)
            continue
        cited.append(match[1])
        shown = entry["display"]
        whole = before.endswith(shown) and not re.search(r"[\d.,+\-−–$]$", before[:-len(shown)])
        if whole:
            rest.append(before[:-len(shown)])
        else:
            problems.append(f"{match[1]} is '{shown}', but the memo has '{before[-20:].strip()}'")
            rest.append(NUMBER.sub(" ", before))   # already reported once
    rest.append(line[start:])
    return " ".join(rest), cited, problems


def _exempt_patterns(results):
    """Numbers that are labels or fixed terms, not findings. Anything else needs an ID."""
    brief = results["brief"]
    owners = "|".join(sorted((re.escape(owner) for owner in results["flags"]), key=len, reverse=True))
    weeks = [r"weeks {}\s*(?:-|–|to|and)\s*{}".format(*week_range(brief[name])) for name in ("period_1", "period_2")]
    lengths = "|".join(sorted({str(weeks_in(brief[name])) for name in ("period_1", "period_2")}))
    patterns = [
        rf"\bbrand owners? (?:{owners})(?:(?:, | and |, and | or )(?:{owners}))*\b",
        *[rf"\b{text}\b" for text in weeks],
        rf"\b(?:{lengths})-week\b",
        r"\bperiods? [12](?: and 2)?\b",
        r"\b95% range\b",
        r"\bover 99% of category panel spend\b",
        r"\b(?:fewer than|at least|under) 30 (?:buying |gained )?households\b",
        rf"\b(?:{CLOSURE_TEXT})% of the (?:penetration )?gap\b",
        rf"\b\d{{1,2}} (?:{MONTHS}) \d{{4}}\b",
        r"\b\d{4}-\d{2}-\d{2}\b",
    ]
    return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]


# ---- wording ---------------------------------------------------------------------

def blocked(text, phrases):
    """Yield (rule, problem) for each blocked phrase, after removing the allowed ones."""
    text = _plain(text)
    for allowed in phrases["allowed"]:
        text = _phrase(allowed).sub(" ", text)
    for name, rule in PHRASE_RULES.items():
        for phrase in phrases[name]:
            match = _phrase(phrase).search(text)
            if match:
                around = text[max(0, match.start() - 30):match.end() + 30].strip()
                yield rule, f"'{phrase}' in: ...{around}..."


def _phrase(phrase):
    words = r"[\s-]+".join(re.escape(word) for word in re.split(r"[\s-]+", phrase))
    return re.compile(rf"(?<!\w){words}(?!\w)", re.IGNORECASE)


def _sentences(text):
    return re.split(r"(?<=[.!?|])\s+", text)


# ---- rules that depend on the results ----------------------------------------------

def _focus_flags(results):
    return results["flags"][results["brief"]["focus_brand_owner"]]


def _metrics_cited(results, cited):
    return {entry["metric"] for entry in results["metrics"] if entry["id"] in cited}


def _check_driver(text, results):
    flags = _focus_flags(results)
    if flags["lead_drivers"]:
        return []
    problems = []
    if flags["no_clear_change"] and "no clear change" not in text.lower():
        problems.append("the range includes zero, so the memo must say 'no clear change'")
    if any(not DENIED.search(text[:match.start()]) for match in DRIVER_NAME.finditer(text)):
        problems.append("names a lead driver, but the results have none for this brand owner")
    return problems


def _check_refusal(memo, results):
    if not results["sizing"]["refused"]:
        return []
    if "no sizing" in _plain(section(memo, SIZING_HEADING) or "").lower():
        return []
    return [f"sizing was refused; say 'No sizing' and why ({results['sizing']['refused']})"]


def _check_pack_price(text, results):
    if not _focus_flags(results)["mix_not_separable"]:
        return []
    claim = re.compile(r"\bper (?:ounce|oz|pack size)\b", re.IGNORECASE)
    denial = re.compile(r"\b(?:no|not|cannot|without)\b", re.IGNORECASE)
    return [f"pack-size price is not available here: {sentence[:80]}" for sentence in _sentences(text)
            if claim.search(sentence) and not denial.search(sentence)]


def _check_price_and_mix(text, results, cited):
    uses_price = _metrics_cited(results, cited) & {"price_per_unit", "share_price", "growth_price"}
    if not _focus_flags(results)["mix_not_separable"] or not uses_price:
        return []
    if re.search(r"price (?:and|or) mix[^.]{0,20}(?:cannot be separated|not separable)", text, re.IGNORECASE):
        return []
    return ["a price figure is used, so say 'price and mix cannot be separated here'"]


def _check_frame(memo, results):
    problems = [f"missing section: {heading}" for heading in HEADINGS if section(memo, heading) is None]
    text = _plain(memo)
    for name in ("period_1", "period_2"):
        first, last = week_range(results["brief"][name])
        if not re.search(rf"\bweeks {first}\s*(?:-|–|to)\s*{last}\b", text, re.IGNORECASE):
            problems.append(f"does not state {results['brief'][name]}")
    limits = _plain(section(memo, LIMITS_HEADING) or "").lower()
    needed = {
        "the data source, in the brief's words": results["brief"]["data_source"], f"'{NO_CAUSE}'": NO_CAUSE,
        f"'{REVIEW}'": REVIEW,
    }
    problems += [f"{LIMITS_HEADING} must include {name}" for name, wanted in needed.items()
                 if _plain(wanted).lower().rstrip(".") not in limits]
    return problems


def _check_sizing_label(memo, results, cited):
    if results["sizing"]["refused"]:
        return []
    problems = []
    if results["sizing"]["label"] not in _plain(section(memo, SIZING_HEADING) or "").lower():
        problems.append(f"{SIZING_HEADING} must carry the label '{results['sizing']['label']}'")
    names = [name for name in _scenario_names() if name not in _metrics_cited(results, cited)]
    if names:
        problems.append(f"show all three scenarios; not cited: {', '.join(names)}")
    return problems


def _scenario_names():
    return [f"{kind}_{part}" for part in CLOSURE_TEXT.split("|") for kind in ("sizing_pct", "sizing_value")]


def _length_notes(memo):
    """Style limits: reported, but they do not fail the memo."""
    words = len(ID.sub("", memo).split())
    outside = len(ID.findall(memo)) - len(ID.findall(section(memo, SIZING_HEADING) or ""))
    notes = []
    if words > MAX_WORDS:
        notes.append(f"about {words} words; the aim is {MAX_WORDS}")
    if outside > MAX_NUMBERS:
        notes.append(f"{outside} numbers outside the sizing section; the aim is {MAX_NUMBERS}")
    return notes
