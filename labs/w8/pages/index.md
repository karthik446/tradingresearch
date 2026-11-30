# Week 8 labs

> *"Educational software. Not investment advice. No orders are placed; trades are hypothetical and settled from historical bars by written rules. Past results, including these, do not predict future results."*

Week 8 of the AI engineering track asks whether a cheaper model can serve the analyze step: it writes a three-arm routing experiment, reads its cap off the shipped pre-flight, and pre-registers in ADR-011 the rule the run will be read by before a dollar is spent. These labs are the written half of the chapter's [§7 Write experiments/routing.toml](https://scout.edgelab.one/learn/ai-engineering/week-8/#7-write-experimentsroutingtoml-three-arms-each-isolating-one-thing-1-h-0) and [§8 Write ADR-011's pre-registration](https://scout.edgelab.one/learn/ai-engineering/week-8/#8-write-adr-011s-pre-registration-and-commit-it-before-you-pay-2-h-0), with the pre-flight of [§6](https://scout.edgelab.one/learn/ai-engineering/week-8/#6-the-plan-pre-flight-and-the-refusal-review-found-1-h-0-shipped) read for the cap. Part A: two labs, four exercises, $0.

| Lab | You build | Exercises | What observe shows |
|---|---|---|---|
| [w8l1 The routing config and its cap](w8l1.md) | `experiments/routing.toml` on the lab's ten invented tickers and four sessions: a plain baseline first, a routed arm (Haiku on the analyze step, the baseline model as fallback) and a cached arm (a 5-minute cache breakpoint), each differing from the baseline in one thing; then `max_usd_per_arm` read off the pre-flight's refusal at a probe cap of $0.01 | 2 | `experiment.load refused experiments/routing.toml: missing ['arms']` → the three arms, one line each, with the one thing each differs in from the baseline, then every arm's floor, bound and smallest whole cent, and the refusal `tr exp run` would print at $0.01 → `your cap $3.03 clears every floor and sits within a quarter of the largest` |
| [w8l2 ADR-011 before the run](w8l2.md) | `docs/adr/ADR-011-model-routing.md` up to its Decision: the **Pre-registration** paragraph (metric, rule, margin, items, cap, the ψ the items cover, what a pass is), the routing table and the judge sync/batch table with every cell awaiting the run, and readings that name only `tr` commands and columns that exist | 2 | the six labels and which are missing → the paragraph's numbers beside the config's and the ψ it covers at your margin (`covers ψ <= 0.1454 one-sided (6.19ψ/m²)`) → both tables row by row, each `tr ...` mention through the shipped parser, and each column claim against the view's header (`--by call: lacks `served-model`: holds`) |

**Week 8 starts from the author's code, not yours.** The first `tr lab start w8l1` makes the repo's files equal to the tag `week-8-start` (the author's code at the start of week 8: the route and cache knobs, the cost table, the batch judge and the plan pre-flight of §2 to §6, shipped) and commits that as `lab: week 8 base (week-8-start)`. Your earlier work stays in your history; the labs do not read it. `start` tells you to run `uv sync` when `pyproject.toml` or `uv.lock` differ between the tree it replaced and the tag.

**Nothing here calls a model.** Every check and every observe run reads the lab's invented ticker-days through the shipped `experiment.stage` and `experiment.plan`, for $0, with the network blocked: the pre-flight prices the run, it does not make it. The experiment itself was run by the author on Anthropic credit ($5.61, chapter §9). It is never run in these labs, and the ADR the labs write stops at the decision: every table cell waits for a run that part B does not make either.

**Invented, not the author's.** The labs' ten tickers (FAKEA to FAKEJ, sessions 2026-11-10 to 2026-11-13), their context and headlines in [`data/`](../data/), the floors the pre-flight prices on them and the cap read off those floors are the lab's own. The chapter's config runs on the author's real tickers, and its ADR carries the author's measured numbers; neither is a lab fixture, and the chapter's cap, floors and results never appear in a check.

**Not in these labs.** The rest of the chapter stays in the chapter:

- [§1](https://scout.edgelab.one/learn/ai-engineering/week-8/#1-setup-and-a-tour-of-the-shipped-code-1-h-0): setup and the tour; [§2](https://scout.edgelab.one/learn/ai-engineering/week-8/#2-the-route-knob-the-haiku-price-and-the-fallback-1-h-0-shipped), [§3](https://scout.edgelab.one/learn/ai-engineering/week-8/#3-the-cache-knob-and-the-cache-write-premium-1-h-0-shipped), [§4](https://scout.edgelab.one/learn/ai-engineering/week-8/#4-the-cost-table-cost-per-item-and-p50p95-075-h-0-shipped), [§5](https://scout.edgelab.one/learn/ai-engineering/week-8/#5-the-batch-judge-and-why-it-stays-unmeasured-1-h-0-shipped) and [§6](https://scout.edgelab.one/learn/ai-engineering/week-8/#6-the-plan-pre-flight-and-the-refusal-review-found-1-h-0-shipped): the route knob, the cache knob, the cost table, the batch judge and the pre-flight, all shipped in the base. Lab w8l1 reads the knobs and the pre-flight; it does not write them.
- [§9](https://scout.edgelab.one/learn/ai-engineering/week-8/#9-the-run-the-rule-and-why-a-pass-is-not-a-proof-3-h-the-run-cost-56118): the author's paid run, the rule read over it and ADR-011's filled tables. Lab w8l2 writes the ADR up to its Decision, with the cells awaiting the run.
- [§10](https://scout.edgelab.one/learn/ai-engineering/week-8/#10-what-stays-on-openrouter-what-ran-on-anthropic-and-where-week-9-starts-025-h-0): what stays on OpenRouter and where week 9 starts. The measured costs are in [Week 8 cash](https://scout.edgelab.one/learn/ai-engineering/week-8/#week-8-cash-as-measured-by-the-author).

**`tests/test_week8.py` is red until the week ends.** It covers the whole chapter: 21 cases, 15 passing at `week-8-start`; the six red ones are the contract on the two files these labs write.

| State | test_week8 passing (of 21) |
|---|---|
| `week-8-start` | 15 (no `experiments/routing.toml`, no ADR-011) |
| the w8l1.1 stub | 15 (the stub has no arms) |
| after w8l1.1, .2 | 17, 17 (the two config cases: three arms by kind, every model priced) |
| after w8l2.1, .2 | 19, 21 (the record and the pre-registration, then the two tables) |

`tr lab next` runs the repo suite at the end of each lab and leaves out the tests that lab cannot turn green yet: the four ADR-011 cases after lab w8l1 (`[labs.w8l1.suite]` in [`lab.toml`](../lab.toml)) and, for the whole week, the week-6 gold-quote test that needs a built index (`[suite] deselect`). After lab w8l2 nothing of `test_week8.py` is left out, and all 21 pass.

Commands run from the root of your tradingresearch clone; this week's folder is `labs/w8/`. `tr lab` drives the exercises: `tr lab start w8l1`, then `tr lab verify` until green and `tr lab next`, through w8l2. All commands, and what to do when one refuses: [labs/README.md](../../README.md). Hints unlock after failed runs (two for the first, five for the second), the solution after ten or once green.

The start of the week, run for real: the [walked-through session](../session/session.toml), with what each command printed in [`session/`](../session/).

Concepts: [index](concepts.md). Reading: the chapter, [Week 8](https://scout.edgelab.one/learn/ai-engineering/week-8/). How the folder is built and proved: [README](../README.md).
