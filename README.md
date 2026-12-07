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
- Alpaca market data: `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY` (`tr bars`, `tr snapshot`, `tr analyze`,
  `tr exp run`).
- SEC EDGAR: `TR_SEC_USER_AGENT`, a name and email (`tr facts`, `tr snapshot`, `tr analyze`, `tr exp run`).

Each chapter of the build guide starts at a tag (`week-1-start`) and ends at one (`week-1-end`):
`git checkout week-1-start`, `git log --oneline week-1-start..week-1-end`.

- `prompts/<version>.txt`: the system prompts. A new prompt is a new file, never an edit.
- `experiments/*.toml`: experiments as config (`uv run tr exp run experiments/observe.toml`).
- `evals/`: your labels, taxonomy and eval specs. `src/tradingresearch/evals.py` is the grader registry.
- `data/` (or `$TR_DATA_DIR`): journal, bars, EDGAR cache, traces, run files. Never committed.
