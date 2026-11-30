# Hints: w8l3.3

## Hint 1

Every number is a lookup in what observe prints, and each one has a home. The saving is the routed arm's `cost` against the baseline's in the `--by arm` table (the same forty items on both, so the per-arm cost and the per-ticker-day cost give the same percent); write it beside the routed arm's name, not the cached one's. The split is the two `--by step --run` rows of the routed arm: the step with the larger cost holds most of the spend, and either that cost or its share of the two will do. The cache numbers are the cached arm's analyze row, its `cache write` and `cache read` columns, not `tokens in`, written in a sentence that names the cached arm. The fallback count is the served model of each routed analyze call, counted, beside the routed arm's name (the baseline's name beside it names the fallback model).

## Hint 2

The readings sit in the span after the **Result** paragraph and before **Decision.**: the same paragraph or a new one, each reading a sentence of its own. A sentence that says "most" names a step, and the check reads the step word nearest to "most"; the cache counts belong to the run named before them, so name the analyze run first and the thesis run, if at all, after the numbers. The fallback is `k of N` with a fallback word in the same sentence, and N is the arm's analyze calls, not both steps.

## Hint 3

The decision follows the evidence the **Result** already wrote: a pass whose same-model pair fails under the same rule, with a share above plan, supports running again at a size that covers the share measured, not a switch. So **Status:** stays as it was, the **Decision.** paragraph names a second run, every sentence that mentions adopting or routing carries its condition (a negation right before the word, or only / until / after / before / if in the sentence, and no `now`), and one sentence says what `tr daily` does, which is nothing: its two default models and its call sites stay as `week-8-start` shipped them. The source files are not part of the decision.
