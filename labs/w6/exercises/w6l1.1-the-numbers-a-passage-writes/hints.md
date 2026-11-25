# Hints: w6l1.1

## Hint 1

Decide what one number looks like before you look for all of them: it starts at a digit, may continue with digits and
thousands separators, and may end with a decimal part. Everything around it, the currency sign, the parentheses of a
loss, the percent sign, a minus, is not part of the number. A regular expression that says exactly that, applied over
the whole text, finds the numbers in the order written and nothing else; the test lines list what each one gives.

## Hint 2

Two things remain once the matches are in hand: the separator inside a match must go before the text becomes a float,
and the result must be a list even when there was no match. Do not sort, do not drop a repeated value, and do not read
a sign: `(45)` and `-45` are both 45.0 because the filing and the model write the same loss two ways.
