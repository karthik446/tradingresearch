"""Run the real `tr` with every HTTP request answered here, for tests: no request leaves the machine.

    TR_ENV_FILE=<env file with fake keys> python tests/tr_mocked_http.py <status> <tr arguments...>

The model endpoints (OpenRouter /chat/completions, Anthropic /messages) and OpenRouter /key answer <status>; the
public OpenRouter /models list answers with prices. Market data is replaced by one fixed ticker-day per ticker and
session, as in the unit tests. TR_ENV_FILE is required, so a real .env is never read."""

import contextlib
import os
import sys
from datetime import date
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from factories import snapshot, source  # noqa: E402
from tradingresearch import analyze as an, cli, journal  # noqa: E402

if "TR_ENV_FILE" not in os.environ:
    raise SystemExit("set TR_ENV_FILE to an env file with fake keys")
STATUS = int(sys.argv[1])
MODELS = ["anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5", "anthropic/claude-haiku-5.5"]


def answer(request: httpx.Request) -> httpx.Response:
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [{"id": m, "pricing": {"prompt": "0.000002", "completion": "0.00001"}}
                                                  for m in MODELS]})
    return httpx.Response(STATUS, json={"error": {"type": "error", "message": "refused"}})


def ctx(ticker: str, session: date) -> an.Context:
    rows = [an.Row(source().source_id, "close", 230.0, "USD")]
    return an.Context(ticker, session, snapshot(ticker=ticker, session=session), [source()], rows)


httpx.HTTPTransport.handle_request = lambda self, request: answer(request)
an.context_tokens = lambda system, prompt: 100  # the tokenizer would download
an.gather = lambda conn, http, edgar, ticker, session, data_dir, feed, source: ctx(ticker, session)
cli.context_for = lambda args, cfg: (journal.connect(cfg.db_path), ctx(args.ticker, cli.session_arg(args.session)))
cli.bars_client = lambda cfg: contextlib.nullcontext()
cli.edgar_client = lambda cfg: None
cli.main(sys.argv[2:])
