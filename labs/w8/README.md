# Week 8 labs: the folder

Two labs, four exercises, for the written half of the chapter's §7 (`experiments/routing.toml`: a plain baseline, a routed arm and a cached arm that each change one thing, and a cap read off the shipped pre-flight) and §8 (ADR-011 up to its Decision: the pre-registration, the two tables with every cell awaiting the run, and readings that name only `tr` commands and columns that exist). The paid run of §9 is the author's and is never a lab. The pages the learner reads are in [`pages/`](pages/index.md). This file is the folder itself: what is in it, how it was built, how to prove it.

## Exercises

| Exercise | What the learner does | Edits | Wrong fixes |
|---|---|---|---|
| [w8l1.1](exercises/w8l1.1-three-arms-one-change-each/) | Write the `[[arms]]` of `experiments/routing.toml` on the lab's ten invented tickers and four sessions: a plain baseline first, a routed arm that moves only the analyze step to the cheaper model (the baseline model as fallback), a cached arm that adds only a cache TTL; one prompt on all; a header that names each arm beside its one change, the `TODO(w8l1.1)` lines gone | `experiments/routing.toml` | 19 |
| [w8l1.2](exercises/w8l1.2-the-cap-off-the-pre-flight/) | Run the plan at the probe cap of $0.01, read every arm's floor off the refusal and set `max_usd_per_arm` at the cent that clears the largest floor, close above it; the `TODO(w8l1.2)` line gone | `experiments/routing.toml` | 15 |
| [w8l2.1](exercises/w8l2.1-the-pre-registration/) | Write the **Pre-registration** paragraph of ADR-011 before the run: the metric, the rule by name, the margin, the item count and the cap of the learner's own `routing.toml`, the discordant rate the items cover at that margin, and what a pass is and is not; the decision left awaiting the run; the `TODO(w8l2.1)` comments gone | `docs/adr/ADR-011-model-routing.md` | 20 |
| [w8l2.2](exercises/w8l2.2-the-tables-and-the-readings/) | Fill the table slot: the routing comparison table (a column per arm, a row per reading) and the judge sync/batch table, every cell awaiting the run; rewrite the readings so each names the `tr` command and the column it will be read from, on views that print that column; the `TODO(w8l2.2)` comment gone | `docs/adr/ADR-011-model-routing.md` | 19 |

### Part A

73 wrong fixes: 34 in w8l1 (19, 15), 39 in w8l2 (20, 19).

49 are `before: RED (author)`, written with the exercise (w8l1 14, 10; w8l2 13, 12), red when first tried. 24 come from a break pass against the finished checks by a finisher who did not write them. 19 were red already (`before: RED (finisher's break pass)`): in w8l1.1 the cached arm twice, a fourth arm with both knobs, an arm that changes nothing, the arms named below the header, the chapter's tickers; in w8l1.2 the baseline's cent, the three floors summed, the cap in cents, the cap in a comment; in w8l2.1 two margins, the tickers as the items, the config moved and the ADR did not, the cap moved and the ADR did not, the floor as the cap, the label as a heading; in w8l2.2 n/a on the routed arm, the tables in a comment, the judge table transposed, `served-model` off the model view. 5 were green and each hardened a check (`before: GREEN (finisher's break pass)`): the `TODO(w8l1.2)` marker left beside a right cap (w8l1.2 now asserts the marker gone), the `TODO(w8l2.1)` top comment left (w8l2.1 asserts both of its comments gone), the run named on a path that does not exist (w8l2.2 asks for `tr exp run experiments/routing.toml`), a column for an arm the config lacks (w8l2.2 asks that every routing column be an arm) and the `TODO(w8l2.2)` slot comment left (asserted gone).

Every wrong fix is red with its `expect:` and passes the earlier exercises of its lab, so its own check is the one that catches it (checked in a scratch clone; `prove.py` checks the first part, not the second). Alternatives that are right but not the reference, each green: w8l1.1 3 (the arms in another order with a 1-hour cache and the route's three keys spelled out on one line; four arms named `baseline`, `haiku-analyze`, `cache-5m` and `cache-1h`, each with `model` repeated on the arm, the route as its own table; the arms with `thesis_prompt` set on each), w8l1.2 4 (caps of $3.10, $3.50 and $3.77, the last the largest cent inside the announced quarter above the largest floor; the cached arm's bound rounded up to $3.45), w8l2.1 5 (another wording of the paragraph; the paragraph on a four-arm, thirty-item config with its own numbers; a two-sided sizing; the paragraph as a bulleted list under its label; the reference hard-wrapped at 72 columns), w8l2.2 5 (the arm names backticked in the header; a four-arm table with blank first header cell and the readings in another order; another wording of the readings; bold column names with the readings re-bulleted; the reference hard-wrapped at 72 columns). One cap is announced red on the w8l1.2 page rather than left to be found: $3.78, one cent past the quarter above the largest floor.

## Layout

```
labs/w8/
  lab.toml                      base = "week-8-start", lab titles, pages, goals and sections, [unlock], [suite] deselect, [labs.w8l1.suite] deselect, [end]
  conftest.py                   marks every test in this folder `lab` (plain `pytest -q` does not run them) and installs the offline guard before any test module imports learner code
  data/context.json             one invented indicator snapshot and its SOURCES rows, copied to every ticker-day of the learner's config (ticker and session substituted); what the pre-flight prices is the size of the rendered prompt, not the values
  data/headlines.json           three invented headlines per New York day, 2026-11-09 to 2026-11-13, stored for every ticker of the learner's config with the company name substituted; the lab's sessions are 11-10 to 11-13 and a session's news window opens at the previous close
  pages/                        index.md, w8l1.md and w8l2.md (one page per lab), concepts.md
  tools/offline.py              the offline guard: socket connections and DNS, subprocesses, os spawns and the real httpx transports raise Blocked and are counted
  tools/fakea.py                the invented data staged on the learner's arms through experiment.stage, the shipped pre-flight run on them, invented trace.Call rows for the `tr usage` views, the shipped `tr` parser for the commands an ADR names, the ADR readers the checks share, and `capped`, an interval timer around one call of the learner's code
  tools/observe.py              observe: `plan` (w8l1), `adr` (w8l2); installs the offline guard first
  session/session.toml          the walked-through session on the pages: its steps, each one's `run` and its `output` file, 01-start.txt to 06-after-next.txt
  exercises/w8lN.K-<slug>/
    exercise.toml               id, title, effect, goal, what_tested, writes, show_tests, lab, concepts, touches, check, observe, paid, fixtures, origin, red_expect
    stub/                       the file the exercise touches with this exercise's part and the later ones cut out: `experiments/routing.toml` (w8l1.1: the keys set, no arms, a TODO header; the file does not exist at the base), `docs/adr/ADR-011-model-routing.md` (w8l2.1: the five other labels written, a TODO slot for the paragraph and one for the tables); w8l1.2 and w8l2.2 have none, each starts from the previous exercise's reference
    expected_output/            fail.txt (the red run on the stub, or on the previous exercise's reference) and pass.txt (the solution's green run), captured by capture.py
    test_w8lN_K.py              the check; its assertion messages are the FAIL messages
    hints.md                    two hints, each under a `## Hint N` heading: the idea, no code
    solution.diff               the reference change, applied with `git apply` on the stub or the previous state
    wrong/*.diff                known wrong fixes, each with why / expect / before headers (prove.py runs them)
```

**The base.** `base = "week-8-start"` makes the first `tr lab start w8l1` set the repo's files to that tag and commit them, so week 8 does not depend on the learner's week-7 code. `week-8-start` already has the route and cache knobs, the cost table, the batch judge and the plan pre-flight of §2 to §6 (shipped); `experiments/routing.toml` and `docs/adr/ADR-011-model-routing.md` do not exist there, and `tests/test_week8.py` is red until the week ends. `pyproject.toml` and `uv.lock` do not change between `week-7-end` and `week-8-start`, so no `uv sync` is asked for.

**The data.** Both files in `data/` are invented for companies that do not exist (FakeA Corp to FakeJ Corp); neither holds the author's news, a real quote or a model's reply. The checks and observe copy them to every ticker-day of the learner's config, so the pre-flight runs on the learner's arms as `tr exp run` would before its first call, for $0 and with no call after it. `TR_LAB_DATA` points the tools at another folder.

**The timer.** `fakea.capped` runs one call of the learner's code under an interval timer (five seconds in the checks): a loop that never ends fails the check with a message instead of hanging it.

## Observe

`python labs/w8/tools/observe.py plan` (lab w8l1) loads `experiments/routing.toml` through `experiment.load` and prints each arm's step models, fallback and cache beside the baseline's with the keys it differs in, then stages every arm on the invented ticker-days and runs `experiment.plan` twice, with no cap for every arm's floor and bound and at the probe cap of $0.01 for the refusal `tr exp run` prints before its first call, then the learner's cap against those floors. What moves: `experiment.load refused experiments/routing.toml: missing ['arms']` → `3 arms, 10 tickers x 4 sessions = 40 items per arm`, the arm table with `(the baseline)`, `route` and `cache` as what each arm differs in, `arm sonnet floor $2.978320 bound $3.315160 smallest whole cent over the floor $2.98` (routed `$1.389460`, cached `$3.022920`), the three refusals at $0.01 and `your cap $0.01 is under the floor of ['sonnet', 'routed', 'cached']: \`tr exp run\` exits 2 before its first call` (w8l1.1); `your cap $3.03 clears every floor and sits within a quarter of the largest ($3.022920): the run would start; the cap is a ceiling it stays under, not a forecast of what it spends` (w8l1.2). The floors are the lab's, on invented prompts: the chapter's $3.00 is under the lab's largest.

`python labs/w8/tools/observe.py adr` (lab w8l2) reads the first `docs/adr/ADR-011-*.md` the way `tests/test_week8.py` reads it and prints the six labels and which are present, the options counted, the pre-registration paragraph's numbers beside the config's and the ψ it is sized for, each table's columns and rows, then every backticked `tr ...` mention through the shipped parser with the columns a `tr usage --by` view prints beside the columns the sentence claims. What moves: `**Pre-registration        MISSING`, `no **Pre-registration** paragraph`, `no routing table with the columns ['cached', 'routed', 'sonnet']` and `0 backticked \`tr ...\` mention(s)` → `all_claims_valid named: True; NoWorseThan named: True; margin: 0.15`, `items per arm: config 40, named True; cap: config $3.03, named True`, `sizing at margin 0.15 on 40 items: covers ψ <= 0.1454 one-sided (6.19ψ/m²), ψ <= 0.1146 two-sided (7.85ψ/m²)` and `the paragraph says it is sized for ψ <= 0.14` (w8l2.1); `the routing table: columns ['metric', 'sonnet', 'routed', 'cached'], 5 rows` with each row's cells (`row thesis changed  n/a | awaiting experiment | awaiting experiment`), `the judge table: columns ['judge', 'sync', 'batch'], 3 rows` (`row turnaround  awaiting run | n/a`), six mentions that parse with the columns each view prints, and the column claims `--by arm: has \`cost\`: holds`, `--by step: has \`p50\`: holds`, `--by call: lacks \`served-model\`: holds` (w8l2.2). Exits 0 in every mode: it shows what the files say, the exercise's check decides.

## The suite gate

`tests/test_week8.py` (21 cases) covers the whole chapter and is red until the week ends. Passing, measured in a scratch copy of `week-8-start`: 15 at the base and on the w8l1.1 stub; 17 after w8l1.1 and after w8l1.2 (the two config cases); 19 after w8l2.1; 21 after w8l2.2. The six red at the base are the contract on the two files these labs write, and the lab's invented config and ADR satisfy them: `tests/test_week8.py` is not deselected anywhere.

| Deselected | Where | Why |
|---|---|---|
| `test_adr_011_records_the_options_the_decision_and_the_readings`, `test_adr_011_preregisters_the_rule`, `test_adr_011_has_the_routing_comparison_table`, `test_adr_011_has_the_judge_sync_vs_batch_table` | `[labs.w8l1.suite]` (after lab w8l1) | ADR-011, which lab w8l2 writes |
| `tests/test_week6.py::test_every_gold_quote_resolves_in_the_local_index` | `[suite]` (every lab) | needs the retrieval index under `data/retrieval`, which the labs do not build; weeks 6 and 7 deselect it for the same reason |

The cases still red at the end of each lab are among these and nothing else: 4 after w8l1 (the ADR cases), 0 after w8l2. No list of its own for lab w8l2.

**End state.** `[end] tag = "week-8-end"` and its `files` are empty: both files part A writes are the learner's own, not the tag's. `experiments/routing.toml` is written on the lab's invented tickers and four sessions with a cap read off the lab's pre-flight, where the tag holds the author's tickers and the author's cap, as week 7 excluded `experiments/injection.toml`; ADR-011 is written up to its Decision with every table cell awaiting the run, where the tag holds the author's measured numbers. Part B (lab w8l3) starts from this end state, the learner's `routing.toml` and the ADR with its awaiting cells. The `week-8-end` files no lab writes are `README.md`, `docs/runbook.md` and `docs/measured-costs.md`, written by hand.

## What the labs do not cover

§1 (setup and the tour), §2 to §6 (the route knob and the fallback, the cache knob and the cache-write premium, the cost table with cost per item and p50/p95, the batch judge, the plan pre-flight and the refusal review found: shipped in the base and read through observe, not written). §4's and §5's measured numbers. §9's paid run (the author's, at the cost the chapter reports; it needs the author's own key and is never a lab), the rule read on its results and ADR-011's Decision and Consequences as the author wrote them after the run; the labs stop at the pre-registration and the tables that wait for it. §10 (what stays on OpenRouter and where week 9 starts). The judge sync/batch reading is a table of waits here, as the chapter leaves it unmeasured.

## Prove the folder

From the root of a clean clone (`uv sync` done):

```bash
uv run python labs/tools/prove.py w8
```

It copies the clone into temp folders and runs the chain (each stub red with `red_expect`, `solution.diff` green, earlier checks of the same lab still green, every `wrong/*.diff` red with its `expect:`), the end state (no `[end]` files to compare), the hint guard, the captured output and the session. It copies the files git tracks or has not ignored (`git ls-files -co --exclude-standard`), so a change you have not committed is proved too; untracked ignored files are not copied.

The hint guard is a string match: it rejects a hint that repeats a `solution.diff` added line of 12 or more characters, or holds a code fence longer than one line. It does not judge whether prose dictates the answer; that is a reading job.

**Captures for the site.** As in week 1 (see [labs/w1/README.md](../w1/README.md)): each exercise's `expected_output/fail.txt` and `pass.txt`, and the walked-through session in `session/`. `python labs/tools/capture.py w8 --leakcheck` checks that no `solution.diff` added line of 12 or more characters appears in the site fields, the shown tests' surroundings, the captures or the session.

## Reading

The week's reading is the published chapter, [Week 8](https://scout.edgelab.one/learn/ai-engineering/week-8/). These labs are the written half of its [§7 Write experiments/routing.toml](https://scout.edgelab.one/learn/ai-engineering/week-8/#7-write-experimentsroutingtoml-three-arms-each-isolating-one-thing-1-h-0) and [§8 Write ADR-011's pre-registration and commit it before you pay](https://scout.edgelab.one/learn/ai-engineering/week-8/#8-write-adr-011s-pre-registration-and-commit-it-before-you-pay-2-h-0), on the pre-flight of [§6 The plan pre-flight and the refusal review found](https://scout.edgelab.one/learn/ai-engineering/week-8/#6-the-plan-pre-flight-and-the-refusal-review-found-1-h-0-shipped).
