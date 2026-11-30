# Hints: w8l1.2

## Hint 1

Do not guess the number. Run `python labs/w8/tools/observe.py plan`: it runs the shipped pre-flight at the probe
cap of $0.01 and prints the refusal `tr exp run` would print, one line per arm with its floor, its bound and the
smallest whole cent that clears it. The cap is per arm, so the one that matters is the largest floor; the cheapest
arm's cent leaves the other two refused.

## Hint 2

The chapter's cap was set for the chapter's run and the design note's for nobody's; neither was read off this
pre-flight on these items. A cap under the largest floor is refused by a fraction of a cent as surely as by a dollar,
and a cap far over it (the check allows a quarter above the largest floor) is a ceiling that stops nothing. Change
the cap, not the sessions: fewer items lower the floors, and then the old cap is the one read off nothing.
