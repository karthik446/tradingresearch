# tradingresearch

Educational equity research on live market data. Not investment advice; it places no orders.

```
uv sync
cp .env.example .env   # then fill in your keys (see Prerequisites); tr reads it itself
uv run tr --help
uv run pytest -q
```

## Prerequisites

Keys go in `.env` in the clone (`cp .env.example .env`, then fill it in). `.env` is git-ignored and never committed;
`tr` reads it itself, and `TR_ENV_FILE=<path>` points to another file instead. It must exist for the commands that
call a model.

- A model key: `OPENROUTER_API_KEY` or `ANTHROPIC_API_KEY`. Either one is enough. With only `ANTHROPIC_API_KEY` the
  calls go to Anthropic directly; with both, OpenRouter is used unless you set `TR_PROVIDER=anthropic`.
  `tr analyze`, `tr exp run` and `tr usage` need one; `tr sessions`, `tr bars`, `tr facts`, `tr snapshot`, `tr check`
  and `uv run pytest` do not. `tr usage` follows the same choice: with Anthropic it prints the spend the run files
  record and points to console.anthropic.com for the balance; `TR_PROVIDER=openrouter tr usage` reads the OpenRouter
  key. Keys that start `sk-ant-` are Anthropic keys and `sk-or-` OpenRouter keys: a key in the other slot stops the
  command with a line saying where to move it, and a key the provider refuses (401 or 403) stops it with one line
  naming the key to check.
- Market data needs no key. With no Alpaca keys, `tr bars`, `tr snapshot`, `tr analyze` and `tr exp run` read daily
  and 1-minute bars from Yahoo Finance; with both `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` set they read Alpaca
  (feed `TR_FEED`: `sip` by default, or `iex`). `TR_BARS_SOURCE=yahoo` or `TR_BARS_SOURCE=alpaca` picks one whatever keys are
  set. Every stored bar and its source record say which one served it (`feed` is `sip`, `iex` or `yahoo`), and
  `tr bars`, `tr snapshot` and `tr analyze` print `source yahoo` on their first line when it is Yahoo.

  The sources do not give the same numbers, so results across them are not comparable. Alpaca's `iex` volume is
  the IEX exchange's share only, while `sip` and Yahoo count every US venue (consolidated), so `rel_volume` and
  every volume feature differ by source. Yahoo has no per-bar VWAP, so for Yahoo `vwap_session` is approximated
  from 1-minute bars as the typical price (high + low + close) / 3 weighted by volume, not the exchange VWAP; and
  Yahoo keeps 1-minute bars for about the last 30 days, so for an older session `vwap_session` is left out. Yahoo
  also serves a session still trading with running values, so under Yahoo a session that has not finished (until
  15 minutes after the close) is left out, with one line saying so: a stored bar is always a final one.

  Yahoo's chart endpoint is unofficial and undocumented: Yahoo can change or block it at any time, and the data is
  for personal research only, not for redistribution. Yahoo's
  [Terms of Service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) forbid commercial reuse and
  collecting data by automated means without Yahoo's permission; read them before you rely on it. The
  [yfinance](https://github.com/ranaroussi/yfinance) project, which uses the same endpoint, says the same: it is
  not affiliated with Yahoo, and the Yahoo Finance API is intended for personal use only. Set the Alpaca keys for a
  documented, licensed source.
- SEC EDGAR: `TR_SEC_USER_AGENT`, a name and email (`tr facts`, `tr snapshot`, `tr analyze`, `tr exp run`).

Each chapter of the build guide starts at a tag (`week-1-start`) and ends at one (`week-1-end`):
`git checkout week-1-start`, `git log --oneline week-1-start..week-1-end`.

- `prompts/<version>.txt`: the system prompts. A new prompt is a new file, never an edit.
- `experiments/*.toml`: experiments as config (`uv run tr exp run experiments/observe.toml`).
- `evals/`: your labels, taxonomy and eval specs. `src/tradingresearch/evals.py` is the grader registry.
- `data/` (or `$TR_DATA_DIR`): journal, bars, EDGAR cache, traces, run files. Never committed.
