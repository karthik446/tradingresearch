# Hints: w8l3.2

## Hint 1

The rule you registered reads one number: the lower end of the compare block's interval for the routed pair, against
minus the margin your pre-registration wrote. The first sentence of `**Result.**` (or its first two, when the bound
stands in the second) is that comparison and nothing else: the bound (three decimals, with its sign), the margin, and
the outcome the two give, in words that mean one thing (passes, or fails / cannot show). The check parses your margin
out of your own pre-registration, so the rule applied is the rule registered; a margin moved after the run is caught
while the Result still quotes the old one (a pre-registration and a Result rewritten together are not: only the
commit history tells). The paragraph goes after the routing table and before `**Decision.**`: the decision is read
off it.

## Hint 2

ψ is counted, not printed: observe lists the per-item `all_claims_valid` scores of every arm, and the discordant
share of a pair is the items where the two columns differ, over the items both arms scored. Count it for the routed
pair and for the same-model pair, and write each beside its arm's name (a share, a percent, or `k of n` with the
item count as n, not the call count); then compare the routed pair's with the share the pre-registration said the
items were sized for. The same-model pair gets one more number: its own lower bound, read off its compare block,
under the same rule.

## Hint 3

A pass is a pass; what it is not, this run says itself. When ψ is above the plan, or when the same-model pair,
which differs from the baseline by nothing the model sees, fails the same rule, the pass is not a proof, and one
sentence names the pass and says so (`not a proof`, or `cannot`). No sentence may call it a proof. The chapter's
own result (week 8 section 9) is the shape to follow, with your numbers in it.
