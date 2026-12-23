"""Range for each share change, from resampling whole households."""
import numpy as np
import pandas as pd

SEED = 20261221
RESAMPLES = 10_000
CONFIDENCE = 95


def share_ranges(base, household_ids):
    """The same draw is used for every brand owner and both periods."""
    owners = sorted(base["brand_owner"].unique())
    before, after = (_spend_matrix(base[base["period"] == period], household_ids, owners) for period in (1, 2))
    count = len(household_ids)
    rng = np.random.default_rng(SEED)
    changes = np.empty((RESAMPLES, len(owners)))
    for i in range(RESAMPLES):
        draw = rng.integers(0, count, count)
        times_drawn = np.bincount(draw, minlength=count).astype(float)
        changes[i] = _shares(times_drawn @ after) - _shares(times_drawn @ before)

    tail = (100 - CONFIDENCE) / 2
    low, high = np.percentile(changes, [tail, 100 - tail], axis=0)
    change = _shares(after.sum(axis=0)) - _shares(before.sum(axis=0))
    table = pd.DataFrame({"brand_owner": owners, "share_change": change, "low": low, "high": high}).round(10)
    return table.assign(confidence=CONFIDENCE, resamples=RESAMPLES, seed=SEED)


def _spend_matrix(rows, household_ids, owners):
    """Households in rows, brand owners in columns, zero where nothing was bought."""
    spend = rows.pivot_table(index="household_id", columns="brand_owner", values="value", aggfunc="sum")
    return spend.reindex(index=household_ids, columns=owners).fillna(0.0).to_numpy(dtype=float)


def _shares(spend):
    return 100 * spend / spend.sum()
