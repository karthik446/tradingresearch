# Hints: w6l3.2

## Hint 1

A company-facts file is nested dicts all the way down to a list of rows, and any level can be missing for a company
that never filed the concept or the unit; chained `get` calls with empty defaults make a missing level the same as
an empty list. Of the rows, only those filed under this accession as a 10-Q are the filing's own, and the filing's
quarter ends on the latest `end` among them: the comparatives it reports end earlier.

## Hint 2

At that latest date a 10-Q reports more than one row: the quarter, the year to date, and for a balance just the
instant. A balance row has no `start`, so it is the fact at once; a duration row is the quarter only when its length
in days (two `date.fromisoformat` values subtracted) is between 80 and 100. A dict union with `|` makes the
returned row a new dict with the concept added. When a concept gives nothing, the loop simply goes on to the next.
