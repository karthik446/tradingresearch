# Hints: w8l2.1

## Hint 1

The check reads the ```toml tables, not the paragraph: write the paragraph for a reader, then put every claim the
record commits to in the pre-registration table the stub's comment names, exactly its seven keys. Each value is read
off a file you already have. `items_per_arm` is your config's tickers times its sessions; `max_usd_per_arm` is its
cap, the one w8l1.2 read off the pre-flight (the design note's number fails here twice: it is not the config's, and
the pre-flight refuses it). `metric` is the grader the rule reads, the one that is 1 on an item only when every claim
on it holds; `rule` is a class name of the shipped gate (`gigai_core/gate.py`), the one that compares a candidate with
a baseline; `margin` is a share of the rate, not points. `python labs/w8/tools/observe.py adr` prints each table
beside what the config says.

## Hint 2

`psi_planned` is one division: at margin m on n items, the one-sided test covers a discordant-pair rate of at most
n × m² / 6.19 (two-sided, 7.85); observe prints both for your margin. Write a ψ at or under that, and never above 1
(it is a share of the items); if the ψ you expect is larger, say in the paragraph that the items do not cover it
rather than shrink the margin to fit.
`a_pass_is` says what one run under this rule on these items can support. The decision has no run to read yet, so
`[decision]` keeps the status that waits for one.
