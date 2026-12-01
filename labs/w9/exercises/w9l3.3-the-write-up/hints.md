# Hints: w9l3.3

## Hint 1

Start from the export, not from the report's printed table: each entry of its list is one card, named by its arm and
its horizon, and each card is one row, the tiny ones too. The count of graded trades is the card's own count, not a
state from the states mapping; open trades are the open state alone. Rates are shares between 0 and 1; write them to
two places or more.

## Hint 2

Where a card's mean has no interval (the export writes null), the row says so in words instead of giving two ends. The
claim follows from the intervals that exist: an edge needs one lying wholly above zero; with none at all there is too
little to say; otherwise nothing was detected, which is weaker than saying nothing is there. The detectable effect
belongs to the card with the most graded trades.
