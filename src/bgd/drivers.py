"""Choose the lead driver of a share change, and the terms that worked against it."""

TIE = 0.80      # name the next term too if it is at least this share of the largest
OFFSET = 0.25   # report an opposing term if it is at least this share of the largest


def pick_drivers(share_change, terms):
    """Only terms moving the same way as the share can be drivers."""
    direction = 1 if share_change > 0 else -1
    ranked = sorted(terms, key=lambda name: abs(terms[name]), reverse=True)
    same_way = [name for name in ranked if terms[name] * direction > 0]
    other_way = [name for name in ranked if terms[name] * direction < 0]
    if not same_way:
        return {"lead_drivers": [], "material_offsets": []}

    largest = abs(terms[same_way[0]])
    lead = same_way[:1] + [name for name in same_way[1:2] if abs(terms[name]) >= TIE * largest]
    offsets = [name for name in other_way if abs(terms[name]) >= OFFSET * largest]
    return {"lead_drivers": lead, "material_offsets": offsets}
