# Hints: w8l1.1

## Hint 1

Start from the baseline and ask, per new arm, which single key it adds. A routed arm adds a `route` table and nothing
else; the table's `analyze` names the cheaper model, and leaving `thesis` out keeps the thesis step on the config's
`model`. A cached arm adds `cache` and nothing else. If you set `model` on an arm, both of its steps move, which is
two changes; and only an arm whose `kind` is `pipeline` has two steps to route, so `experiment.load` refuses a `route` on an
analyze arm before any spend.

## Hint 2

The loader reads the three tables the way `tr exp run` does, so its refusals are the check's first failures: a TTL
other than the two the Anthropic adapter knows, a prompt that shows headlines next to one that does not (fixed arms
share one dataset), fewer than ten tickers (the bootstrap clusters by ticker). The check reads only the loaded arms,
never the header: the comment is for whoever opens the file next, so say there what each arm is for in your own words,
take the `TODO(w8l1.1)` lines out, and leave the `TODO(w8l1.2)` line above the cap alone; the next exercise reads the
cap off the pre-flight.
