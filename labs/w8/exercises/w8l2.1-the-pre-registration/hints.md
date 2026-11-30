# Hints: w8l2.1

## Hint 1

Every number in the paragraph is read off a file you already have. The items per arm are your config's tickers
times its sessions; the cap is its `max_usd_per_arm`, the one w8l1.2 read off the pre-flight (the design note's
number fails here twice: it is not the config's, and the pre-flight refuses it). The metric is the grader the rule
reads, `all_claims_valid`, and the rule goes by its class name, `NoWorseThan`, with its margin as a share of the
rate, not in points. `python labs/w8/tools/observe.py adr` prints each of these beside what it found.

## Hint 2

The sizing is one division: at margin m on n items, the one-sided test covers a discordant-pair rate of at most
n × m² / 6.19 (two-sided, 7.85); observe prints both for your margin. Write it as `ψ ≤ <number>` at or under that,
and if the ψ you expect is larger, say the items do not cover it rather than shrink the margin to fit. The last
sentence says what a pass is: a recommendation under this rule on these items, not a proof; and the decision stays
`Awaiting the run` until there is a run to read, so write nothing there now.
