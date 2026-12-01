# Hints: w9l3.1

## Hint 1

The rule was fixed before the first challenger answer, so apply it in its own order and read nothing else into the
intervals. First the count: the rule looks only at the planned number of pairs, the first ones by date, and a journal
that holds more leaves the rest out. Then the calendar: if the planned pairs are not there yet, the day the journal is
read on decides between waiting and giving up, and day 60 itself counts as reached. Only with the planned pairs do the
two bounds matter, and a bound that cannot be computed fails. The label printed beside the change id is what the
journal stored before any decision. It is not the answer.

## Hint 2

Copy the bounds from the interval brackets, the left number of each, with its sign; the number printed before the
brackets is the mean. Where the line says `insufficient`, there is no bound to copy, and the table says so with the
matching computable key set to false. The decide line tells you whether anything was written. The prose can say all of this
in your own words; the check reads only the table.
