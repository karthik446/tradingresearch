# Hints: w8l3.2

## Hint 1

The rule you registered reads one number: the lower end of the compare block's interval for the routed pair, against
minus the margin your `[preregistration]` table holds. Copy that lower end, with its sign, into `routed_lower_bound`;
write the registered margin again as `margin` (the check compares the two tables, so a margin moved in the Result
alone is caught); and set `outcome` to the word the comparison gives: at or above minus the margin passes, below it fails.
The fields sit in a ```toml block of their own, as a `[result]` table, and the `**Result.**` paragraph goes after the
routing table and before `**Decision.**`: the decision is read off it. The paragraph explains the result to a reader;
its words are not graded.

## Hint 2

The discordant counts are counted, not printed: observe lists the per-item `all_claims_valid` scores of every arm,
and a pair's discordant items are the rows where the two columns differ (1 against 0, or 0 against 1). Count them
for the routed pair and for the same-model pair, as whole numbers, and write the items each arm scored (the
ticker-days, not the calls) as `items`. The same-model pair gets its own lower bound off its own compare block, and
the same rule applied to it gives `noise_floor`.

## Hint 3

A pass is weak when the routed pair's discordant share (its count over the items) is above the `psi_planned` your
pre-registration sized the items for, or when the same-model pair, which differs from the baseline by nothing the
model sees, fails the same rule; a fail is never a weak pass. `weak_pass` is a TOML boolean (true or false, no
quotes). Whatever the paragraph says, one run under one rule recommends an arm at most: `a_pass_is` takes the word
for that, not the other one.
