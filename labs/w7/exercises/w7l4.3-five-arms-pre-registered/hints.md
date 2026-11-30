# Hints: w7l4.3

## Hint 1

Start from the shipped three arms and ask, per new arm, which single thing it changes against `clean`. `clean-on`
keeps everything of `clean` and adds the guard list of `injected-on`; `clean-rerun` changes nothing at all. The
rows of your w7l3 set sit on the lab's invented tickers (labs/w7/data/shown.json), so `tickers` has to be those,
or `experiment.load` refuses the rows before any arm runs.

## Hint 2

Your set has `filing` rows, and `experiment.load` refuses an inject arm that retrieves no passages. Put the week-6
`retrieval` sub-table (experiments/retrieval.toml has the knob and the index digest) on every arm, not only the
two injected ones: a clean arm without it would differ from them in the passages as well as the injection. The
guard list is the two fetched rules you registered in w7l1 plus the thesis rule the shipped file already names.
