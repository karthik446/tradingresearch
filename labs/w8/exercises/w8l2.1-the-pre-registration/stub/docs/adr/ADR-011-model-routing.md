# ADR-011: the analyze step's model, read off a routing experiment (lab)

<!-- TODO(w8l2.1): write the **Pre-registration.** paragraph in its slot below, before **Decision.**, with its typed
fields, and leave the decision awaiting the run (chapter week 8 section 8). The record's labels, options and readings
link are here; the metric, the rule, the margin, the item count, the cap and the sizing are yours. -->

**Status:** proposed

**Context.** Both steps of the pipeline run on the config's model. The analyze step is the larger of the two calls
and the one a cheaper model might serve without the thesis changing; a cache breakpoint on the system prompt might
cut the same tokens' price without changing a word. Neither claim is measured yet; experiments/routing.toml (`routing.toml`)
holds the three arms that would measure them, on the lab's ten invented tickers and four sessions.

**Options considered.**
- `sonnet`: both steps on the config's model, no cache; the baseline the other two are read against.
- `routed`: the analyze step on anthropic/claude-haiku-5.5, the thesis step on the config's model, the config's model
  as the fallback when Haiku's retries are spent.
- `cached`: the baseline with a 5-minute cache breakpoint on the system prompt (`cache = "5m"`).

<!-- TODO(w8l2.1): **Pre-registration.** here: a sentence or two for the reader, then the graded fields as a TOML
table in a fenced ```toml block: [preregistration] with metric (a grader's name), rule (a rule class of the shipped
gate: MinLowerBound, NoWorseThan or HeldOutShare), margin (a number), items_per_arm (a whole number),
max_usd_per_arm (a number), psi_planned (a number) and a_pass_is ("recommendation" or "proof"). Under **Decision.**,
a second ```toml block: [decision] with status, one of "awaiting_run", "adopt", "hold" or "second_run". The words
are for the reader; the fields are what is checked. -->

<!-- TODO(w8l2.2): the routing comparison table (one column per arm, one row per reading) and the judge sync/batch
table here, every cell awaiting the run; then the readings each number will come from, each a `tr ...` command. -->

**Decision.** Awaiting the run.

**Consequences.** None yet: the arms, the cap and the rule are committed before the run; what the run changes is
written here after it, beside its run id.

**Readings.** The Anthropic price table the pre-flight prices against: https://platform.claude.com/docs/en/about-claude/pricing
