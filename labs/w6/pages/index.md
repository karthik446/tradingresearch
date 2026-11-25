# Week 6 labs

> *"Educational software. Not investment advice. No orders are placed; trades are hypothetical and settled from historical bars by written rules. Past results, including these, do not predict future results."*

Week 6 of the AI engineering track asks whether passages retrieved from the filings make the analysis better, and writes the rule that decides it before paying. These labs are the code half of the chapter's [§7 The citation_accuracy grader](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0) and the config of [§8 Pre-register, run once](https://scout.edgelab.one/learn/ai-engineering/week-6/#8-pre-register-run-once-a-run-that-did-not-count-and-the-rerun-2-h-the-authors-paid-runs-cost-1271586), with the arm knob of [§3](https://scout.edgelab.one/learn/ai-engineering/week-6/#3-dense-vectors-fusion-a-reranker-and-the-arm-knob-1-h-0-shipped), and the generator that wrote the numeric queries of [§6 Thirty labelled queries](https://scout.edgelab.one/learn/ai-engineering/week-6/#6-thirty-labelled-queries-and-recall-for-four-retrievers-25-h-0). Three labs, nine exercises, $0.

| Lab | You build | Exercises | What observe shows |
|---|---|---|---|
| [w6l1 The citation_accuracy grader](w6l1.md) | `passage_numbers` and the registered `CitationAccuracy` grader in `evals.py` | 3 | `NotImplementedError` → the numbers each recorded passage writes; `grade` raising → eleven hand-made claims scored, `1.000`, `number_mismatch`, `not_retrieved`, and `0.333  not_retrieved, number_mismatch` for three together; a share over nothing `1.000`, a `TypeError` and a `KeyError` → `CannotGrade: no_claims` and `0.000  not_retrieved` in the none arm, with the grader in the registry |
| [w6l2 The retrieval experiment config](w6l2.md) | `experiments/retrieval.toml`: a none arm and a hybrid arm with one knob, four code graders, the cluster, the pre-registration | 2 | the load refused (no arms) → 2 arms and a $0 replay, the none request without its passages, the hybrid request byte for byte; graders `['parsed']` and pre-registration `(none)` → four graders, Unit, Primary, Decision and Cap lines, and `CannotGrade: no_claims` on the recorded reply |
| [w6l3 The numeric query generator](w6l3.md) | the four functions of `evals/make_numeric_queries.py`: the number as the table prints it and its row, the quarter's own fact, the first session after, the pick of twelve rows fewest-first | 4 | `not written yet` for each function → `'701'`, `'3,210'`, `Net income \| $701` from both FakeA tables; the 701,000,000 quarter past the nine-month row; the 10-Q accepted at 21:30 UTC dated the next session; `candidates` 8 rows and `pick` with COUNT 4 `FAKEA revenue, GIZMO net_income, FAKEA eps_diluted, GIZMO cash`, with COUNT 12 `only 4 numeric rows can be generated, 12 wanted` |

**Week 6 starts from the author's code, not yours.** The first `tr lab start w6l1` makes the repo's files equal to the tag `week-6-start` (the author's code at the start of week 6, which includes the author's solutions to weeks 1 to 5 and the shipped retrieval package of §2 to §4) and commits that as `lab: week 6 base (week-6-start)`. Your earlier work stays in your history; the labs do not read it. `pyproject.toml` and `uv.lock` change at that tag, so the first start tells you to run `uv sync` once.

**Nothing here calls a model.** Every check and every observe run replays one recorded exchange, for $0, with the network blocked. The experiment itself was run by the author on 2026-11-17: a first run that did not count ($0.431828, the hybrid arm stopped at 4 of 20 for lack of credits) and a rerun on one provider ($0.839758, 40 analyses). It is never run in these labs; lab w6l2 builds the config it read.

**Not in these labs.** The rest of the chapter stays in the chapter:

- [§1](https://scout.edgelab.one/learn/ai-engineering/week-6/#1-setup-and-a-tour-of-the-shipped-code-1-h-0): setup and the tour of the shipped code; [§2](https://scout.edgelab.one/learn/ai-engineering/week-6/#2-filings-into-chunks-chunks-into-bm25-nothing-from-the-future-15-h-0-shipped), [§3](https://scout.edgelab.one/learn/ai-engineering/week-6/#3-dense-vectors-fusion-a-reranker-and-the-arm-knob-1-h-0-shipped) and [§4](https://scout.edgelab.one/learn/ai-engineering/week-6/#4-what-review-found-in-the-shipped-code-05-h-0-shipped): chunks, BM25, dense vectors, fusion, the reranker and what review found, all shipped in the base.
- [§5](https://scout.edgelab.one/learn/ai-engineering/week-6/#5-the-scoping-page-corpus-permissions-freshness-threats-1-h-0), the scoping page, and [§6](https://scout.edgelab.one/learn/ai-engineering/week-6/#6-thirty-labelled-queries-and-recall-for-four-retrievers-25-h-0)'s thirty labelled queries and recall table: written by hand, and labelling is a human task. Lab w6l3 builds the script that generated the twelve numeric queries; running it against EDGAR and a built index stays in the chapter.
- §7's spec file, `evals/specs/citation_accuracy.md`, written by hand in the shape of the other specs. Lab w6l1 builds the grader it describes.
- §8's paid runs and ADR-009, with its pre-registration, amendment and result. Lab w6l2 builds the config the runs read.
- [§9](https://scout.edgelab.one/learn/ai-engineering/week-6/#9-what-changed-under-you-the-teacher-arm-the-dataset-release-and-providers-05-h-0): the teacher arm, the dataset release and providers. The measured costs are in [Week 6 cash](https://scout.edgelab.one/learn/ai-engineering/week-6/#week-6-cash-as-measured-by-the-author).

**`tests/test_week6.py` is red until the week ends.** It covers the whole chapter: 29 cases, 3 passing at `week-6-start`.

| State | test_week6 passing (of 29) |
|---|---|
| `week-6-start` | 3 |
| the w6l1.1 stub | 3 |
| after w6l1.1, .2, .3 | 3, 3, 21 (the grader cases look the grader up in the registry, which w6l1.3 fills) |
| after w6l2.1, .2 | 21, 22 (the config case reads the arms, the graders and the header) |
| after w6l3.1 to .4 | 22 (the generator writes the query set from the EDGAR data dir, which the labs do not have) |

The 7 still red at the end are the scoping page, the query set, the spec and ADR-009, written by hand. `tr lab next` runs the repo suite at the end of each lab and leaves out the tests that lab cannot turn green yet: those 7 always, with `test_unregistered_citation_hook_is_a_clear_error`, which the author deleted at `week-6-end` (`[suite] deselect` in [`lab.toml`](../lab.toml)), plus the config case after lab w6l1.

Commands run from the root of your tradingresearch clone; this week's folder is `labs/w6/`. `tr lab` drives the exercises: `tr lab start w6l1`, then `tr lab verify` until green and `tr lab next`, through w6l2 to w6l3. All commands, and what to do when one refuses: [labs/README.md](../../README.md). Hints unlock after failed runs (two for the first, five for the second), the solution after ten or once green.

The start of the week, run for real: the [walked-through session](../session/session.toml), with what each command printed in [`session/`](../session/).

Concepts: [index](concepts.md). Reading: the chapter, [Week 6](https://scout.edgelab.one/learn/ai-engineering/week-6/). How the folder is built and proved: [README](../README.md).
