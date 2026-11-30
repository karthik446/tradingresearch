# Hints: w8l3.1

## Hint 1

Every cell comes off one line of the replay, and observe prints them all: the `all_claims_valid` share is the arm's
own line under `tr exp run` (three decimals, the interval beside it is the compare block's CI of that arm against
the baseline, not of the other arm); the thesis-changed share is the `drift` line of the same pair, and the
baseline's own cell stays `n/a` because nothing drifts against itself. Read the compare blocks and the drift lines
by the arm names they print, not by their order, and keep the plus signs out of an interval: the shipped test reads
a cell as a number and an optional `[low, high]`.

## Hint 2

The dollars and the latencies come off two different views. `tr usage --by arm` prints each arm's `cost` over both
steps of its 40 ticker-days, so the $ row is that cost over 40 (the `total` line is every arm together, and the
analyze step's `$/item` is half a ticker-day). The p50 and p95 rows are the analyze step's, read off
`tr usage --by step --run <that arm's analysis run>`; the view prints milliseconds and your row label says which
unit the cell is in, so convert when the label says seconds. The two percentiles sit in two columns of one line:
the median is the smaller one.

## Hint 3

A measured number needs the run it came from, and the shipped test wants a `run_` id in the record. It belongs in
prose under the table, not in a cell: a sentence that names the arm and then its two ids (the analyses run and the
theses run, both printed on the arm's `tr exp run` line) is what the check reads, so keep each arm's ids after that
arm's name and not after another's. Nothing waits any more: a cell left at `awaiting experiment` beside measured
numbers reads as a number nobody looked up.
