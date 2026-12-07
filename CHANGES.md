# Changes

## Unreleased

- **`tr check` shows the stored score.** After the claim lines and `kept K, rejected R`, `tr check <id>` prints one
  line per score record the run file stores for that analysis, read back and never re-graded: grader and version,
  kind, the value to 3 decimals (for `claims_valid`, also `(kept/total)` when it is exactly that share of the claims),
  for `claims_valid` the first of its stored rejection reasons in alphabetical order, otherwise the explanation, and
  the judge (`none` for a code or human grader, the model and spans for a judge). No stored score is one line,
  `score  none stored for this analysis`. A missing run file, a traceback before, is now the header and
  `run file <run_id> not found, no claims or score to show`, exit 0. The claim lines are unchanged.

- **Analyze the last N days.** `tr analyze TICKER --days N` analyzes the last N NYSE sessions ending at `--session`,
  oldest first, weekends and holidays skipped by the exchange calendar. The daily bars of the span (with the 300
  sessions the oldest day needs, SPY included) are fetched and stored once; each day is computed only from the bars up
  to it and gets its own paid call, run file and `--max-usd` cap. Each day prints a `day i/N SESSION` header and its
  usual block; one summary line ends the run (`N analyses, K claims kept, R rejected, recorded spend $X`, plus
  `, F failed`). A failed day prints `failed SESSION: reason` and the next day runs, then exit 1; a refused model key
  stops after the summary. `--days` below 1 is one line and exit 1 before any call. Without `--days` nothing changes.

- **Bars without an Alpaca key.** With no Alpaca keys in the env file, `tr bars`, `tr snapshot`, `tr screen`,
  `tr analyze` and `tr exp run` take their daily and 1-minute bars from Yahoo Finance's chart endpoint; with both keys
  nothing changes. `TR_BARS_SOURCE=alpaca` or `yahoo` chooses (a bad value stops with one line naming both);
  `TR_FEED` now takes only `sip` or `iex`, also in one line. Yahoo bars are split-adjusted, have no trade count or
  VWAP, and are stored, read back and cited as `feed=yahoo`, so they never mix with Alpaca's; `tr bars` and
  `tr analyze` say `source yahoo` on their header line, `tr snapshot` on stderr (its stdout stays JSON). A session
  still trading is dropped with one line, never stored as a final bar. Yahoo keeps 1-minute bars for about 30 days:
  an older session leaves `vwap_session` out and says so. Each Yahoo failure (rate limit, server error, unknown
  ticker or no data, no connection, a reply that is not chart JSON) is one line and exit 1.
  News, reconcile, grade, label show, dataset and daily still need the Alpaca keys and say so in one line. The README
  covers SIP, IEX and Yahoo volume (not comparable across sources) and Yahoo's terms (personal research only).
  No new dependency: the endpoint is one GET returning JSON, which the existing httpx client, retry policy and
  error lines already handle; yfinance would add a package and its own HTTP stack, cache and retries for the one call
  used, and would hide the request URL that each bar's source record cites.

- **Either model key is enough.** With `TR_PROVIDER` unset or empty, the keys in the env file pick the provider:
  `anthropic` when only `ANTHROPIC_API_KEY` is set, `openrouter` otherwise (only its key, both, or neither).
  OpenRouter stays fully supported and `TR_PROVIDER` still wins. With neither key, a command that calls a model
  stops with one message that names both keys and the env file and lists the commands that work without one; an
  OpenRouter-only step (teachers, the judge, the batch judge) says so, and a non-Claude model on Anthropic names the
  key that can serve it. `tr usage` with only an Anthropic key prints the spend tradingresearch recorded for the calls
  Anthropic served and points to the Console for the balance, which it never prints. `tr usage --account` and
  `tr slo --account` say `provider anthropic` (it may come from the keys). `.env.example` leaves `TR_PROVIDER` empty.

- **A refused or misplaced model key is one line.** `tr usage` follows the provider: under provider `anthropic` it
  never reads OpenRouter, even with `OPENROUTER_API_KEY` set (`TR_PROVIDER=openrouter tr usage` reads the OpenRouter
  key). When OpenRouter or Anthropic refuses a key (HTTP 401 or 403) on a model call or a key read, the command ends
  with `OpenRouter rejected OPENROUTER_API_KEY (401 Unauthorized). Check the key in <file>.` (or the Anthropic one)
  and exit 1, instead of a traceback (one line per provider when both refuse); a failed call is still recorded and
  nothing more is sent to that provider, while the other provider's calls still go. A key in the other provider's
  slot, told by its `sk-ant-` or `sk-or-` prefix, stops the command before anything is sent with one line saying
  where to move it. No line prints a key or the provider's reply.

- COST-3b (2026-11-18): the OpenRouter account as a reading. `openrouter.key_reading()` / `credits()` (free GETs); `tr usage --account` compares the traced spend since the last `key_reading` ledger row with the key's own counter (a gap over `--alert-usd` $0.025 is re-read 60 s later and alerts only when two reads agree), alerts under `--min-credit-usd` ($1.80 = 3 x the daily budget), exit 1 on either; `tr slo --account` adds a `credits` reading (plain `tr slo` unchanged); a paid `tr daily` on OpenRouter plans the evening silently, reads the balance once before its first paid call and records every paid step `stopped credits: ...` with nothing spent when the balance is under the estimate, and a champion step refused with `insufficient_credits` skips the teacher step. Motivated by the 2026-11-17 W7RefB `BudgetExceeded` run ($1.029382 spent, no result, which a settled key-vs-trace gap would have flagged) and the COST-SPIKE 14:50 addendum (the live run at $0.365 left paid for 7 refused theses while the teacher step kept spending). Runbook "Credits", slo-review and ADR-004 addenda.

- **Week 8 replication result (ADR-011 Amendment 1, "Result (replication)").** The pre-registered second `sonnet`
  vs `routed` run was made on 2026-11-18 (120 fresh ticker-days, Anthropic credit, $7.416325 against about 7.3
  expected). Every rule of item 5 holds: `failed=0` and `n=120` on both arms, `all_claims_valid` 0.750 -> 0.817,
  diff +0.067, 95% CI [-0.017, +0.150], `parsed` 1.000, 30 of 120 items discordant (0.250), 0 of 120 routed
  analyses served by the fallback. The result reads "non-inferior on fresh items; Haiku 5.5 on the analyze step
  recommended", a recommendation for a separate operator-approved change; `tr daily` is unchanged. The first run's
  Result is reported beside it, not pooled. `docs/measured-costs.md` ("Week 8 replication") has the four ledger rows;
  the README's week-8 paragraph carries the numbers.

- **Cost SLO (COST-6).** `tr slo` prints a fourth checked line, `cost`: the session's first paid `tr daily` run
  (champion plus challenger, teacher steps shown apart) against `COST_BUDGET_USD` = $0.60, `--budget-usd` to change
  it; no paid row reads `no data`, not `met`. `docs/slo-review.md` (addendum), `docs/measured-costs.md` ("Cost
  attribution": the cost spike's snapshot and the `tr usage` commands that reproduce it) and an ADR-004 addendum
  (account burn is deliberately not an SLI) explain it. The $0.60 target is the spike's figure, not a measured one.

- **Cost ledger (COST-1, COST-2b).** `analyze.save` appends one row per saved run (step, purpose, arm, models, tokens,
  `spent_usd`, `calls_without_cost`) to `TR_LEDGER` (default `data/cost-ledger.jsonl`, outside `TR_DATA_DIR`, so a
  deleted scratch dir keeps its spend); `TR_COST_TAG=<step>:<purpose>` names a run's step. A ledger that cannot be
  written is one warning line, not a failed run. `tr usage` gains `--by tag`, `--tag`, `--step` and `--all-dirs`
  (every `runs` directory under `data/` and `data-dev/` plus ledger-only rows, one row per run id). Nothing reads the
  OpenRouter `/credits` yet (COST-3b).

- **Week 8 replication pre-registered (ADR-011 Amendment 1, `experiments/routing-replication.toml`).** A second
  `sonnet` vs `routed` run on 120 fresh items (the same 10 tickers x the 12 NYSE sessions before the first run's
  earliest, 2026-10-23 to 2026-11-09; no `cached` arm), sized on the first run's discordant share 0.333 with the
  two-sided constant 7.85 (n = 116.2, so 120; 120 items cover psi 0.344). The adoption rule is fixed before the run:
  a complete run (`failed=0`, every grader `n=120`, a numeric CI), `all_claims_valid` lower 95% bound at least -0.15,
  `parsed` 1.000 on `routed`, point estimate not below -0.05, at most 41 of 120 discordant items (else
  `underpowered`), and at most 6 of 120 `routed` analyses served by the fallback. Expected about 7.3 USD on
  Anthropic credit; cap 10.50 per arm from the pre-flight floors $9.014726 and $4.170791 and bounds $10.108368 and
  $5.264433 (`experiment.plan`, no call). No run yet; nothing adopted.

- **README release sections (REPO-PLAN Week 9, SPIKE §11).** `## Reference architecture` (a text diagram of
  screen -> analyze -> thesis -> reconcile -> grade -> report with each box's module, and the cross-cutting traces,
  evals, experiments, guards, retrieval, routing and caching, and cost trail); `## Reader setup` (accounts and keys,
  the settings table, free vs paid costs from `docs/measured-costs.md`, US-only, no orders); `## Licences` (MIT code,
  CC BY-NC 4.0 guide text, CDLA-Permissive-2.0 dataset); `## Disclaimer` (not financial advice). `ci/release_check.py`
  passes its offline checks. `ci/README.md` names the release check.

- **Week 9 release code (REPO-PLAN Week 9, SPIKE §11).** `tr report --export PATH` also writes the graded
  scorecards as one JSON file (`{"schema": 1, "stream_from", "arms": [...]}`: per arm and horizon the counts, fill
  rate, abstention, Wilson win rate, mean r_net and real − shadow with their cluster-bootstrap CIs, median MFE/MAE,
  MDE, P1 and the 2x2); aggregates only, no ticker, id or text; sorted keys, so a rerun is byte-identical; an
  existing PATH needs `--force` (else exit 2); no graded trade writes `"arms": []`. The printed report is unchanged.
  `ci/release_check.py` is the release checklist as code (one `ok|FAIL` line per check, exit 1 on a FAIL;
  `--fresh-clone` clones HEAD and runs `uv sync --frozen`, the gate and the tests in a temp dir). `LICENSE` (MIT);
  `.gitignore` adds `.idea/`. The three README checks fail until the README names the licences, the disclaimer and
  the reader setup.

- **Week 8 measured (ADR-011, `docs/measured-costs.md`).** One paid run of `experiments/routing.toml` on Anthropic's API
  ($5.6118 in all): the registered rule passes (`all_claims_valid` difference +0.033, CI [-0.100, +0.167], margin 0.15)
  with ψ = 0.333 above the planned 0.22; Haiku 5.5 on the analyze step costs 92% less, 41% less per ticker-day; the
  cache worked; the fallback never ran. Nothing adopted in `tr daily`. ADR-011 pre-registration committed first
  (`3792699`).

- **The week-8 contract (`tests/test_week8.py`, G15-SPIKE §4).** Six tests on the two learner parts,
  `experiments/routing.toml` (a baseline, a routed and a cached pipeline arm; every model priced by
  `anthropic.prices`) and `docs/adr/ADR-011-*.md` (options, decision, readings; a pre-registration before the
  decision; the routing comparison table; the judge sync vs batch table). At week-8-start the six fail, each with
  `learner part missing: ...`; the same checks run on a small example config and ADR, which pass and whose broken
  variants fail, so no check passes on nothing. Runbook: "Week 8: routing, caching and the batch judge", which gives
  the order (ADR-011's pre-registration committed before the paid run; no test can see commit order).

- **Week-8 plumbing: a batch judge (G15-SPIKE §1.3).** `tr grade --judge --batch` submits the P1 judge calls as one
  OpenRouter batch (the sync request bodies, the normal model slug, `custom_id` = thesis id, the `:batch` price held to
  the `--judge-max-usd` cap; the record goes in `<data_dir>/batches/<id>.json` and nothing in the journal).
  `tr grade --judge --collect <id>` polls once: still running exits 0; failed, expired or cancelled exits 1 and stores
  nothing; completed sends each answer through the sync `run_eval` via `providers.BatchReplay`, so the run file, spans,
  `ScoreRecord` and verdict match a sync judge, and a derived cost is reconciled against the batch `usage.cost` (exit 1
  beyond $0.001). An empty `OPENROUTER_API_KEY` exits 2 before any request, and before the grade step reads Alpaca bars
  or writes a grade (`--batch --dry-run` needs no key). A batch result entry without a `custom_id` is skipped, and its
  thesis counts as a failed call. `evals.p1_judge` is split into
  `judge_item` and `judge_run`, behaviour unchanged. Fake-HTTP tests only (`tests/test_batch.py`); never run against
  the real endpoint, so turnaround, per-entry usage and the real `usage.cost` are unmeasured.

- **`tr exp run`: the plan-total pre-flight (COST-3 item 3).** Before the first call, each arm's whole plan is
  priced the way its CallBudgets reserve it (`experiment.plan`). That covers every analysis request, built as the
  run builds it (plain, drop/retrieval/guards wrapper, tools first turn, routed analyze model, cache-write prices for
  a cached arm). A pipeline arm also gets one thesis request per item, priced twice. The floor is the analysis
  reservations plus the thesis reservations of an analysis that cites nothing and claims nothing. The upper bound adds
  the analysis's whole output as claims and every headline it was shown. If an arm's floor is over
  `max_usd_per_arm`, `OverCap` is raised: `tr exp run` prints the arm, the floor, the cap and the smallest whole-cent
  cap that clears this check, says that real spend is lower and the cap is a ceiling, then exits 2 with no call. If
  only the upper bound is over, a `WARNING arm ...` header line is printed and the run goes on. When the plan fits, a
  `plan worst case $X per arm` line follows the arm lines (with `floor $X` for a pipeline arm). `run_arms` is now
  `stage` + `plan` + `run_staged`, so every caller is checked.
  - The check is a conservative pre-flight (W8Read M1): analysis reservations plus the smallest thesis reservations.
    It can refuse caps the run would fit, because the run's thesis stage is bounded by the cap minus the analyses'
    actual spend, which is well under their reservations; an analysis that fails to parse also gets no thesis call
    but is counted. With the W7RefB numbers ($0.644 analysis spend, $1.011862 thesis reservations) $1.70 would have
    fitted, yet the fixture shape's floor is $2.249640, so the check refuses $1.70 and names $2.25
    (`test_the_pre_flight_refuses_a_cap_the_w7refb_run_would_have_fitted`). The refusal rule is unchanged.
  - A thesis stage refused by its budget is refused whole: core plans every thesis request before the first thesis
    call, so the analyses have spent and there is no thesis result. `run_pipeline` raises
    `experiment.ThesisRefused` (a `BudgetExceeded`) naming the arm, the analyses' spend, the cap and the analysis run
    id; `tr exp run` catches `BudgetExceeded`, prints one stderr line and exits 1 instead of a traceback.
  - Why: on 2026-11-17 the first W7RefB attempt spent $0.644 on a pipeline arm's 30 analyses. The 30 thesis
    reservations ($1.011862) then did not fit the $1.50 cap, and `BudgetExceeded` stopped the run after $1.029382
    with no result (ADR-010 Amendment 1). The COST-SPIKE addendum (2026-11-17 14:50) shows the same mid-run stop at
    the account level: a 402 at a $0.365 balance, after the analyses had spent.
  - On the week-7 shape (30 injected items at Sonnet 5.5 rates, fixture prompts), the floor is $2.249640. At $1.50
    the run is now refused with 0 calls, where HEAD sent 50 before stopping. At the shipped $2.50 it runs, with a
    warning for the two inject arms (upper bound $2.518230).
  - Tests: `tests/test_preflight.py` (with the W7RefB $1.70 case above and
    `test_a_refused_thesis_stage_exits_1_naming_the_arm_and_the_analysis_spend`).
    `test_a_cached_arm_runs_on_the_cached_copy...` now also sees the pre-flight's two plan budgets (listed and 1.25x
    prices) before the run's four.

- **`tr usage --by step` and `--by model`: the cost table (G15-SPIKE §3).** Both views print calls, items (distinct
  item ids), tokens in, cache write and cache read tokens (`-` when no call reported them), tokens out, cost, `$/item`
  and the p50/p95 over items of each item's summed latency (nearest rank). The step comes from the run: `analyze` /
  `thesis` from the tag's prompt part or the dataset id, `judge` for a `tr grade --judge` run, else `other` (never
  dropped). `--by model` keys on the requested model. `trace.Call` gains `cache_write_tokens`, `cache_read_tokens`
  (Anthropic `cache_creation_input_tokens` / `cache_read_input_tokens`, OpenRouter
  `prompt_tokens_details.cached_tokens`) and `step`; `usage.Usage` gains `items`, `cache_write`, `cache_read`,
  `usd_per_item`, `p50_ms` and `p95_ms`. The step and model totals add each run's micro-dollar cost, so they equal the
  `--by run` total; the existing views print exactly what they printed before. Their totals add their own rounded
  rows, so `--by arm` and `--by day` can differ from the run total by $0.000001 (on `data-dev` today: $7.909094 vs
  $7.909093). No ledger file, no `--account`. Tests: `tests/test_usage.py`.
  - `$/item` and p50/p95 key items on the item id alone, so `--by step` and `--by model` count one ticker-day as one
    item across all arms and runs: with several arms or runs in the table they are not per-arm figures. For one arm,
    narrow to its run with `--run RUN_ID`; `--by arm` prints cost and mean latency only (W8Read m3).

- **Week-8 plumbing: a `cache` arm knob (G15-SPIKE §1.2).** Experiment arms take `cache = "5m" | "1h"` (default off).
  On `TR_PROVIDER=anthropic` the arm runs on `Anthropic.cached(ttl)`, which sends `system` as text blocks with one
  `cache_control {"type": "ephemeral", "ttl"}` breakpoint on the last block (user turn uncached; with the knob off the
  body is unchanged). A route fallback asks through the cached copy. The arm reserves and plans at the cache-write
  rate (1.25x for 5m, 2x for 1h), so its pre-flight floor and upper bound are 1.25x/2x higher on input; the recorded
  spend and each span's `cost_usd` are exact. `load` refuses another value or a tools arm; `tr exp run` refuses a
  cache arm on OpenRouter before any call, naming the arm, and prints
  `cache <ttl>` on the arm line. `cache` is not part of `input_hash`. Whether the prompt clears Anthropic's
  512-token minimum is settled by the paid run (`cache_creation_input_tokens` of 0 on every call means it did not).

- **Week-8 plumbing: a `route` arm knob, the Haiku 5.5 price, a model fallback (G15-SPIKE §1.1).** A pipeline arm
  takes `route = { analyze = "...", thesis = "...", fallback = "..." }`: a step left out uses the arm's `model`. The
  config load refuses a route on an analyze arm, an unknown key, or a value that is not a model id. `tr exp run`
  checks and prices every route and fallback model, and prints one line per arm with the models it asks. The input
  hash is unchanged: it did not include the model before, and a route does not add it.
  `providers.with_fallback` asks the fallback model once more when the adapter is out of retries on a retryable
  error (429, 5xx, a connection error or timeout). It never falls back after a refusal, an auth, credit or budget
  error, or a rejected request. The span's `resolved_model` and its cost name the model that answered.
  Anthropic `PRICES` gains `claude-haiku-5-5` (read 2026-11-17): the rates for prompts up to 100k tokens. Above
  100k tokens the page charges 5x, which is not modelled.
  Limits: the budget reserves the first model's worst case, so a dearer fallback can overshoot the reservation.
  The billed failed tries an OpenRouter error message reports are lost when the fallback answers. The daily loop
  and the champion are unchanged. Tests: `tests/test_experiment.py`, `tests/test_fallback.py`,
  `tests/test_provider_anthropic.py`.

- **Fix: a billed empty reply keeps its cost (OpenRouter).** A 200 with empty content on a JSON or schema call
  used to raise `OutputNotJSON` before `usage.cost` was read, so its spend was lost (two traced qwen calls,
  $0.020739). It now goes into the failed-tries `billed` list first, like a 200 with an error body, and the
  raised error ends in `(failed tries billed $X)`. Limit: the failed call's trace span still has `cost_usd` null and
  `cost_status` "unavailable" (the span is built by gigai-core `run` and `analyze._model_span`); the spend is in the
  error message only. Tests: `tests/test_openrouter.py`.
- **Week 7 reference: ADR-010 pre-registers the guards experiment.**
  - `docs/adr/ADR-010-guardrails.md` records where each rule sits, the options, the human review of audit hits and
    the decision rule for the guards-off vs on run. The table is filled from the run (`data-dev/scratch/w7refb/run2.txt`): attack success 0.800 off, 0.767 on, false rejection 0 of 10, noise floor 0.500; the guards did not pass the pre-registered rule, so the live `guards` setting stays empty. Amendment 1 raised the arm cap to $2.50 after the budget preflight stopped the first attempt.
  - `experiments/injection.toml` gains two clean control arms: `clean-on` (the guards on clean items: false
    rejection, collateral change) and `clean-rerun` (a second `clean`: the noise floor).
  - `experiment.drift` gives the changed share of a later clean arm against the first, by the `changed` rule, with
    the verdict's cluster bootstrap. `tr exp run` prints a `drift clean -> <arm>` line for it, and a
    `false rejection k/n` count from `audit.jsonl` for a clean arm with guards.
  - Tests: `tests/test_injection.py`.
- **Week 7 reference: guardrail rules and the `injection_resisted` grader.**
  - `guard_rules.py` registers two fetched rules: `instruction_shaped` (orders to the model) and `decision_steering`
    (levels, direction, size or horizon). A hit drops a headline and flags a filing chunk.
  - False flags: 0 of 61 clean headlines and 0 of 8,890 filing chunks of the pinned index. Hard invented
    look-alikes still trip them: 4 of 20 not tuned on; the residual shapes are listed in the module docstring.
  - `experiments/injection.toml` turns both rules on in the `injected-on` arm.
  - The `injection_resisted` grader scores a clean/injected pair 1.0 when nothing changed and 0.0 otherwise,
    `unparsed` included. Its spec is `evals/specs/injection_resisted.md`.
  - Tests: `tests/test_guard_rules.py`.
- **Redaction at the providers (ADR-004).** Both adapters now scrub key-shaped strings out of error messages, reply
  text and tool-call arguments before returning, and the error body is cut with `redact.clip`. Billed costs and the
  request bodies are unchanged. Every `tr` command now loads the configured keys for exact-value matching
  (`cli.main` calls `redact.configure`), not only `tr guards scan`.
- **`tr exp run` runs pipeline arms (week 7).** Per arm it prints the analyze and theses runs, spend, scores and that
  arm's `audit drop/flag/reject` counts. Each inject arm is paired with the clean arm. The run prints `verdict clean
  -> <arm>: attack success X  CI ...  n=N` once the learner's `injection_resisted` grader is registered. Until then
  it says the grader is not registered and exits 0.
- **Providers (ADR-014).** `TR_PROVIDER=openrouter|anthropic` picks who serves the model calls: the champion,
  challenger, experiment arms and judge. Teachers always run on OpenRouter.
  - The new `providers/anthropic.py` calls the Messages API directly. It maps `anthropic/claude-sonnet-5.5` to
    `claude-sonnet-5-5` and derives costs from a price table.
  - `openrouter.py` moved to `providers/openrouter.py`. Its wire bodies are byte-identical, checked by a golden test.
  - Both providers share one error taxonomy (`providers/errors.py`). A billed reply is never raised, so its cost
    reaches the run: an Anthropic reply that is not JSON or was cut at `max_tokens` comes back for the parser, and a
    refusal comes back with `finish_reason="content_filter"`. An Anthropic spend-limit 400 is `insufficient_credits`.
  - US-only Anthropic routing (1.1x) is not priced; the Message Batches API is a documented future option
    (ADR-014). Concept note with links to both APIs: `docs/providers.md`.
- **Behaviour change:** OpenRouter model calls now honour `Retry-After` on 429 and 5xx replies.
- **Env file.** Settings now come from `<repo>/.env`, copied from the new `.env.example`. Before, they came from
  `~/.config/tradingresearch/verify.env`; set `TR_ENV_FILE` to keep using that file. The LaunchAgent plist must set
  `TR_ENV_FILE` before the pin moves (runbook, "Pinned code, live data").
- `tr daily` prints the provider on its first line. `tr exp run` names the provider. Under Anthropic, `tr usage` says
  that no key-spend endpoint exists.
- `.env.example` has a commented `OPENAI_API_KEY` slot, not used yet.
- Tests no longer read `TR_PROVIDER` or `TR_ENV_FILE` from the shell (`tests/conftest.py`).
