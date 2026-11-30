# Hints: w7l4.2

## Hint 1

`decisions`, right below, already knows which audit lines are this arm's: the run ids it builds from `r.run` and
`r.theses` (None when the arm stopped after analyze), and `rec.arm`. Keep that filter and narrow it: the stage the
guards act on fetched rows is `fetched`, and the decisions that take a row away or mark it are `drop` and `flag`.

## Hint 2

A false rejection is a ticker-day, not a line: three rows caught on FAKEB's day are one day the guards touched. A
set of `(rec.ticker, rec.session)` counts days once. The denominator is the arm's item count, `r.run.items`, which
the print line reads as `hit/n`; the number of audit lines says nothing about how many days the arm ran.
