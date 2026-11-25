# Hints: w6l3.1

## Hint 1

A table prints a USD line in millions, so the question for `rendered` is not "how many millions" but "is this a
whole number of millions at all". The remainder of a division answers that; only when it is zero is there a number
to print, and Python's format mini-language writes the thousands separator for you. The sign is a different matter
for the two units: a loss in a USD column is printed in parentheses, which the row quote sets aside, while a
per-share value is printed as it is.

## Hint 2

For `row_quote`, think of each line as cells separated by the bar with its spaces, and of two questions per row: does
the label cell (the first one, lowercased) hold one of the words, and does the first value cell, once the dollar sign,
parentheses and spaces at its ends are set aside, read exactly like the rendered number? A row that answers yes to
the first and no to the second is not the end of the search; the loop goes on to the next line. The quote is the
label and that one cell, and its length is counted in words, bar included.
