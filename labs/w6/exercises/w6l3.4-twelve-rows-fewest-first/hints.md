# Hints: w6l3.4

## Hint 1

Two pieces of state carry the whole rule: the rows chosen so far, and how many of them each ticker has given. From
the first you can derive the (ticker, concept) pairs already used; the second is what "fewest rows so far" and the
per-ticker cap are measured against. The outer loop is a round over the concepts, and rounds repeat until COUNT rows
are in hand, so a concept skipped in one round (every ticker already has it, or is capped) is simply tried again in
the next.

## Hint 2

Choosing "the ticker with the fewest rows, by name on a tie, newest 10-Q first" is one `min` over the options with a
tuple key: the count, the ticker, and the date negated (a `date`'s ordinal makes that a number). The stop condition
is the dangerous part: compare the number of rows before and after a round, and raise SystemExit, with both counts
in the message, when nothing was added; a loop that waits for COUNT rows that can never come is why the test gives
each call five seconds. The rows go into a new list; `found` is only read.
