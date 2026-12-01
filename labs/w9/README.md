# Week 9 labs: the folder

Lab w9l1 (two exercises) is the code half of the chapter's §2: the scorecard export, `report.export` and `report.export_text` as aggregates only and byte-identical JSON, then `tr report --export PATH` with `--force`, the refusal and the help fixture. Lab w9l2 (three exercises) is the code half of §5: `ci/release_check.py`, the release checklist as code, graded on invented git repos built in a scratch folder. Lab w9l3 (three exercises) is the record of §3, §4 and §6: the decision record, the README's architecture and reader setup, and the write-up, each with its claims in a typed ```toml table checked against the shipped code or invented data; the prose is not graded.

## Exercises

| Exercise | What the learner does, and what the check grades | Edits | Wrong fixes | Fair rewrites |
|---|---|---|---|---|
| [w9l1.1](exercises/w9l1.1-aggregates-only-export/) | Write `card_export`, `export` and `export_text` in the export section of `src/tradingresearch/report.py`. Graded on both datasets, `since` set and `None`: one entry per card with a graded trade; every number equal to the shipped functions behind the printed card (to 1e-9); only arms and horizons as strings; `stream_from` the ISO date or null; sorted keys, two-space indent, one trailing newline, NaN refused | `src/tradingresearch/report.py` | 23 | 3 |
| [w9l1.2](exercises/w9l1.2-the-export-command/) | Add `--export PATH` and `--force` to `tr report`: the refusal first (exit 2, stderr, nothing printed, file untouched), the export after the report of exactly the printed cards, the count line or the empty line, and the help fixture regenerated. Graded in-process through `cli.main` in a scratch data dir with the invented cards served to the report | `src/tradingresearch/commands/report.py`, `tests/fixtures/help/report.txt` | 17 | 3 |
| [w9l2.1](exercises/w9l2.1-the-five-repo-checks/) | Write `check_license`, `check_readme_licences`, `check_disclaimer`, `check_gitignore` and `check_tracked_data` in the new `ci/release_check.py`. Graded on both invented repos through the shipped `main`: the five exact ok lines, then one break at a time with only the broken check failing and its FAIL naming what is wrong (the licence, `README.md`, the uncovered paths, the tracked files, at most 10), and the chapter's exact `tracked_data` line | `ci/release_check.py` | 23 | 5 |
| [w9l2.2](exercises/w9l2.2-secrets-and-the-reader-setup/) | Write `check_secrets` (tracked text files only, hits named `path:line (pattern)` and never shown, at most 10) and `check_readme_setup` (the two headings outside code fences, the three names in the reader setup section). Graded on both repos with all seven checks read: binary, untracked, Latin-1 and accented-name cases, bare prefixes and a placeholder that are not hits, four broken setups, a missing README | `ci/release_check.py` | 18 | 5 |
| [w9l2.3](exercises/w9l2.3-the-fresh-clone/) | Write `check_fresh_clone` and register it under `--fresh-clone`. Graded with the module's `run` replaced by a recorder (nothing is cloned or installed): the five steps in order with their folders, the environment of the uv steps, the temp folder outside the repo and removed after a pass and after each failing step, the needs-network line, the exact ok line, a FAIL naming the command, status and last output line; no step without the flag | `ci/release_check.py` | 17 | 7 |
| [w9l3.1](exercises/w9l3.1-the-decision-record/) | Write `docs/decisions/rc-1.md` with an `[rc_1]` table deciding one invented journal. Graded field by field against the shipped rule applied to that journal (pairs counted, n_planned, day60_closed, status, both lower bounds to 0.005 or not computable, written), `tr_daily = "unchanged"` with the code, prompts and prompt hashes equal to the base in the working tree and the index (the w9l1 export code and the runner aside), and not also fitting the hidden journal of that letter | `docs/decisions/rc-1.md` | 22 | 8 |
| [w9l3.2](exercises/w9l3.2-the-architecture-and-setup/) | Add Reference architecture, Reader setup, Licences and Disclaimer to `README.md`, with `[architecture]` and `[setup]` tables. Graded against the code: each box's command parses in the `tr` parser, the boxes in the evening's order then report and learn, each module exists and is one whose functions the command's handler calls (not the command's own file, not the journal), each part's module is a package file and its ADR exists, each name spelled as its folder spells it; provider_keys, judge_key, the free commands (no option but `--dry-run`, no provider reached or a real `--dry-run`; at least 3 distinct) and places_orders as the provider code says. The prose is not graded. No stub and no hidden dataset (see Part C) | `README.md` | 26 | 8 |
| [w9l3.3](exercises/w9l3.3-the-write-up/) | Write `docs/writeup.md` with a `[writeup]` table over an invented export. Graded against `data/scorecards.json`: one row per card, counts exact, rates and means within 0.005, `mean_ci = "insufficient"` exactly where the export's interval is null, the claim from the intervals, the MDE of the largest card, names_interval true; not also fitting the hidden export | `docs/writeup.md` | 14 | 4 |

### Part A

40 wrong fixes, all `before: NEW`: w9l1.1 23, w9l1.2 17. `prove.py` runs every wrong fix and requires it red with its `expect:` (a fragment of the first `E` line). Fair rewrites, under `fair/`, are right answers that are not the reference; `prove.py` applies each one on the solution and requires the check green: w9l1.1 3 (the entries sorted by arm then horizon, the means as sum over n, the dicts built in another key order), w9l1.2 3 (the refusal in a helper with a plain `open()` write, the count read off the document, other help words with the fixture regenerated to match).

### Part B

58 wrong fixes, all `before: NEW`: w9l2.1 23, w9l2.2 18, w9l2.3 17. Fair rewrites: w9l2.1 5 (the disclaimer searched in the whole text, `is_file()` for the licence, reworded FAIL details, `check-ignore` one path at a time, the tracked files read with `git ls-tree`), w9l2.2 5 (`ls-files --cached` spelled out, the setup taken from its first matching section, a reworded secrets detail, the patterns tried with `finditer`, the secrets found with `git grep`), w9l2.3 7 (`git clone -q`, a file URL for the clone, `git -C` before `clone`, stderr searched first for the last line, the environment copied then popped, the checkout run with `git -C`, `uv sync --frozen --quiet` spelled another way).

### Part C

62 wrong fixes, all `before: NEW`: w9l3.1 22, w9l3.2 26, w9l3.3 14. Fair rewrites: w9l3.1 8 (the prose reworded, a `~~~toml` fence with the keys reordered, another journal decided, an unrelated doc edited, the README edited, a ````markdown sample beside the table, a longer closing fence, the block indented three spaces), w9l3.2 8 (the prose reworded, `[setup.provider_keys]` as a subtable in a `~~~TOML` fence, another free set, the parts written before the boxes with a fourth part, a box module written with `./`, a part's module and ADR written with `./`, `tr grade` listed as free, the free commands typed after `uv run`), w9l3.3 4 (the prose reworded, the rows reordered in a `~~~toml` fence with four places, the integer 0 for a zero rate, a longer closing fence).

The typed-field rule of week 8 holds for the whole lab: a graded claim sits in a fenced ```toml table read by `tools/fields.py`; unknown keys and wrong types are red; every value is compared with the shipped code (`tools/derive.py`) or the invented data, never a constant. A block counts only at the top level of the file, as a Markdown page shows it: not inside another fence, an HTML comment, or a list item indented four spaces. The prose of the three records is for a reader and is not graded.

w9l3.2 has no stub. The learner's README is the tag's, and the tag's README holds the author's own measured figures, which never appear under `labs/w9`; a stub would also overwrite the learner's README. `prove.py` reports "no stub (learner's own files)" and starts from the base README, so the solution adds the four sections at its end. There is no hidden dataset for w9l3.2: the truth is the repo's own parser, modules, ADRs and provider code, which no constant answer survives.

## Layout

```
labs/w9/
  lab.toml                      base = "week-9-start", lab titles, pages, goals and sections, [unlock], [suite] deselect, [end]
  conftest.py                   marks every test in this folder `lab` (plain `pytest -q` does not run them) and installs the offline guard before any test module imports learner code
  data/cards.json               the shown set: six invented scorecards (two arms by three horizons) on FAKEA to FAKEJ, invented sessions from 2027-02-01, `since` = 2027-02-01; four with graded trades, two without
  data/cards-hidden.json        the hidden set: other cards graded, another `since`, a card under ten sessions with an unknown P1, a card with one zero-R trade; the checks run on both, so a constant answer fails
  data/journal.json             lab w9l3.1: five invented journals of rc_1, a to e (paired outcomes on invented sessions and the day each is read): pending before 20 pairs, insufficient after day 60, rejected without a guard interval, adopted past 20, barely started
  data/journal-hidden.json      the hidden journals: the same letters with other outcomes and other verdicts
  data/scorecards.json          lab w9l3.3: an invented export as `tr report --export` writes it, four cards, two without a mean interval
  data/scorecards-hidden.json   the hidden export: other cards, another claim and another MDE
  data/repo.json                the shown repo of lab w9l2: an invented project's tracked files (LICENSE, README, .gitignore, source, docs, one binary), its untracked files (data/, a .env) and named README edits, one per broken case
  data/repo-hidden.json         the hidden repo: other paths (a nested .env.example, docs/data/, database/), an upper-case setup heading, `/data/`-style ignore lines and other near misses; the w9l2 checks run on both
  pages/                        index.md (the lab list), w9l1.md, w9l2.md, w9l3.md, concepts.md
  tools/repos.py                builds a repo of data/repo*.json as a real git repo (`build`: edits, files added, replaced or dropped, untracked files), assembles every secret-shaped string from pieces (`secret`), and `isolated` runs git with the user's configuration off
  tools/offline.py              the offline guard: socket connections and DNS, subprocesses, os spawns and the real httpx transports raise Blocked and are counted; the one exception is git run as an argument list with a command of `LOCAL_GIT` (init, add, commit, ls-files, ls-tree, grep, cat-file, check-ignore, rev-parse and other on-disk commands), so lab w9l2 can build and read repos; `clone`, `fetch`, `push` and the rest stay blocked
  tools/fields.py               the typed-field reader of week 8 (`read`, `check`), with which lab w9l3 grades its fenced ```toml tables
  tools/derive.py               what the w9l3 checks compare with: the journals as the shipped `adopt.SessionPairs` decided by the shipped rule, the commands and handlers of the real `tr` parser, the modules whose functions a command's handler calls (the journal most handlers open left out), whether a handler typed with no option reaches a provider, the provider keys, the judge's key, whether the package places orders, and an export's rows, claim and MDE
  tools/cards.py                loads a data set into the shipped `report.Card` and `report.Trade` (`load`), and `stand_in` the functions the checks and observe patch over `report.card` and `report.arms_shown` so `tr report` prints the invented cards
  tools/observe.py              observe: `export` (w9l1), `release` and `release --fresh-clone` (w9l2), `learn`, `readme` and `writeup` (w9l3); installs the offline guard first
  session/session.toml          the walked-through session on the pages: its steps, each one's `run` and its `output` file, 01-start.txt to 06-after-next.txt
  exercises/w9lN.M-<slug>/
    exercise.toml               id, title, effect, goal, what_tested, writes, show_tests, lab, concepts, touches, check, observe, paid, fixtures, origin, red_expect
    stub/                       the file the exercise touches with this exercise's part cut out: report.py (w9l1.1: the export section's three functions raise NotImplementedError("TODO(w9l1.1)")), commands/report.py (w9l1.2: three TODO(w9l1.2) comments), ci/release_check.py (w9l2.N: the functions of that exercise raise NotImplementedError("TODO(w9l2.N)"); each stub holds the reference of the exercises before it), docs/decisions/rc-1.md and docs/writeup.md (w9l3.1 and w9l3.3: headings and a TODO marker; w9l3.2 has none)
    expected_output/            fail.txt and pass.txt, captured by capture.py
    test_w9lN_M.py              the check; its assertion messages are the FAIL messages
    hints.md                    two hints, each under a `## Hint N` heading: the idea, no code
    solution.diff               the reference change, applied with `git apply` on the stub
    wrong/*.diff                known wrong fixes, each with why / expect / before headers (prove.py runs them)
    fair/*.diff                 right answers that are not the reference, each with why / expect headers
```

**The base.** `base = "week-9-start"` makes the first `tr lab start w9l1` set the repo's files to that tag and commit them, so week 9 does not depend on the learner's week-8 code. `week-9-start` has the report the export reads (`report.card`, `render_card`, `stats_lines` and the statistics behind them); the export section, the two flags and the regenerated help fixture are the week-9 change lab w9l1 rebuilds.

**The data.** Both files are hand-built, modelled on the hand-built trades of the tag's own `tests/test_report.py`, and invented: no real ticker, session, thesis or number from the author's journal. Coverage the checks rely on: a card at exactly ten entry sessions (an interval) and one under (`null`), a card with one trade (`mde` null), a card with no shadow pairs (`real_minus_shadow` null), trades at exactly 0 R (not wins), P1 met, not met, unknown and missing, several trades on one session (clusters are not trades), and cards with no graded trade (left out).

**How the checks compare.** Not against constants: each number is computed again from the card's trades with the shipped functions the printed card uses (`wilson_interval`, `mean_r`, `real_vs_shadow`, `cluster_count`, `mde_continuous`, `two_by_two`) and compared at a relative tolerance of 1e-9, and a failure quotes the line `render_card` prints for that card. The w9l1.2 check compares the written file with the learner's own `export_text` of the printed cards, so a w9l1.1 slip is not graded twice. The w9l3 checks compare each table value with `tools/derive.py`: a journal decided again by the shipped `adopt.decide_pairs`, the parser of the base code and the calls its handlers make, and the invented export; a printed bound or rate is matched to 0.005, so a copy to 2 places or more is green.

**The w9l3 data.** The journals are built so each verdict of the rule appears once on the shown set and the hidden set changes every letter's verdict; the exports differ in their cards, their claim and their MDE. Invented like the rest: FAKEA to FAKEJ, invented sessions, no number from the author's journal.

## Observe

`python labs/w9/tools/observe.py export` (lab w9l1) prints each card of `data/cards.json` as `render_card` prints it, with the learner's `report.export` numbers under it key by key (floats to 4 places), the cards left out, the strings in the document and whether a second `export_text` gives the same bytes. Then it runs `tr report --include-pre-live --export` in a temporary data directory with the invented cards served: the added line, a second run without `--force` (exit status, stderr, the file untouched) and a `--force` run over an older file (the same bytes as the first). Anything still raising `NotImplementedError`, or a `tr report` that rejects `--export`, is shown as not written yet. It exits 0 in every case.

`python labs/w9/tools/observe.py release` (lab w9l2) builds the shown repo in a temporary folder and prints the line each check of the learner's `CHECKS` gives on it, then breaks one thing per check in a fresh copy and prints that check's line. `release --fresh-clone` replaces the module's `run` with a stand-in that prints each step and runs nothing: a passing run, a run where `uv sync --frozen` exits 2, whether the temp folder is gone after each, and whether `main --fresh-clone` prints a `fresh_clone` line. A missing `ci/release_check.py`, a function still raising `NotImplementedError`, a check not yet in `CHECKS` or a `main` that rejects `--fresh-clone` is shown as not written yet. An unknown mode or option prints the usage and exits 2.

`python labs/w9/tools/observe.py learn` (lab w9l3.1) prints the registered rule, then for each invented journal what `tr learn --status rc_1` and `tr learn --decide rc_1` would print on the day it is read. `readme` (w9l3.2) prints `daily.Steps` in field order, each box, part and free command of the learner's README as the parser, the handler's calls and the provider code see it, and, for information only, the learner's three README checks. `writeup` (w9l3.3) prints each card of the shown export and the learner's `[writeup]` table as `fields.read` gives it.

## The suite gate

No `tests/test_week9.py` exists at `week-9-start` or `week-9-end`. The repo suite passes at the base apart from one test:

| Deselected | Where | Why |
|---|---|---|
| `tests/test_week6.py::test_every_gold_quote_resolves_in_the_local_index` | `[suite]` (every lab) | needs the retrieval index under `data/retrieval`, which the labs do not build; weeks 6 to 8 deselect it for the same reason |

At the end of lab w9l1 the shipped help test compares `tr report --help` with `tests/fixtures/help/report.txt`, so the fixture w9l1.2 regenerates is part of the gate.

**End state.** `[end] tag = "week-9-end"` with four files: `src/tradingresearch/report.py`, `src/tradingresearch/commands/report.py`, `tests/fixtures/help/report.txt` and `ci/release_check.py`. After the last exercise's reference solution they equal the tag byte for byte (the runner ignores `[end]`; `prove.py` checks it). The other week-9-end files are not written by the labs: LICENSE, CHANGES.md, docs/runbook.md, tests/test_release.py, and tests/test_report.py's export cases (the labs' checks replace those). Lab w9l3 writes README.md, docs/decisions/rc-1.md and docs/writeup.md in the learner's own words, so they are not end files: the tag's README carries the author's figures, and the checks read only the typed tables.

## What the labs do not cover

§1 (setup and the week's contract) and the freeze and tag of §6 stay in the chapter; the w9l1 page says in one paragraph why a tag never moves and how to cut one, and the w9l3 page repeats it at the end of the week; nothing grades a tag. The write-up of §6 is lab w9l3.3.

## Prove the folder

From the root of a clean clone (`uv sync` done, the `week-9-*` tags fetched):

```bash
TR_OFFLINE=1 uv run python labs/tools/prove.py w9
```

It copies the clone into temp folders and runs the chain (each stub red with `red_expect`, `solution.diff` green, earlier checks of the same lab still green, every `wrong/*.diff` red with its `expect:`, every `fair/*.diff` green), the end state, a runner smoke run through `tr lab` with the suite gate, the hint guard and the captures.

**Captures for the site.** As in week 1 (see [labs/w1/README.md](../w1/README.md)): each exercise's `expected_output/fail.txt` and `pass.txt`, and the walked-through session in `session/`.

## Reading

The week's reading is the published chapter, [Week 9](https://scout.edgelab.one/learn/ai-engineering/week-9/). Lab w9l1 is the code half of its [§2 The scorecard export](https://scout.edgelab.one/learn/ai-engineering/week-9/#2-the-scorecard-export-aggregates-a-stranger-can-read-1-h-0), lab w9l2 of its [§5 The release checklist as code](https://scout.edgelab.one/learn/ai-engineering/week-9/#5-the-release-checklist-as-code-15-h-0).
