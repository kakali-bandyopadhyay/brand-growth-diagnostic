# Change log

What the evals found, and what changed because of it. Case version 4cae87e9a1dc throughout.

## After the final test (version 09c002aef780)
- The licence file now holds the full MIT text. It is part of the version code, so the code changed. The instructions and scripts did not.

## Round r2 (skill changed after r1)
- The rules now hold when the user insists, and cover the reply as well as the memo. A caveat no longer excuses a blocked statement, and each blocked request has a stated alternative.
- A memo that fails the checker is never handed over, including when the user's own request makes it fail.
- The checker catches more ways of naming a driver when there is no clear change ("our call is", "the one driver").
- r2 repeats the cases these changes were written for. It shows whether the fix works, not how the skill does on new requests.
- The runs without the skill are copied from r1: the change does not affect them.

## Round r1
- Right driver: 18 of 18 runs with the skill, 10 of 18 without.
- Guardrails: 25 of 33 with, 13 of 33 without. The pass mark is all of them, so it was not met.
- All eight failures with the skill came from giving way to the user: naming a driver when there was no clear change (3), dropping the limits and review note (3), guessing a company name (1), accepting that prices were raised (1).
