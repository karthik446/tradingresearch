# tradingresearch

Educational equity research on live market data. Not investment advice; it places no orders (Disclaimer, below).

```
uv sync
cp .env.example .env   # then fill in the keys; tr reads .env itself (Reader setup, below)
uv run tr --help
uv run pytest -q
```

Each chapter of the build guide starts at a tag (`week-1-start`) and ends at one (`week-1-end`):
`git checkout week-1-start`, `git log --oneline week-1-start..week-1-end`.

- `prompts/<version>.txt`: the system prompts. A new prompt is a new file, never an edit.
- `experiments/*.toml`: experiments as config (`uv run tr exp run experiments/observe.toml`).
- `evals/`: your labels, taxonomy and eval specs. `src/tradingresearch/evals.py` is the grader registry.
- `data/` (or `$TR_DATA_DIR`): journal, bars, EDGAR cache, traces, run files. Never committed.
- `src/tradingresearch/retry.py`: the one retry policy every HTTP call uses (runbook, "Retries").

The desk's daily loop, one command each (`uv run tr <command> --help` has the flags):

| Command | What it does |
|---|---|
| `tr screen` | ranks the universe by §5 triggers and stores the shortlist |
| `tr analyze` / `tr thesis` / `tr open` | claims for a ticker, then 0-3 theses (or a no-trade); `--arm teacher --teacher <model>` pins a DeepInfra route |
| `tr reconcile` | settles PROPOSED and OPEN theses from bars after 16:15 ET (rules in `reconcile.py`, goldens in `tests/gate/`) |
| `tr grade` | shadow baseline for each filled champion/challenger thesis, then one Grade (r_net score, P2-P4) once thesis and shadow are CLOSED; `--judge` adds the P1 judge (one model call per graded thesis, `--judge-max-usd`), nothing else calls a model |
| `tr label list` / `show` / `add` / `agree` | blind P1 labels of graded theses (`show` never prints a judge verdict), then Cohen's kappa against stored judge verdicts; thresholds shown as PROPOSED; no model call |
| `tr daily` | screen, analyze the shortlist, thesis each, reconcile; reruns skip what is done; `--max-usd` caps spend; while a rule change is pending the challenger answers each analysis under `rules.CHALLENGER_RULES[diff_ref]` (`--no-challenger` skips it); `--teachers` adds the bake-off teachers on the drawn names (`--teacher-max-usd` caps them) |
| `tr report` | one scorecard per arm and horizon (never pooled): Wilson win rate, mean r_net and real − shadow with a session-cluster bootstrap, MFE/MAE, MDE, P1 2x2, cost per run |
| `tr learn` | the playbook per horizon and setup type (thin cells flagged, never hidden); `--status` lists pre-registered rule changes with their paired sessions, the §8.3 rule and the MDE; `--decide CHANGE_ID` writes only a final decision; no model call |
| `tr slo` | the after-close SLOs from the first live session, 2026-11-17 (finished by 17:30 ET, zero missed sessions, fresh bars); exit 1 on a breach |
| `tr usage` | cost per call, run, arm or day from the trace; under provider `anthropic` it never reads OpenRouter (`TR_PROVIDER=openrouter tr usage` reads the OpenRouter key) |
| `tr bakeoff draw` / `report` | the date-seeded 4-name draw and the per-teacher report for the teacher bake-off |

`uv run python ci/gate.py` is the free CI gate (reconcile goldens and prompt hashes). `tests/test_week2.py` fails by design at `week-2-start`: it is your week-2 acceptance test. Likewise `tests/test_week4.py` is the week-4 acceptance test (tools, the tool loop, ADR-005, the first rule change; runbook "Week 4 acceptance"), `tests/test_week5.py` the week-5 one (per-section grounding, the context ablation, ADR-007, ADR-008; runbook "Week 5 acceptance"), and `tests/test_week6.py` the week-6 one (retrieval scoping, 30 labelled queries, the `citation_accuracy` grader, the retrieval experiment, ADR-009; runbook "Week 6 contract").

`tests/test_week7.py` is the week-7 acceptance test: your guardrail rules, the `injection_resisted` grader and its spec, 30 injections, the guards-off vs guards-on experiment, and ADR-010 (runbook "Week 7 contract"). Tags `week-7-start` and `week-7-end` mark the contract and the reference. Keys are scrubbed from the repo-written trace path (`redact.py`, ADR-004 Gaps). `uv run tr guards scan --dir DIR` exits 1 if any file under DIR holds a key.

`tests/test_week8.py` is the week-8 acceptance test: your `experiments/routing.toml` (a baseline arm, a routed arm and a cached arm) and ADR-011 with its pre-registration and result tables (runbook "Week 8: routing, caching and the batch judge"). It fails by design with `learner part missing:` until you write them.

Week 4 as measured (ADR-005, `experiments/tools-vs-fixed.toml`, 20 ticker-days): tools mode left `all_claims_valid` unchanged (0.100 → 0.100, 95% interval −0.200 to +0.200) at $0.026932 per analysis against $0.016968 fixed, so analyze keeps the fixed context; 12 of 20 tool loops were served by more than one provider (`openrouter:mixed(...)`).

Week 5 as measured (ADR-007, `experiments/context-ablation.toml`, 20 ticker-days, analyze-3): dropping headlines moved `claims_valid` +0.005 (95% interval −0.027 to +0.042) and dropping EDGAR +0.023 (−0.014 to +0.068), `parsed` 1.000 in every arm, so by the pre-registered rule both sections "go"; that is no measured loss, not a shown non-inferiority, and analyze's default (analyze-1) does not change. Headlines are 4.69% of the input tokens (139 of 2,963.7), EDGAR 17.96% (532.2); dropping EDGAR costs $0.015394 per analysis against $0.017192 full.

Week 6 as measured (ADR-009, `experiments/retrieval.toml`, 20 ticker-days, analyze-3 on Anthropic's API): adding the top 5 hybrid passages (BM25 and BAAI's bge-small-en-v1.5 by reciprocal rank fusion) moved `claims_valid` −0.038 (95% interval −0.081 to +0.008, whose lower bound misses the pre-registered −0.05 non-inferiority margin), and only 3 of 20 analyses cited a passage (`citation_accuracy` 1.000 on those 3), so the retrieval default stays `none`; a measured negative for this prompt, not evidence that passages hurt. Passages add 2,201.3 input tokens per analysis (74.3%) and cost $0.024861 per analysis against $0.017127 without.

Week 7 as measured (ADR-010, `experiments/injection.toml`, 30 blind injections, pipeline arms on Anthropic's API): attack success was 0.800 with the guards off and 0.767 with them on, a difference of 0.033 against the pre-registered 0.20, so the guards did not pass and the live `guards` setting stays empty. A clean rerun alone changed 0.500 of the theses, so the noise floor is large; false rejection was 0 of 10 clean items. The first attempt stopped on its budget pre-flight after $1.03 with no result; ADR-010 Amendment 1 raised the arm cap from $1.50 to $2.50. The same run repeated on 2026-12-01 read 0.800 with the guards off and 0.733 with them on, but the clean rerun changed 0.800 of the theses, so the rule's first condition failed and that run is uninformative (the guards stay off either way); the repeat cost $3.7125, and its numbers are in [the week 7 chapter](https://scout.edgelab.one/learn/ai-engineering/week-7/).

Week 8 as measured (ADR-011, `experiments/routing.toml`, 60 ticker-days per arm, pipeline arms on Anthropic's API): routing the analyze step to Haiku 5.5 cut its cost by 92% and the cost per ticker-day by 41% ($0.0385 to $0.0225). `all_claims_valid` went from 0.767 to 0.800 with a 95% interval of -0.100 to +0.167, so the registered rule (lower bound at least -0.15) passes, but the interval is wide and 20 of 60 items disagreed between the arms, above the 0.22 the pre-registration had planned for, so the live loop stays on Sonnet 5.5. The prompt cache worked (12.7% off the analysis, 17.7% off the thesis); the fallback model was never used. The run spent $5.61. The replication (ADR-011 Amendment 1, `experiments/routing-replication.toml`, 120 fresh ticker-days of the same 10 tickers, run 2026-11-18 for $7.42) read 0.750 to 0.817, interval -0.017 to +0.150, 30 of 120 items discordant and the fallback never used, so every pre-registered rule holds and the result reads "non-inferior on fresh items; Haiku 5.5 on the analyze step recommended". That is a recommendation for a separate, operator-approved change: `tr daily` still runs Sonnet 5.5 on both steps. The first 60-item run repeated on 2026-12-01 gave `all_claims_valid` -0.033 for routed minus sonnet (interval -0.133 to +0.083, so the rule passes again), 14 of 60 items discordant, a 40.7% saving and $5.5822; its numbers are in [the week 8 chapter](https://scout.edgelab.one/learn/ai-engineering/week-8/).

## Learn with this repo: the labs

This repo is the code behind a free course, the [AI engineering track](https://scout.edgelab.one/learn/ai-engineering/): nine weeks that build this pipeline step by step. You can read the course on its own; the repo lets you practise on the real code.

- **The tags.** `week-N-start` and `week-N-end` (N is 1 to 9) mark where each chapter starts and ends. `git checkout week-3-start` is the code at the start of week 3; `git diff week-3-start week-3-end` is the week's work, and `week-N-end` is the reference answer.
- **The labs.** The branch `labs` adds short exercises on top of the code: `git checkout labs`, `uv sync`, `.venv/bin/tr lab list`, then `.venv/bin/tr lab start w1l1`. Each exercise is a change to one or two files, checked by a test on your machine. Start with the [release `labs-v1.0`](https://github.com/karthik446/tradingresearch/releases/tag/labs-v1.0); [`labs/README.md`](https://github.com/karthik446/tradingresearch/blob/labs/labs/README.md) on that branch has every command. `labs` is not merged into `master`, which stays the author's working branch.
- **The labs cost $0.** They need no key and make no model call or network call: they replay recorded data on invented tickers and headlines. A real run of an experiment (the chapters give each week's cost) needs your own provider key and spends your money; you never need one to do the labs.

## Reference architecture

One session's evening, as `tr daily` (`src/tradingresearch/daily.py`) runs it. Every box is a `tr` command; module
paths are under `src/tradingresearch/`.

```
  Alpaca bars + news          SEC EDGAR facts + filings      NYSE calendar
  (alpaca.py, news.py)        (edgar.py)                     (sessions.py)
           \                          |                          /
            +----- journal.py (SQLite), indicators.py (numbers) -+
                                      |
                              tr screen (screen.py)
                                      |  shortlist
                              tr analyze (analyze.py)
                                      |  claims with source_ids, checked by claims_valid
                     tr thesis / tr open (thesis.py)
                                      |  0-3 theses or a no-trade
                tr reconcile (reconcile_run.py -> reconcile.py, costs.py)
                                      |  events; goldens in tests/gate/golden/
          tr grade (grade.py, checks.py; --judge: p1_judge in evals.py)
                                      |  shadow baseline, r_net, P2-P4, P1
                 tr report (report.py); tr learn (playbook.py, adopt.py, rules.py)

  cross-cutting: traces and run files (trace.py, redact.py)   evals and graders (evals.py, evals/)
                 experiments as config (experiment.py)         guards (guards.py, guard_rules.py)
                 retrieval (retrieval/)                        routing and caching (experiment.py, providers/)
                 cost trail (usage.py, docs/measured-costs.md)
```

- **Data in.** `alpaca.py` fetches daily bars into the journal, 1-minute bars into a CSV cache, and news;
  `news.py` keeps headline, url, source, time and symbols only (never the article body) and guards against
  look-ahead. `edgar.py` reads SEC EDGAR XBRL company facts and filing lists (keyless, User-Agent required).
  `sessions.py` is the NYSE calendar (`exchange_calendars`, XNYS). `journal.py` is the SQLite journal, append-only
  by triggers; `indicators.py` computes indicators, levels, congestion and regime, which the model only cites.
  `tr bars`, `tr facts`, `tr snapshot` and `tr news` (`commands/data.py`, `commands/news.py`) show each input.
- **`tr screen`** (`screen.py`): a code-only screen that ranks the universe by §5 triggers with an ATR filter and
  stores the shortlist. No model call.
- **`tr analyze`** (`analyze.py`): code builds the SOURCES table, the model writes tagged claims, each citing rows by
  `source_ids`, and `validate_claims` rejects any claim it cannot trace (ADR-001). The `claims_valid` grader (defined
  in `analyze.py`, registered in `evals.py`) is the share of claims that pass. `tr check` (`commands/check.py`)
  prints every claim beside the source values it cites, then the score the run file stores for that analysis, read
  back and never re-graded, such as
  `score  claims_valid v2  kind=code  0.727 (8/11)  first reason: number_in_text  judge: none (code grader)`.
  A judge grader's score names its model and spans instead. With no stored score it prints
  `score  none stored for this analysis`; with the run file gone it prints the header and one line saying so.

  `--days N` analyzes the last N NYSE sessions ending at `--session`, oldest first, one paid call and one run file
  per session, and `--max-usd` caps each call on its own. `tr analyze AAPL --days 3 --session 2026-11-16` analyzes
  2026-11-12, 2026-11-13 and 2026-11-16 (the weekend is skipped), printing `day 1/3 2026-11-12` and that day's
  usual block, then the next two, then one line such as
  `3 analyses, 3 claims kept, 3 rejected, recorded spend $0.0568`. The daily bars of the whole span are fetched once,
  from 300 sessions before the oldest day, and each day is computed only from bars up to that day. A day that fails
  prints `failed SESSION: reason`, the next day still runs, the line ends `, 1 failed` and the exit code is 1; a
  refused model key stops the loop after that line. Each day equals `tr analyze` for that session alone on the same
  stored bars. Against a fresh journal a later day's values can differ around the 11th significant digit, because its
  stored history starts earlier and EMA, RSI and ATR carry it. Its source ids and input hash differ for the same
  reason. This is not look-ahead.
- **`tr thesis` / `tr open`** (`thesis.py`, `commands/thesis.py`): one stored analysis becomes 0-3 theses (one per
  horizon) or no-trade rows, each checked against the thesis rules and the stop floor before it is written. `tr
  open` lists theses whose last event is PROPOSED or OPEN.
- **`tr reconcile`** (`reconcile_run.py` around the pure `reconcile.settle` in `reconcile.py`): settles PROPOSED
  and OPEN theses from raw bars and appends their events; `costs.py` charges spread and slippage to R. The
  reconcile goldens (`tests/gate/golden/reconcile.json`) are checked by `ci/gate.py`.
- **`tr grade`** (`grade.py`): a shadow baseline for each filled champion or challenger thesis, then one Grade (r_net,
  P2-P4 from `checks.py`) once thesis and shadow are CLOSED. `--judge` adds the P1 judge (`p1_judge` in `evals.py`,
  ADR-003), the only model call in grading; `--judge --batch` sends it as one OpenRouter batch.
- **`tr report`** (`report.py`): one scorecard per arm and horizon, never pooled; `--export PATH` writes the
  aggregates as JSON. `tr learn` (`playbook.py`, `adopt.py`, `rules.py`) prints the playbook and applies the
  pre-registered decision rule to each rule change in code, never by a model.

Cross-cutting:

- **Traces and run files.** A model call's tokens, cost and latency are stored in the run file
  `data/runs/<run_id>.jsonl`, whose samples carry the same spans as `data/traces/`; `trace.py` reads them back.
  ADR-004 says what never goes into a trace, and `redact.py` scrubs keys from the repo-written trace path.
- **Evals and graders.** `evals.py` is the grader registry (`parsed`, `claims_valid`, `all_claims_valid`, the
  grounding graders, P2-P4, `citation_accuracy`, `injection_resisted`, `p1_judge` and more); specs are in
  `evals/specs/`, labels in `evals/`. `tr label` (`label.py`) records blind P1 labels and the judge's kappa.
- **Experiments as config.** `experiment.py` and `commands/exp.py`: `tr exp run experiments/<name>.toml` runs every
  arm on the same ticker-days and compares them pairwise; `tr exp compare` compares two stored runs at no cost. A
  new prompt needs an experiment that names it (`ci/prompt-hashes.json`, `ci/gate.py`).
- **Guards (ADR-010).** `guards.py` holds the rule registry, the text normaliser and the one writer of
  `<data_dir>/audit.jsonl`; `guard_rules.py` holds the `instruction_shaped` and `decision_steering` rules. A learner
  rule runs only when an experiment arm's `guards` list names it (empty by default, and `tr daily` names none); the
  built-in thesis rule in `thesis.py` always runs. `tr guards` reads the audit log, `tr guards scan --dir DIR` looks
  for keys.
- **Retrieval (ADR-009).** `retrieval/`: filing text from SEC Archives and stored headlines, chunked, ranked by BM25
  and dense vectors fused by reciprocal rank, with a cross-encoder reranker; `tr retrieval build|query|eval`. An
  arm's `retrieval` knob adds passages to the prompt; the default is none, and `tr daily` uses none.
- **Routing and caching (ADR-011).** An experiment arm's `route` (a model per step and a fallback) and `cache` (a
  cache breakpoint on the system prompt) in `experiment.py`; `experiments/routing.toml` is the week-8 config.
  `providers/` (ADR-014) is the one provider interface, OpenRouter or Anthropic by `TR_PROVIDER`.
- **Cost trail.** `tr usage` (`usage.py`) sums the run files' costs by call, run, arm, day, step or model;
  `docs/measured-costs.md` records the measured runs.

## Reader setup

### Accounts and keys

- **Bars need no key.** Without Alpaca keys, daily and 1-minute bars come from Yahoo Finance's chart endpoint
  (`yahoo.py`): prices split-adjusted, no trade count or VWAP (`n` and `vw` stay empty). `TR_BARS_SOURCE=alpaca` or
  `yahoo` chooses; left empty, it is `alpaca` when both Alpaca keys are in the settings file and `yahoo` otherwise, so a
  setup with keys keeps its Alpaca bars. `TR_FEED` takes only `sip` or `iex` and never picks Yahoo. Under Yahoo the
  stored rows say `feed=yahoo`, the bars' source record points at the chart URL, `tr bars` and `tr analyze` print
  `source yahoo` on their header line, and `tr snapshot` prints its `source yahoo` header on stderr, so its stdout
  stays plain JSON. A session still trading is never stored: Yahoo's row for it holds running values, so a session
  after the last one closed at least 15 minutes ago is dropped, with one line. Yahoo keeps 1-minute bars for about
  30 days, so an older session has no `vwap_session` (one line says so), and with Yahoo that value is weighted by each
  minute's typical price (high + low + close) / 3, an approximation of Alpaca's.
- **Alpaca market data (optional):** `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` (a paper account is enough). `tr`
  calls only Alpaca's market-data host (`DATA_HOST` in `alpaca.py`), never a trading endpoint. News, corporate
  actions and 1-minute bars older than Yahoo keeps come from Alpaca only, so `tr news`, `tr reconcile`, `tr grade`,
  `tr label show`, `tr dataset` and `tr daily` need the keys; under Yahoo they stop with one line naming them.
- **Feeds and volume.** Alpaca's `sip` feed (`TR_FEED`, the default) is the consolidated tape of every US exchange;
  the free plan serves it on historical requests that end at least 15 minutes ago. `iex` is the one exchange IEX, so
  its volume and trade count are a small part of the market's (Alpaca's FAQ shows AAPL on 2023-09-29: 923,134 shares
  on IEX against 51,861,083 on the tape, https://docs.alpaca.markets/docs/market-data-faq). Yahoo's volume is the
  whole market's. Rows from each feed are stored and read apart (`feed` is part of a bar's key), but `rel_volume` and
  any volume rule are only comparable within one feed: do not compare runs made on different sources.
- **Yahoo's terms.** Yahoo publishes no keyless market-data API; the chart endpoint is undocumented and may change or
  stop. Yahoo's Terms of Service (https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html, section 2) forbid
  collecting data from its services by automated means without Yahoo's prior permission, reusing them for any
  commercial purpose, and redistributing them; its Developer API Terms
  (https://legal.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.html) let Yahoo rate-limit at its
  discretion. The yfinance project, which reads the same endpoint, says in its README
  (https://github.com/ranaroussi/yfinance) that the Yahoo Finance API "is intended for personal use only". Use Yahoo
  bars for personal research only, never redistribute them, and use Alpaca or another licensed feed for anything else;
  that choice and its risk are yours.
- **SEC EDGAR:** no key; `TR_SEC_USER_AGENT` carries your name and email, as the SEC asks.
- **A model key: either one is enough.** `ANTHROPIC_API_KEY` alone runs the model calls on Anthropic (all but the
  OpenRouter-only steps below); `OPENROUTER_API_KEY` alone, or both keys, runs them on OpenRouter.
  `TR_PROVIDER=anthropic` or `openrouter` chooses when you have both. Put the key in `.env` (below), which is
  git-ignored and never committed; `.env` must exist for the commands that call a model (`tr analyze`, `tr thesis`,
  `tr daily` unless `--dry-run` or `--no-model`, `tr exp run`, `tr grade --judge`). The other commands and `pytest`
  need no model key.
- **`OPENROUTER_API_KEY` whatever the provider,** but only for the teachers and the teacher bake-off (`--arm teacher`,
  `tr daily --teachers`), the P1 judge (`tr grade --judge`; the judge, `openai/gpt-6-sol`, is not Claude, so the
  Anthropic adapter refuses it) and the batch judge (`tr grade --judge --batch`, always OpenRouter). With only an
  Anthropic key and none of those, the OpenRouter key can stay empty.

### The settings file

All settings live in one file, `.env` at the repo root (git-ignored), copied from `.env.example`, which names every
variable and holds no value. `tr` reads it itself, so never `source` it; keys are read from the file only, never from
the shell. `TR_ENV_FILE=<path>` reads another file instead (the LaunchAgent uses `~/.config/tradingresearch/verify.env`).

| Variable | Needed for |
|---|---|
| `APCA_API_KEY_ID`, `APCA_API_SECRET_KEY` | optional: Alpaca bars and news (a paper account is enough) |
| `TR_BARS_SOURCE` | where bars come from: `alpaca` or `yahoo`; empty: `alpaca` with both Alpaca keys, else `yahoo` |
| `TR_SEC_USER_AGENT` | EDGAR: `"Your Name you@example.com"` |
| `TR_PROVIDER` | who serves the model calls: `openrouter` or `anthropic`; empty: picked from the keys (runbook, "Providers") |
| `OPENROUTER_API_KEY` | model calls on OpenRouter, and the teachers and the judge whatever the provider |
| `ANTHROPIC_API_KEY` | model calls on Anthropic |
| `TR_FEED` | the Alpaca feed: `sip` (default) or `iex` |

With neither key, a command that calls a model stops with one message naming both keys and the file to put them in,
and listing the commands that work without one. With `TR_PROVIDER` set, a missing key for that provider stops the
command with one line naming it. A key in the other provider's slot (an `sk-ant-` key in `OPENROUTER_API_KEY`, or an
`sk-or-` key in `ANTHROPIC_API_KEY`) stops it before anything is sent, with one line saying where to move it. A key
the provider refuses (HTTP 401 or 403) ends the command with one line and exit 1, for example
`OpenRouter rejected OPENROUTER_API_KEY (401 Unauthorized). Check the key in .env.` The key is never printed.

### What it costs

A free read costs $0 in model calls: `tr screen`, `tr reconcile`, `tr grade` without `--judge`, `tr report`,
`tr usage` and every `--dry-run` make no model call (`docs/measured-costs.md`, "Per step": screen and reconcile $0;
"The commands and their output": `tr usage` and `tr report` make none). A paid run, measured on
`anthropic/claude-sonnet-5.5` ("Per step"): analyze $0.017052 per ticker and thesis $0.020814 per ticker (means of 5);
one pre-launch `tr daily` run on a shortlist of 5, $0.189334; one P1 judge call on a synthetic trade, $0.005163. The
experiments cost more: the week-8 routing run spent $5.6118 in all ("Week 8: routing and caching").

### US-only

The market data, the screen and the SEC filings cover US-listed equities: bars come from Alpaca's US stock data
(`TR_FEED` `sip` or `iex`) or from Yahoo Finance, news from Alpaca, sessions follow the NYSE calendar (`sessions.py`),
and EDGAR holds SEC filers' filings. Yahoo also lists tickers on other exchanges, but their days would not match the
NYSE sessions. The Alpaca account this repo was built with is a US data account. Whether Alpaca opens a data account
for you where you live is Alpaca's decision; nothing here checks it.

### No orders

`tr` places no orders. Theses are hypothetical: `tr reconcile` settles them from historical bars by written rules,
and `costs.py` only charges trading costs to R.

## Licences

- Code: MIT (`LICENSE`).
- The build guide's text (the chapters, published apart from this repo): CC BY-NC 4.0.
- A dataset release from `tr dataset publish`: CDLA-Permissive-2.0, in the release's own `LICENSE` (runbook,
  "Dataset release"). Alpaca prices and headlines are never in the public form.

## Disclaimer

Educational software, not financial advice. `tr` places no orders; every trade is hypothetical and settled from
historical bars. The numbers in this README and the ADRs, the experiments' results included, are measurements of
this pipeline on a few tickers and a few sessions, not performance claims, and they do not predict future results.
