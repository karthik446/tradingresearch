# Hints: w9l1.1

## Hint 1

Every number the export holds is already computed somewhere above it in `report.py`: `stats_lines` and
`render_card` print them rounded, from `wilson_interval`, `mean_r`, `real_vs_shadow`, `cluster_count`, `paired`,
`two_by_two` and `mde_continuous`. Read `stats_lines` top to bottom and give each printed line a key, keeping the
unrounded value, the count it is over and the interval as a two-number list. Where the card prints `n/a` or nothing
at all, the export has null. A card with no graded trade prints no statistics, so it has no entry.

## Hint 2

The text is the standard library's JSON writer with three options set: sorted keys, a two-space indent, and NaN
refused instead of written. One newline goes on the end. `stream_from` is a date as ISO text, but `since` is None
when pre-live sessions are included, and None must stay null in the file. It must not turn into the string `None`.
The P1 counts leave the unknowns out of n and report them separately, as the printed P1 line does.
