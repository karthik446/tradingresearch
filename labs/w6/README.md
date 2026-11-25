# Week 6 labs: the folder

Three labs, nine exercises, for the code half of the chapter's §7 (the `citation_accuracy` grader), the config of §8 (the retrieval experiment, pre-registered before the author's paid run) and the script of §6 that generated the numeric queries. The pages the learner reads are in [`pages/`](pages/index.md). This file is the folder itself: what is in it, how it was built, how to prove it.

## Exercises

| Exercise | What the learner does | Edits | Wrong fixes |
|---|---|---|---|
| [w6l1.1](exercises/w6l1.1-the-numbers-a-passage-writes/) | Read every number a passage writes, in order, as floats: separators dropped, decimals kept, signs never read | `evals.py` | 22 |
| [w6l1.2](exercises/w6l1.2-the-two-reasons/) | Grade the claims citing a chunk id: `not_retrieved` before `number_mismatch`, the share supported, sorted reasons first | `evals.py` | 25 |
| [w6l1.3](exercises/w6l1.3-no-score-and-the-registry/) | Give no score to a reply with no graded claim or that did not parse; an arm without passages; register the grader | `evals.py` | 18 |
| [w6l2.1](exercises/w6l2.1-two-arms-one-knob/) | Write a none arm and a hybrid arm on one analyze-3 prompt that differ in the retrieval knob only | `experiments/retrieval.toml` | 19 |
| [w6l2.2](exercises/w6l2.2-graders-cluster-and-the-pre-registration/) | Name the four code graders once each, write the cluster out, and the unit, primary metric and decision above the first key | `experiments/retrieval.toml` | 25 |
| [w6l3.1](exercises/w6l3.1-the-number-as-the-table-prints-it/) | Render a company-facts value as a table prints it (whole millions with a separator, no sign; per-share to two decimals) and quote the first row whose label and first value cell match, 25 words at most | `evals/make_numeric_queries.py` | 18 |
| [w6l3.2](exercises/w6l3.2-the-quarters-own-fact/) | From a companyfacts file, the row a 10-Q reports for its own quarter: the latest end date, an instant or 80 to 100 days, the concepts tried in order | `evals/make_numeric_queries.py` | 17 |
| [w6l3.3](exercises/w6l3.3-the-first-session-after/) | The first session whose close is at or after the moment a filing became available, from the exchange calendar | `evals/make_numeric_queries.py` | 12 |
| [w6l3.4](exercises/w6l3.4-twelve-rows-fewest-first/) | Pick COUNT rows one concept at a time from the ticker with the fewest rows so far, capped per ticker, never a pair twice, a stop with counts | `evals/make_numeric_queries.py` | 15 |

### Part A

117 wrong fixes: 69 in w6l1 (23, 27, 19), 48 in w6l2 (19, 29).

61 are `before: RED (author)`, written with the exercise (w6l1 12, 14, 12; w6l2 12, 11). 29 come from a break pass against the finished checks (`before: RED (independent break pass)`; w6l1 6, 5, 6; w6l2 6, 6), all red when first tried.

17 come from an independent read of part A by a reader who did not write it (`before: GREEN (independent read)`; w6l1 4, 4, 0; w6l2 1, 8): each passed the checks as they then stood and now has a test that catches it. 8 more come from a second independent read by another reader (`before: GREEN (independent read 2)`; w6l1 1, 2, 1; w6l2 0, 4). 1 more passed the break pass (`before: GREEN (independent break pass)`, in w6l1.2: a chunk of a retrieved filing that was not retrieved) and 1 passed the author's own (`before: GREEN (author)`, in w6l1.2: a share divided by every claim of the reply instead of the graded ones).

Two valid alternatives were made red on purpose by the read: a tokeniser that drops `2025-2026` as a number (w6l1.1) and arms not named `none` and `hybrid` (w6l2.1), which the chapter, the observe output and the decision record read by name.

Every wrong fix is red with its `expect:` and passes the earlier exercises of its lab, so its own check is the one that catches it (checked in a scratch clone; `prove.py` checks the first part, not the second). Two w6l2.2 wrong fixes were dropped rather than kept: a config with no `cluster` key is not wrong (`experiment.load` defaults it to `ticker`), and `cluster = "session"` makes the loader refuse the whole file, so w6l2.1's check fails on it first.

Alternatives that are right but not the reference, each green: w6l1.1 3 (a tokeniser, another regex, a scan by hand), w6l1.2 2 (the failure reason inline in `grade`, `math.isclose` with a relative tolerance), w6l2.1 4 (the arms in the other order, other arm names, the knob inline, the model set on each arm), w6l2.2 2 (the rule in other words, the cluster after the graders).

### Part B

Lab w6l3 rebuilds `evals/make_numeric_queries.py`, the script that wrote the twelve numeric rows of the chapter's thirty labelled queries, in four exercises; `candidates` and `main` are given, since they only glue the four functions to the EDGAR folder and the index. 69 wrong fixes: 21, 18, 13, 17.

22 are `before: RED (author)`, written with the exercise (7, 5, 4, 6). 32 come from a break pass against the finished checks (`before: RED (independent break pass)`; 8, 9, 8, 7), all red when first tried. 8 come from an independent read by a reader who did not write it (`before: GREEN (independent read)`; 3, 3, 0, 2). 7 more come from a second independent read (`before: GREEN (independent read 2)`; 3, 1, 1, 2), among them the two author candidates first dropped as near-equivalent (w6l3.1, the 25 words counted over the whole line rather than the quote) or as not wrong on real data (w6l3.2, no filter on the form: a 10-K's accession holds a qualifying cash row), both now caught by a test.

Every wrong fix is red with its `expect:`. Alternatives that are right but not the reference, each green: w6l3.1 2 (`divmod` and `format`, a regex-cleaned value and an explicit loop over the words; per-share first and integer millions through `int`, stripped cells and a generator over the qualifying rows), w6l3.2 2 (a helper that says whether a row is the quarter, rows sorted newest first; `try`/`except` on the lookups and `max` over the rows), w6l3.3 2 (a bounded for loop over the next year of dates; `while True` with an early return), w6l3.4 2 (a `Counter`, sorted options and an early return; the candidates grouped per concept up front).

Two checks give each call five seconds (`numeric.capped`, an interval timer that raises an exception `except Exception` does not catch): `first_session_after` written as a loop that never moves to the next day, and `pick` written without a stop when a round adds nothing, fail with a message instead of hanging the check.

## Layout

```
labs/w6/
  lab.toml                      base = "week-6-start", lab titles, pages, goals and sections, [unlock], [suite] deselect, [labs.w6l1.suite] deselect, [end]
  conftest.py                   marks every test in this folder `lab` (plain `pytest -q` does not run them) and installs the offline guard before any test module imports learner code
  data/fakea.context.json       the FAKEA ticker-day context: week 5's rows and headlines
  data/retrieved.json           the three BM25 passages (k 3) the recorded call was sent: the Gizmo recall 8-K, the statement of operations of the exhibit 99.1, the 10-Q's MD&A
  data/analyze3.request.json    one recorded analyze-3 request (claude-sonnet-5.5, the passages before the prompt's closing line, 2026-11-17, $0.028106) and
  data/analyze3.reply.json        its reply: 12 claims, all passing claims_valid, none citing a passage
  data/models.json              the model's /models price row, recorded with the exchange
  pages/                        index.md, w6l1.md and w6l2.md (one page per lab), concepts.md
  tools/offline.py              the offline guard: socket connections and DNS, subprocesses, os spawns and the real httpx transports raise Blocked and are counted
  tools/fakea.py                the context, the passages, the recorded reply as a sample, hand-built claims and replies, and the $0 replay of one arm of a config (`replay`): the real adapter, every request answered with the recorded reply, the recorded passages standing in for the arm's knob
  tools/observe.py              observe: `grader` (w6l1), `retrieval` (w6l2); installs the offline guard first
  tools/numeric.py              lab w6l3's inputs: the recorded exhibit 99.1 table, a hand-built FakeA 10-Q statement, companyfacts-shaped facts for FakeA (three accessions, next year's filings, nine-month and comparative rows) and Gizmo, the availability moments, a six-record index and an EDGAR folder, the generator loaded by path, and `capped`
  tools/observe_numeric.py      observe for lab w6l3: the four functions on the hand-built inputs, then candidates and pick end to end; a function not written yet is reported and the rest still runs
  session/session.toml          the walked-through session on the pages: its steps, each one's `run` and its `output` file, 01-start.txt to 06-after-next.txt
  exercises/w6lN.K-<slug>/
    exercise.toml               id, title, effect, goal, what_tested, writes, show_tests, lab, concepts, touches, check, observe, paid, fixtures, origin, red_expect
    stub/                       the week-6-end file the exercise touches with this exercise's part and the later ones cut out: `evals.py` (w6l1.1 to w6l1.3), `experiments/retrieval.toml` (w6l2.1), `evals/make_numeric_queries.py` (w6l3.1 to w6l3.4); w6l2.2 has none and builds on the learner's file
    expected_output/            fail.txt (the red run on the stub, or on the previous exercise's reference) and pass.txt (the solution's green run), captured by capture.py
    test_w6lN_K.py              the check; its assertion messages are the FAIL messages
    hints.md                    two hints, each under a `## Hint N` heading: the idea, no code
    solution.diff               the reference change, applied with `git apply` on the stub or the previous state
    wrong/*.diff                known wrong fixes, each with why / expect / before headers (prove.py runs them)
```

**The base.** `base = "week-6-start"` makes the first `tr lab start w6l1` set the repo's files to that tag and commit them, so week 6 does not depend on the learner's week-5 code. `week-6-start` already has the retrieval package of §2 to §4 (chunks, BM25, dense vectors, fusion, the reranker, the `[arms.retrieval]` knob and `masking.Augmented`, which puts the passages before the prompt's closing line); its `evals.py` has no citation grader and no `passage_numbers`, `experiments/retrieval.toml` does not exist, and `retrieval.evaluate.citation_grader()` refuses because nothing is registered. `pyproject.toml` and `uv.lock` change at the tag, so the first start asks for `uv sync`.

**The data.** The five files in `data/` are byte copies of the repo's `tests/fixtures/week6/`. Only the reply is model output. `week-6-start`'s `.gitignore` has `data/`, so a learner's own `data/` stays untracked; this folder is tracked on the labs branch.

**The replay.** `fakea.replay` runs the real `experiment.run_arms` on one arm of the config over the FAKEA item, one session, and answers every request with the recorded reply through the real adapter's transport. A retrieval arm gets the three recorded passages in place of what its knob would retrieve, with no index and no embedder; the none arm gets none. Each request it was sent is kept, so a check can compare it with the recorded request, byte for byte or without its passages.

## Observe

`python labs/w6/tools/observe.py grader` (lab w6l1) prints the numbers `passage_numbers` reads in each of the three recorded passages, then scores eleven hand-made claims one at a time against the retrieval arm's grading view, then three of them together, the recorded reply, a reply that did not parse and a claim in the none arm; last, whether the grader is in the registry and what `evals.graders` builds from the name. What moves: `NotImplementedError` in every passage → `30, 2026, 30, 2025, ..., 3210, 2816, ...` for the statement, `10, 2, 6, 1045, 2, 2980, 30, 2026, 5.1` for the 10-Q and `2.02, 6, 2026` for the 8-K (w6l1.1); `grade` raising on every claim → `1.000` for the six that hold, `0.000  number_mismatch` for three, `0.000  not_retrieved` for the unseen chunk, `0.333  not_retrieved, number_mismatch: 2 of 3 claims citing passages fail` for three together, and `1.000  0 claims citing passages`, a `TypeError` and a `KeyError` where there is nothing to grade (w6l1.2); those three → `CannotGrade: no_claims: none of 12 claims cites a passage`, `CannotGrade: no_claims: the reply did not parse (not_json)` and `0.000  not_retrieved` in the none arm, with `citation_accuracy` of kind `code` built from the registry (w6l1.3).

`python labs/w6/tools/observe.py retrieval` (lab w6l2) loads `experiments/retrieval.toml` and prints its arms with their retrieval knob, the graders, the cluster and the pre-registration lines above the first key, then replays each arm and prints the request it sent against the recorded one and each scored grader's mean and n; last, what `citation_accuracy` says of the recorded reply. What moves: the load refused, missing arms → 2 arms, `none ... no retrieval` and `hybrid ... hybrid k 5 index sha256:71917448df40d8…`, the none request `without its passages` and the hybrid request `byte for byte`, `parsed 1.000 (1)` in both (w6l2.1); graders `['parsed']` and pre-registration `(none)` → the four graders, the Unit, Primary, Decision and Cap lines, `all_claims_valid`, `claims_valid` and `parsed` at `1.000 (1)` in both arms, and `CannotGrade: no_claims: none of 12 claims cites a passage` (w6l2.2).

`python labs/w6/tools/observe_numeric.py` (lab w6l3) runs the four functions on the inputs of `tools/numeric.py` in the order the lab writes them, then `candidates` and `pick`. What moves: `not written yet` → the sample values rendered and each concept's row quoted from the two FakeA tables (w6l3.1); the six FakeA facts and Gizmo's (w6l3.2); a date per document and per probe, and `candidates` finding 8 rows (w6l3.3); `pick` with COUNT 4 `FAKEA revenue, GIZMO net_income, FAKEA eps_diluted, GIZMO cash` and with COUNT 12 the stop `only 4 numeric rows can be generated, 12 wanted` (w6l3.4).

## The suite gate

`tests/test_week6.py` (29 cases) covers the whole chapter and is red until the week ends. Passing, measured in a scratch copy of `week-6-start`: 3 at the base, on the w6l1.1 stub, and after w6l1.1 and w6l1.2 (the grader cases look the grader up in the registry); 21 after w6l1.3; 21 and 22 after w6l2.1 and w6l2.2.

| Deselected | Where | Why |
|---|---|---|
| `test_the_retrieval_experiment_compares_no_passages_with_hybrid_k5` | `[labs.w6l1.suite]` (after lab w6l1) | reads `experiments/retrieval.toml`, which lab w6l2 writes |
| `test_the_scoping_doc_covers_corpus_permissions_freshness_scope_and_threats`, `test_the_query_set_holds_30_valid_rows_over_at_least_two_kinds`, `test_every_gold_quote_resolves_in_the_local_index`, `test_the_citation_accuracy_spec_says_what_counts_as_supported`, `test_adr_009_records_the_options_the_decision_and_the_readings`, `test_adr_009_has_a_recall_table_per_retriever`, `test_adr_009_has_the_paired_experiment_table` | `[suite]` (every lab) | the scoping page, the query set and its gold quotes, the spec file and ADR-009, written by hand from §5 to §8; lab w6l3 writes the generator of the numeric queries, not the query set, which it would write from the EDGAR data dir and the built index the labs do not have |
| `tests/test_retrieval_dense.py::test_unregistered_citation_hook_is_a_clear_error` | `[suite]` (every lab) | pins at `week-6-start` that no grader is registered under `citation_accuracy`; the author deleted it at `week-6-end`, when lab w6l1 registers one, and a lab does not edit the repo's tests |

The cases still red at the end of each lab are exactly these: 9 after w6l1 (909 passed, 3 skipped, 2 deselected by the repo itself when none of them is deselected), 8 after w6l2 and after w6l3 (910 passed). Neither w6l2 nor w6l3 needs a suite list of its own.

**End state.** `[end] tag = "week-6-end"`, and its `files` are the three files the labs write: `src/tradingresearch/evals.py`, `experiments/retrieval.toml` and `evals/make_numeric_queries.py`. After the last exercise with the reference solutions applied, both equal the tag byte for byte; a valid solution of your own need not match it.

## What the labs do not cover

§1 (setup and the tour), §2, §3 and §4 (the retrieval package, shipped in the base). §5 (the scoping page) and §6's thirty labelled queries and recall table: written by hand, and labelling is a human task; lab w6l3 builds the script that generated the numeric twelve, not its run against EDGAR. §7's spec file, `evals/specs/citation_accuracy.md`. §8's paid runs (the author's, $1.271586 for a run that did not count and its rerun; they need the reader's own key) and ADR-009 with its amendment and result; lab w6l2 builds the config the runs read. §9 and §10. The files that change at `week-6-end` but no exercise writes: `README.md`, `docs/runbook.md`, `docs/measured-costs.md` and the deleted hook test.

## Prove the folder

From the root of a clean clone (`uv sync` done):

```bash
uv run python labs/tools/prove.py w6
```

It copies the clone into temp folders and runs the chain (each stub red with `red_expect`, `solution.diff` green, earlier checks of the same lab still green, every `wrong/*.diff` red with its `expect:`), the end state (the 3 `[end]` files equal `week-6-end`), the hint guard, the captured output and the session. It copies the files git tracks or has not ignored (`git ls-files -co --exclude-standard`), so a change you have not committed is proved too; untracked ignored files are not copied.

The hint guard is a string match: it rejects a hint that repeats a `solution.diff` added line of 12 or more characters, or holds a code fence longer than one line. It does not judge whether prose dictates the answer; that is a reading job.

**Captures for the site.** As in week 1 (see [labs/w1/README.md](../w1/README.md)): each exercise's `expected_output/fail.txt` and `pass.txt`, and the walked-through session in `session/`. `python labs/tools/capture.py w6 --leakcheck` checks that no `solution.diff` added line of 12 or more characters appears in the page text, the shown tests' surroundings, the captures or the session.

## Reading

The week's reading is the published chapter, [Week 6](https://scout.edgelab.one/learn/ai-engineering/week-6/). These labs are the generator of its [§6 Thirty labelled queries](https://scout.edgelab.one/learn/ai-engineering/week-6/#6-thirty-labelled-queries-and-recall-for-four-retrievers-25-h-0), the code of its [§7 The citation_accuracy grader and its spec](https://scout.edgelab.one/learn/ai-engineering/week-6/#7-the-citation_accuracy-grader-and-its-spec-15-h-0) and the config of [§8 Pre-register, run once, a run that did not count, and the rerun](https://scout.edgelab.one/learn/ai-engineering/week-6/#8-pre-register-run-once-a-run-that-did-not-count-and-the-rerun-2-h-the-authors-paid-runs-cost-1271586), with the arm knob of [§3](https://scout.edgelab.one/learn/ai-engineering/week-6/#3-dense-vectors-fusion-a-reranker-and-the-arm-knob-1-h-0-shipped).
