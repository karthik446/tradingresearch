# Hints: w8l3.3

## Hint 1

Every reading is a lookup in what observe prints, and each one goes in a `[readings]` table of a ```toml block of its
own, after the `[result]` block and before `**Decision.**`. The saving is the routed arm's `cost` against the
baseline's in the `--by arm` table, as a percent of the baseline's (the same forty items on both arms, so the per-arm
and the per-ticker-day percent agree); not against the cached arm. The heaviest step is the one of the routed arm's
two `--by step --run` rows with the larger `cost`, and its cost is that row's cost, not the sum of both. A paragraph
beside the table can tell a reader what the numbers mean; its words are not graded.

## Hint 2

The cache counts are the cached arm's analyze row, its `cache write` and `cache read` columns as whole numbers, not
`tokens in`: the write is the prefix stored once, the read is that prefix served on every call after the first. The
fallback count is the served model of each routed analyze call, counted: the calls served by the fallback model,
then the arm's analyze calls (one per item, not both steps' calls), each as a whole number.

## Hint 3

The decision is read off the evidence the Result already holds: a routed pair that fails the registered rule holds,
a pass that is not weak adopts, and a weak pass runs again; the check recomputes the call from the replay and your
pre-registration, so a call that does not follow its evidence is caught whatever the paragraph says. A second run is
sized with the lesson's 6.19ψ/m² at the registered margin, with ψ the larger of the two discordant shares the run
measured (not the share planned), rounded up; any other call plans no items. Nothing in this lab touches the code,
so `tr daily` keeps its models and call sites, the record's **Status:** stays as it was, and the `[decision]` table
says so in its own field.
