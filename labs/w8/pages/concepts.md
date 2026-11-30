# Week 8 labs: concepts

Each concept names one idea an exercise practises. The exercise pages link here; the chapter is
[week 8](https://scout.edgelab.one/learn/ai-engineering/week-8/).

| Term | Means | Practised in |
|---|---|---|
| [One knob per arm](#one-knob-per-arm) | every arm after the baseline differs from it in exactly one thing, so a difference in the reading has one cause | w8l1.1 |
| [The route and the cache knobs](#the-route-and-the-cache-knobs) | `route` moves the analyze step to another model with a fallback; `cache` prices the same tokens as one write and then reads | w8l1.1 |
| [The floor, the bound and the cap](#the-floor-the-bound-and-the-cap) | the pre-flight prices every call conservatively; the cap is read off its refusal, close above the largest floor, and is a ceiling, not a forecast | w8l1.2 |
| [The pre-registration before you pay](#the-pre-registration-before-you-pay) | the metric, the rule by name, the margin, the items and the cap, written in the ADR before the run, with the config's numbers | w8l2.1 |
| [The sizing and what a pass means](#the-sizing-and-what-a-pass-means) | 6.19ψ/m² items cover a discordant rate ψ at margin m; a pass under that rule recommends, it does not prove | w8l2.1 |
| [Tables that wait for the run](#tables-that-wait-for-the-run) | a column per arm, a row per reading, and every cell a wait; the one n/a is a reading this run never takes | w8l2.2 |
| [Readings that name the command and the column](#readings-that-name-the-command-and-the-column) | each row of the table says which `tr` command and which of its columns it will be read from, and the command exists | w8l2.2 |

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

ADR-011 holds, before the run, the metric (`all_claims_valid`, one of the config's graders), the rule by its name
(`NoWorseThan`, with its margin as a share of the rate and the bound it reads), the items per arm and the cap, each
the config's own number. The paragraph sits before **Decision.**, which still waits: a pre-registration written after
the decision, or with the design note's cap, or with the chapter's item count, records a different experiment from
the one the config runs. The shipped `test_adr_011_preregisters_the_rule` reads the same paragraph.

### The sizing and what a pass means

A margin m on n items per arm settles a discordant-pair rate ψ of at most n × m² / 6.19 one-sided (7.85 two-sided):
40 items at m = 0.15 cover ψ ≤ 0.145. The paragraph says which ψ it is sized for, at or under that; a larger ψ is a
rate this run cannot settle, and saying so is a finding. A pass under the rule is a recommendation that the cheaper
arm can serve the step on these items, read off one run, written down before the run was paid for. It is not a proof
that the arm is as good, and the paragraph says so in those words.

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
