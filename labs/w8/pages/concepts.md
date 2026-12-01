# Week 8 labs: concepts

Each concept names one idea an exercise practises. The exercise pages link here; the chapter is
[week 8](https://scout.edgelab.one/learn/ai-engineering/week-8/).

| Term | Means | Practised in |
|---|---|---|
| [One knob per arm](#one-knob-per-arm) | every arm after the baseline differs from it in exactly one thing, so a difference in the reading has one cause | w8l1.1 |
| [The route and the cache knobs](#the-route-and-the-cache-knobs) | `route` moves the analyze step to another model with a fallback; `cache` prices the same tokens as one write and then reads | w8l1.1 |
| [The floor, the bound and the cap](#the-floor-the-bound-and-the-cap) | the pre-flight prices every call conservatively; the cap is read off its refusal, close above the largest floor, and is a ceiling, not a forecast | w8l1.2 |
| [The pre-registration before you pay](#the-pre-registration-before-you-pay) | the metric, the rule class, the margin, the items and the cap, written as typed fields in the ADR before the run, with the config's numbers | w8l2.1 |
| [The sizing and what a pass means](#the-sizing-and-what-a-pass-means) | 6.19ψ/m² items cover a discordant rate ψ at margin m; a pass under that rule recommends, it does not prove | w8l2.1 |
| [Tables that wait for the run](#tables-that-wait-for-the-run) | a column per arm, a row per reading, and every cell a wait; the one n/a is a reading this run never takes | w8l2.2 |
| [Readings that name the command and the column](#readings-that-name-the-command-and-the-column) | each row of the table says which `tr` command and which of its columns it will be read from, and the command exists | w8l2.2 |
| [Every cell off one line of the run](#every-cell-off-one-line-of-the-run) | each table cell is one number from one printed line (the arm line, the compare block, the drift line, a `tr usage` view), in the row's unit, and the same table fails against another run | w8l3.1 |
| [The run id under the table](#the-run-id-under-the-table) | a measured number names the run it came from: each arm's analyses and theses run ids in prose after the arm's name, never in a cell, and no cell left waiting | w8l3.1 |
| [The rule applied by hand](#the-rule-applied-by-hand) | the routed pair's lower bound compared with minus the margin the pre-registration wrote, and the outcome that comparison gives, as typed fields of the Result | w8l3.2 |
| [The discordant share and the noise floor](#the-discordant-share-and-the-noise-floor) | the discordant items counted from the per-item scores for the routed and the same-model pair, the same-model pair's bound under the same rule, and a pass above plan or beside a failing noise floor named weak: a recommendation, not a proof | w8l3.2 |
| [The saving and where the money is](#the-saving-and-where-the-money-is) | the routed arm's cost against the baseline's on the same items as a percent, the step that holds most of the routed spend, the cache's write paid once and read, and the fallback as `k of N` served calls: every number a lookup in one `tr usage` row or one call's served model | w8l3.3 |
| [The decision the evidence supports](#the-decision-the-evidence-supports) | the call follows the evidence: a routed pair that fails holds, a clean pass adopts, and a pass beside a failing noise floor or a share above plan runs again, sized for the share measured; here nothing is adopted, the status stays proposed, and `tr daily` keeps the models the baseline arm ran | w8l3.3 |

### One knob per arm

The chapter's routing experiment has three pipeline arms on one prompt: the baseline, a routed arm and a cached arm.
Each arm after the baseline differs from it in one field and nothing else, so when the run's reading differs the
difference has one cause. An arm that routes and caches at once, or a routed arm on another prompt, measures two
things and settles neither. The check lists, per arm, the fields that differ from the baseline (`model`, `prompt`,
`thesis_prompt`, `route`, `cache`) and wants exactly one; observe prints that list beside each arm.

### The route and the cache knobs

`route = { analyze = "<model>", fallback = "<model>" }` moves the analyze step of a pipeline arm to another model and
names the model that serves a call once the cheaper model's retries are spent; the thesis step stays on the arm's
model. A fallback is a counted fact of the run, not a silent swap. `cache = "5m"` (or `"1h"`) sets a cache breakpoint
on the system prompt: the same tokens, priced as one cache write and then cache reads, which is why the cached arm's
floor is above the baseline's. Both knobs are shipped at `week-8-start`; the lab writes the arms that turn them.

### The floor, the bound and the cap

`tr exp run` prices the run before its first call: `experiment.stage` builds every item, `experiment.plan` reserves
the analyze calls at their full output and the smallest thesis reservation, and refuses when an arm's reservation is
over `max_usd_per_arm`. That reservation is the arm's floor; the bound is the same with every thesis at its largest.
The refusal names the floor and the smallest whole cent that clears it. The cap is read off that refusal, at a probe
cap the pre-flight is sure to refuse: the cent over the largest floor, within a quarter of it. It is a ceiling the run
stays under, not a forecast of what it spends; a design note's number, written before the prices were read, is
neither.

### The pre-registration before you pay

ADR-011 holds, before the run, the metric (`all_claims_valid`, one of the config's graders), the rule by its class
(`NoWorseThan`, with its margin as a share of the rate), the items per arm and the cap, each the config's own number,
written as typed fields: a `[preregistration]` table in a ```toml block inside the paragraph, and a `[decision]` table
whose status still waits for the run. The words around them are for the reader; the fields are what a check reads. A
pre-registration written after the decision, or with the design note's cap, or with the chapter's item count, records
a different experiment from the one the config runs. The shipped `test_adr_011_preregisters_the_rule` reads the same
paragraph.

### The sizing and what a pass means

A margin m on n items per arm settles a discordant-pair rate ψ of at most n × m² / 6.19 one-sided (7.85 two-sided):
40 items at m = 0.15 cover ψ ≤ 0.145. The record's `psi_planned` is the ψ it is sized for, at or under that; a larger ψ
is a rate this run cannot settle, and saying so is a finding. A pass under the rule is a recommendation that the
cheaper arm can serve the step on these items, read off one run, written down before the run was paid for. It is not a
proof that the arm is as good: the record writes `a_pass_is = "recommendation"`, and the paragraph tells the reader
why in whatever words fit.

### Tables that wait for the run

The routing table has a column per arm of the config and a row per reading (`all_claims_valid`, dollars per
ticker-day, p50, p95, thesis changed); the judge table has a sync and a batch column and three rows. Before the run
every cell reads `awaiting experiment` or `awaiting run`: a number written there is a forecast dressed as a
measurement, and no run id stands beside it. The one cell that is not a wait is the batch's turnaround, `n/a`: a
batch is collected when it is complete, this run does not wait for one, so its turnaround is never measured
(chapter week 8 section 5). The baseline's thesis-changed cell may be n/a too: its theses are what the others are
compared with.

### Readings that name the command and the column

Each table row will be read off one command: the run (`tr exp run experiments/routing.toml`), the `cost` column of
`tr usage --by arm`, the `p50` and `p95` columns of `tr usage --by step`, `tr grade --judge` and
`tr grade --judge --batch`. The readings name them in backticks, and every one must parse against the shipped `tr`
(`--by` offers arm, call, day, model, run, step; `tr grade` takes no run id). A sentence that claims a column a view
has or lacks is read against the view's header: `tr usage --by call` prints no served-model column, so the fallback
count cannot be read off it, which is the chapter's own trap.

### Every cell off one line of the run

After the run every cell of the routing table is one number read off one printed line, and the readings of w8l2.2
said which: the `all_claims_valid` share is the arm's own line under `tr exp run` (the interval beside it, if
written, is the compare block's CI of that arm against the baseline, not the other pair's); the thesis-changed
share is the `drift` line of the same pair, and the baseline's cell stays n/a because nothing drifts against
itself; the dollars per ticker-day are the arm's `cost` on `tr usage --by arm` over its items, both steps, not the
`total` line and not one step's `$/item`; the p50 and p95 are the analyze step's on `tr usage --by step`, printed
in milliseconds and written in the unit the row label names. The check reads the same cells against a second
replay and expects them to fail: a table that held for any run would hold nothing.

### The run id under the table

A measured number is only as good as the run a reader can find it in, so the shipped test wants a `run_` id in the
record once a cell holds a number. The id goes in prose under the table, not in a cell (a cell is a number with an
optional interval), and each arm's two ids, the analyses run and the theses run that its `tr exp run` line prints,
follow that arm's name and not another's: under the wrong name a reader opens the wrong run. Nothing waits any
more: an `awaiting experiment` left beside measured numbers reads as a number nobody looked up.

### The rule applied by hand

The pre-registration fixed one comparison before the run was paid for: the lower end of the routed pair's 95%
interval against minus the margin. The Result applies it and nothing else, as fields of a `[result]` table: the
bound with its sign, the margin as the pre-registration wrote it (the check reads it from the `[preregistration]`
table, so a margin moved after the run is caught; a pre-registration and a Result rewritten together are not, only
the commit history tells), and the outcome the two give, `passes` or `fails`, as the shipped gate's `NoWorseThan`
rule gives it. The point estimate, the p-value and the MDE are not the rule; they are what the rule
leaves out. The Result's paragraph explains the result to a reader and is not graded; the call and the evidence are
the fields. It stands after the routing table and before `**Decision.**`, because the decision is read off it
(chapter week 8 section 9).

### The discordant share and the noise floor

Only the items where two arms disagree carry information, so the Result counts them: the discordant items of a pair
are those whose score differs from the baseline's, counted from the per-item scores, for the routed pair and for the
same-model pair; over the items each arm scored they are psi. The routed pair's psi is read against the share the
pre-registration sized for; above it, the interval is wider than the plan allowed. The same-model pair, a cache on
the baseline's model, changes nothing the model sees, so it is a second sample of the baseline: its lower bound,
read under the same rule, is the noise floor. A pass with the routed psi above plan, or beside a noise floor that
fails the rule, is a weak pass, and the record says so in a field. Weak or not, a pass is a recommendation and not a
proof: one run at this n is evidence (chapter week 8 section 9).

### The saving and where the money is

The rule said whether the cheaper model may serve the step; the usage tables say what the route would buy. The
saving is the routed arm's `cost` against the baseline's in `tr usage --by arm`, over the same forty items, so the
per-arm and the per-ticker-day ratio are one percent; the cached arm is not the baseline, the analyze step alone is
not the arm, and the run's total is not a ticker-day. The split is the two `tr usage --by step --run` rows of the
routed arm: the step with the larger cost holds most of the spend, and the next saving, if there is one, is on that
step, not on the one already routed. The cached arm's analyze row carries a cache write paid once and a cache read
over the calls after it; its thesis row shows none, and the `tokens in` column counts every input token, cached or
not. The fallback is a count of served models, `k of N` analyze calls; a count of zero means the path was never
exercised. Each of these is one number off one row, so the record holds it as a field, and the paragraph beside
the fields tells a reader what they mean (chapter week 8 sections 4 and 9).

### The decision the evidence supports

The Result already said what the run showed: a pass under the registered rule, a discordant share above the plan
and a same-model pair that fails the same rule. A decision reads those three together, and the same evidence gives
the same call: a routed pair that fails the rule holds, a pass that is not weak adopts, and a weak pass runs again.
A pass beside a failing noise floor is not evidence that the cheaper model is as good, so nothing is adopted on it:
the status stays `proposed`, and the call is a second run sized for the share this run measured (6.19ψ/m² at the
larger of the two discordant shares, the same arms and the same rule, written down before it is paid for), with
`tr daily` left as it was: its two default models and its call sites are the ones `week-8-start` shipped, the
models the baseline arm ran. The call is a field the evidence fixes; the Decision paragraph explains it to a reader
in any words. The source files are not part of the decision, and a record that says they stay while the code moves
is caught by the check that compares the two `DEFAULT_MODEL` values and `commands/daily.py`'s call sites with the
start state's (chapter week 8 sections 9 and 10).
