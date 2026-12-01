# Hints: w9l1.2

## Hint 1

Three places change. In `register`, add two more arguments next to `--include-pre-live`. One takes a path (argparse
can convert it to a `Path` for you), and one is a plain switch. In `cmd_report`, the refusal goes first, before the
journal is opened, so a refused run prints nothing and touches nothing. The export goes last, after the report is
printed, and uses the same `card_list` and `since` the report just used. That is how the file follows `--horizon`,
`--arm` and `--include-pre-live` without any extra code.

## Hint 2

The refusal line goes to standard error, and exit status 2 means the command was called the wrong way. Count only
the printed cards that have a graded trade. When there are none, write the file anyway and print the page's other
line, not a count of zero. Then run `tr report --help` at 80 columns with colour off, the way the shipped help test
does, and make the fixture equal what it prints.
