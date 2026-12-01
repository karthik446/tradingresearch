# Week 9 labs: concepts

Each concept names one idea an exercise practises. The exercise pages link here; the chapter is
[week 9](https://scout.edgelab.one/learn/ai-engineering/week-9/).

| Term | Means | Practised in |
|---|---|---|
| [Aggregates only](#aggregates-only) | a file anyone may read holds counts, rates and means, and as text only each entry's arm and horizon: no thesis id, ticker, session, claim or note | w9l1.1 |
| [Byte-identical reruns](#byte-identical-reruns) | sorted keys, a fixed indent, one trailing newline and nothing from the clock: the same data gives the same bytes | w9l1.1 |
| [NaN is not JSON](#nan-is-not-json) | a NaN in the document is refused with an error, not written as a bare word other readers reject | w9l1.1 |
| [Refuse before you overwrite](#refuse-before-you-overwrite) | an existing output file is refused first, exit status 2 and one stderr line, before anything is printed or written; `--force` is the user meaning it | w9l1.2 |
| [The help fixture is the interface](#the-help-fixture-is-the-interface) | the committed help text is what `--help` prints, compared by a shipped test; a new flag means a new fixture | w9l1.2 |
| [Tags never move](#tags-never-move) | a pushed tag names one commit for everyone who fetched it; a fix is a new tag, never a moved one | the w9l1 page (not graded) |
| [The release checklist as code](#the-release-checklist-as-code) | each release item is a function returning pass or fail and one line saying why; one command runs them all and exits 1 on any failure | w9l2.1 |
| [Ask git, not the disk](#ask-git-not-the-disk) | what gets published is what git tracks and ignores, so the checks ask `git ls-files` and `git check-ignore`, not the folder | w9l2.1 |
| [Secret-shaped, not secret](#secret-shaped-not-secret) | a scanner matches the shape of a key, a known prefix and a key-length body, and names where it found it, never the string | w9l2.2 |
| [Headings outside code fences](#headings-outside-code-fences) | a `#` line inside a code fence is code; a section runs to the next heading of the same or a higher level | w9l2.2 |
| [The clean clone is the reader's machine](#the-clean-clone-is-the-readers-machine) | HEAD cloned into a temp folder, installed from the lock file and tested without your provider, .env or virtualenv shows whether the repo works for someone else | w9l2.3 |
| [A registered rule decides](#a-registered-rule-decides) | the rule written down before the data decides; the record applies it to the journal as it stands on the day, and says pending or insufficient when the rule does | w9l3.1 |
| [Record, then act](#record-then-act) | the decision is written before anything changes; an adopted change waits for its own release, so the evening's code is the same the day the record is written | w9l3.1 |
| [The diagram is checked against the code](#the-diagram-is-checked-against-the-code) | each box claims a command exists and a module does its work; as a table, each claim is a lookup in the parser and in the calls the command's handler makes | w9l3.2 |
| [Free means no provider](#free-means-no-provider) | a command costs nothing when, typed with no option, its handler never builds a model provider, or with a dry-run flag it really has | w9l3.2 |
| [A missing interval is said, not filled](#a-missing-interval-is-said-not-filled) | where the export has no interval, the write-up writes insufficient instead of inventing two ends | w9l3.3 |
| [No edge detected is not no edge](#no-edge-detected-is-not-no-edge) | intervals that reach zero say the data could not show an edge; the MDE says how large an edge it could have shown | w9l3.3 |

### Aggregates only

The chapter's [§2](https://scout.edgelab.one/learn/ai-engineering/week-9/#2-the-scorecard-export-aggregates-a-stranger-can-read-1-h-0)
publishes the scorecards so that a stranger can read them: every number the printed card shows, and nothing that
points back to a single thesis. A thesis id carries its ticker and its session; a list of ids, a ticker set or a
timestamp turns an aggregate file back into a journal. The only strings in an entry are its arm and its horizon,
which are the names of the aggregate itself. A card with no graded trade has no statistics to publish and is left
out rather than written with nulls.

### Byte-identical reruns

`json.dumps(..., indent=2, sort_keys=True)` plus one trailing newline gives one text for one document: keys sorted
at every level, so the order a dict was built in does not show; no time of writing, so a rerun on the same data is
the same file. Two exports then differ only where the data differs, and `git diff` or `cmp` on them says something.
`tr report --export --force` over an earlier file of the same data writes the same bytes.

### NaN is not JSON

Python's `json` module writes a float NaN as the bare word `NaN` unless told not to, and that is not JSON: strict
parsers in other languages reject the whole file. `allow_nan=False` makes `json.dumps` raise `ValueError` instead,
so a NaN that reached the document stops the export where it can be fixed. The shipped statistics give `None` for a
missing value, which is written as `null`.

### Refuse before you overwrite

`tr report --export PATH` writes a file the user named. If it exists, the command refuses before it opens the
journal or prints a line: `refused: PATH exists; --force overwrites it` on stderr and exit status 2, the status
argparse uses for a command called the wrong way, so a script can tell it from a failure (1) and from success (0).
A refusal after the report, or after a partial write, leaves the user with output and a half-done job. `--force`
is the explicit "yes, overwrite"; the rerun it allows writes the same bytes.

### The help fixture is the interface

`tests/fixtures/help/report.txt` is what `tr report --help` prints at 80 columns with colour off, and the shipped
help test compares the live help with it. A new flag changes the help, so the fixture is regenerated from the help
as printed, in the same commit. A fixture written by hand, or left stale, fails that test; other help words are
fine as long as the fixture matches them.

### Tags never move

A tag such as `week-9-end` names one commit. Once pushed, everyone who fetched it holds that commit under that name;
moving it makes the name mean two things on two machines, and nothing tells them apart. A fix after a tag becomes a
new tag on the new commit (`git tag -a <name> -m <message> <commit>`, then `git push origin <name>`). The chapter's
[§6](https://scout.edgelab.one/learn/ai-engineering/week-9/#6-freeze-tag-write-up-05-h-0) cuts the week's tag; no
lab check grades it.

### The release checklist as code

The chapter's [§5](https://scout.edgelab.one/learn/ai-engineering/week-9/#5-the-release-checklist-as-code-15-h-0)
turns a release checklist into `ci/release_check.py`. Each item is a function that returns pass or fail and one
detail line; the file prints one `ok|FAIL <check>: <detail>` line per item and exits 1 if any failed, so the same
list runs the same way before every release, and a script or CI can act on the exit status. A FAIL detail names
what to fix (the missing licence, the uncovered path, the tracked file), and when the list is long it names the
first ten and counts the rest, so one line stays readable.

### Ask git, not the disk

A file on disk is not necessarily published, and a published file is not necessarily on disk where you expect it.
What a clone receives is what git tracks, so `git ls-files` is the list to check, and a `.env` committed before its
ignore line was written is still tracked: ignoring a path does not untrack it. Whether a path would be ignored is a
question for `git check-ignore`, which applies every rule, negations such as `!data/traces/` included; with
`--no-index` it answers from the rules alone, even for a path that is already tracked.

### Secret-shaped, not secret

A scanner cannot tell a live key from a revoked one or a test value, so it matches the shape: a known prefix followed
by a body as long as a real key's. The bare prefix is not a hit, because docs name it and redaction code matches it.
A hit is reported by file, line and pattern name and never by the matched text, so the report itself, printed in a
terminal or a CI log, leaks nothing. Binary files are skipped, and only tracked files are read: the untracked `.env`
is where a key belongs. A key found in history needs rotating; the check reads HEAD only.

### Headings outside code fences

A README can show a Markdown example inside a ```` ``` ```` fence, and a `#` line there is code, not a heading.
Reading headings means tracking whether a fence is open. A section's body is the lines up to the next heading of the
same or a higher level, so a subsection is part of its parent's section: a word under `### Market data` inside
`## Reader setup` is in the reader setup.

### The clean clone is the reader's machine

Your machine has a virtualenv, a `.env`, a provider setting and uncommitted work; a reader's has none of them.
`--fresh-clone` clones HEAD into a temp folder (committed work only), checks out that commit, installs with
`uv sync --frozen` (exactly the lock file, the one step that needs the network), then runs the gate and the tests
with `TR_PROVIDER`, `TR_ENV_FILE` and `VIRTUAL_ENV` removed and the data folder inside the temp folder. A test that
needs an artefact only a reader builds is deselected and named. The first failing step stops the run and is named
with its last output line, and the temp folder is removed either way.

### A registered rule decides

The week-4 rule for `rc_1` was written before the challenger ran: how many paired sessions, which interval must lie
above zero, which guard must not fall below its floor, and what happens if day 60 comes first. The chapter's
[§3](https://scout.edgelab.one/learn/ai-engineering/week-9/#3-the-adoption-decision-apply-the-week-4-rule-once-1-h-0)
applies it once. The decision is whatever the rule gives on the journal as it stands that day, including pending
(too few pairs, day 60 still open) and insufficient (day 60 closed short of the plan). Counting pairs past the plan,
waiting for a better interval, or reading the guard's interval when there are too few sessions for it would each be
a choice made after looking.

### Record, then act

The decision record says what was decided, under which rule and on what data, before anything else changes. A
verdict `tr learn --decide` writes is final, and only a pending one writes nothing. An adopted rule change is still
not in the code: it goes into a later release, with its own commit and tests, so the evening that runs the day the
record is written is the same code as the day before.

### The diagram is checked against the code

A box in an architecture diagram claims two things: that the command exists and that a given module does its work.
Written as a table, both are lookups: the command in the parser `tr --help` is built from, the module among those whose
functions the command's handler calls. Importing a module is not doing its work, the command's own file only passes
the arguments on, and the journal most commands open is plumbing, not the step. A diagram drawn from memory drifts; a
module named after the command may not exist, and the order of the boxes is the order of the steps in the code, not the
order they were built.

### Free means no provider

Whether a command costs money is a property of its code: it does if its handler builds a model provider, which is
where the paid calls go. A reader told a command is free should be able to run it without a key and see no bill. What
counts is the command as typed: a paid call behind an option the reader has to ask for, such as `tr grade --judge`,
leaves the plain command free. Some paid commands take `--dry-run`, which stops before the model calls; a command
without that flag has no free run, whatever its name suggests.

### A missing interval is said, not filled

The export writes `null` where a card has too few sessions for its bootstrap interval. The write-up says so, in a word,
rather than giving an interval from the one or two trades there: two equal ends, or a guess, is a claim of precision
the data does not have. The same holds for the mean itself: it is printed with its interval, or with the word.

### No edge detected is not no edge

Intervals that all reach zero or below mean the data could not show an edge. They do not show that there is none:
the MDE, the smallest mean the largest card could have detected with the planned power, says how large an edge would
have had to be to show up. A write-up that says "no edge" overstates; one that says "no edge detected", with the MDE,
says what was measured.
