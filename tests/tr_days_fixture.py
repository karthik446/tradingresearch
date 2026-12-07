"""Run the real `tr` with every HTTP request answered here, for tests: no request leaves the machine.

    TR_ENV_FILE=<env file with a fake ANTHROPIC_API_KEY> python tests/tr_days_fixture.py <tr arguments...>

Yahoo's chart endpoint answers with made-up daily and 1-minute bars for any ticker and NYSE session, the same numbers
every time. Anthropic /v1/messages answers with two claims on the close row of the prompt's SOURCES table, one that
passes and one with a number in its text, billed as 1000 input and 200 output tokens. EDGAR is left out (no
fundamentals rows) and the tokenizer is replaced by a fixed count. TR_ENV_FILE is required, so a real .env is never
read. test_analyze_days.py uses the same answers in-process."""

import json
import math
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from tradingresearch import analyze as an, cli, sessions  # noqa: E402

BASE = {"SPY": 650.0, "AAPL": 300.0}
MISSING: set[tuple[str, date]] = set()  # (ticker, session) pairs Yahoo has no daily bar for
STATUSES: list[int] = []  # the status of each model call in turn (0: the connection drops); 200 once it is empty
REQUESTS: list[httpx.Request] = []


def daily(ticker: str, day: date) -> tuple[float, float, float, float, int]:
    """o, h, l, c, v for one made-up session: a slow wave on a slight rise, a different level per ticker."""
    k = day.toordinal() - date(2025, 1, 1).toordinal()
    c = BASE.get(ticker, 100.0) * (1 + 0.08 * math.sin(k / 17) + 0.0004 * k)
    o = c * (1 - 0.006 * math.cos(k / 5))
    return o, max(o, c) * 1.008, min(o, c) * 0.992, c, 40_000_000 + (k * 7919) % 9_000_000


def chart(ticker: str, params: dict[str, str]) -> dict:
    first = datetime.fromtimestamp(int(params["period1"]), sessions.NY)
    last = datetime.fromtimestamp(int(params["period2"]), sessions.NY)
    if params["interval"] == "1d":
        days = [d for d in sessions.between(first.date(), last.date() - timedelta(days=1)) if (ticker, d) not in MISSING]
        stamps = [int(sessions.open_close(d)[0].timestamp()) for d in days]
        rows = [daily(ticker, d) for d in days]
    else:  # 1-minute bars over one regular session, open to close, drifting from the day's open to its close
        o, h, lo, c, v = daily(ticker, first.date())
        count = int((last - first).total_seconds() // 60)
        stamps = [int(first.timestamp()) + 60 * i for i in range(count)]
        mids = [o + (c - o) * i / max(count - 1, 1) for i in range(count)]
        rows = [(m, min(m * 1.0005, h), max(m * 0.9995, lo), m, v // count) for m in mids]
    quote = {name: [row[i] for row in rows] for i, name in enumerate(("open", "high", "low", "close", "volume"))}
    meta = {"symbol": ticker, "exchangeTimezoneName": "America/New_York", "dataGranularity": params["interval"]}
    return {"chart": {"result": [{"meta": meta, "timestamp": stamps, "indicators": {"quote": [quote]}}], "error": None}}


def claims(prompt: str) -> dict:
    [(source_id, (_, shown, unit))] = [(s, row) for s, row in cli.source_table(prompt).items() if row[0] == "close"]
    unit = None if unit == "-" else unit
    return {"claims": [
        dict(id="c1", tag="fact", text="Close was {value} USD.", value=float(shown), unit=unit,
             source_ids=[source_id], derived_from=[], steps=None),
        dict(id="c2", tag="fact", text="Close was 999 USD.", value=float(shown), unit=unit,
             source_ids=[source_id], derived_from=[], steps=None),
    ]}


def answer(request: httpx.Request) -> httpx.Response:
    REQUESTS.append(request)
    if request.url.host == "query1.finance.yahoo.com":
        return httpx.Response(200, json=chart(request.url.path.rsplit("/", 1)[-1], dict(request.url.params)))
    if request.url.host == "api.anthropic.com" and request.url.path == "/v1/messages":
        status = STATUSES.pop(0) if STATUSES else 200
        if status == 0:
            raise httpx.ConnectError("connection reset", request=request)
        if status != 200:
            return httpx.Response(status, json={"type": "error", "error": {"type": "error", "message": "refused"}})
        prompt = json.loads(request.content)["messages"][-1]["content"]
        return httpx.Response(200, json={
            "id": "msg_1", "model": "claude-sonnet-5-5", "stop_reason": "end_turn",
            "content": [{"type": "text", "text": json.dumps(claims(prompt))}],
            "usage": {"input_tokens": 1000, "output_tokens": 200}})
    raise AssertionError(f"unexpected request to {request.url}")


def install(patch) -> None:
    """Answer every request here and leave out EDGAR and the tokenizer; `patch(owner, name, value)` sets each."""
    patch(httpx.HTTPTransport, "handle_request", lambda self, request: answer(request))
    patch(an, "context_tokens", lambda system, prompt: 100)  # the tokenizer would download
    patch(an, "edgar_rows", lambda edgar, ticker, session: ([], []))
    patch(cli, "edgar_client", lambda cfg: None)


if __name__ == "__main__":
    if "TR_ENV_FILE" not in os.environ:
        raise SystemExit("set TR_ENV_FILE to an env file with a fake ANTHROPIC_API_KEY")
    install(setattr)
    cli.main(sys.argv[1:])
