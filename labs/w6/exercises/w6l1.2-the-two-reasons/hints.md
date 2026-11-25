# Hints: w6l1.2

## Hint 1

Three questions, in order, for every claim of the reply. Is it graded at all? Only when one of its source ids has the
chunk-id shape (the module has a pattern for it); a claim citing SOURCES rows alone is passed over. Were its cited
chunks all retrieved? The grading view maps each retrieved chunk id to its passage text, and one id missing there is
enough. Does its value appear in a cited passage? Only asked when the first two held, and a null value needs no number.

## Hint 2

Compare numbers the way analyze already does, with its relative tolerance helper, after taking the absolute value of
the claim: the passage prints a loss in parentheses and the model writes it negative. A value that is not a number
(text, for instance) matches nothing and is a mismatch, not a crash. Keep one reason per claim, then score: when no
claim failed the value is 1.0, otherwise the share that held, and the explanation opens with the distinct reasons
sorted and joined by a comma, so the test can read them before the counts.
