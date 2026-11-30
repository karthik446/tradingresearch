# Hints: w8l2.2

## Hint 1

Both tables are shaped by what the run will print, not by what you expect it to say: the routing table has a column
per arm of your config (the shipped test reads the arm names off the header) and a row per reading, the judge table
a sync and a batch column. Before the run every cell is a wait, in the words the shipped test looks for: `awaiting
experiment` in the first table, `awaiting run` in the second. The one cell that is not a wait is the batch's
turnaround, which is `n/a` because this run never collects a batch (chapter week 8 section 5); observe lists every
cell it found that is neither a wait nor n/a.

## Hint 2

The readings are where most of the red comes from. Name the run itself first, then for each row the command and the
column: dollars per arm sit in the `cost` column of `tr usage --by arm`, the percentiles in `p50` and `p95` of
`tr usage --by step`, and `--by call` prints no served-model column at all. Observe runs every `tr ...` you name
through the shipped parser (`tr grade` takes no run id; `--by` offers arm, call, day, model, run, step) and checks
each column claim against the view's header, so read its output before guessing a column's name.
