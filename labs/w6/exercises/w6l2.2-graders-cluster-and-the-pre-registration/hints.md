# Hints: w6l2.2

## Hint 1

Two top-level keys and a header. The graders are the four code graders named in the chapter's section 8, each once,
in a list; the cluster is the ticker, as in week 5's ablation. The pre-registration is comment lines above the first
key, each item beginning with its label and a colon and going on over the comment lines under it until a bare `#`, a
blank line or the next item; observe lists the items it recognises, each whole, so you can see what the test will
read.

## Hint 2

Say the rule in words that carry the numbers: the unit (the ticker-day, paired hybrid minus none, clustered by
ticker, a 95% interval), the primary (claims_valid and no other grader, non-inferior when the lower bound is above
-0.05), the secondary metrics (all_claims_valid, parsed and the rest the chapter lists, reported and not deciding),
and the decision (the default stays none unless hybrid is non-inferior AND at least 25% of hybrid items cite a
passage AND their citation_accuracy is at least 0.90: every condition, never one of them), and the cap (the per-arm
figure the key below sets, $1.00, written in the header too). The test reads the labels, the metric names, the
numbers and the joining words, not your sentences.
