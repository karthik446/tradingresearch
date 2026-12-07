"""Run the real `tr` with every HTTP request answered here, for tests: no request leaves the machine.

    TR_ENV_FILE=<env file> python tests/tr_yahoo_fixture.py <case> <tr arguments...>

Yahoo's chart endpoint answers as <case> says: ok (the recorded AAPL fixture), 429, 429date (429 with Retry-After as
an HTTP date), 503, 404, empty (no rows), nulls (every price null), connect (no connection) or badjson (an HTML
page). Backoff sleeps are skipped.
TR_ENV_FILE is required, so a real .env is never read."""

import json
import os
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from tradingresearch import cli  # noqa: E402

if "TR_ENV_FILE" not in os.environ:
    raise SystemExit("set TR_ENV_FILE to a test env file")
CASE = sys.argv[1]
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "yahoo_aapl_1d.json").read_text())


def chart(**changes) -> dict:
    result = json.loads(json.dumps(FIXTURE["chart"]["result"][0]))
    result.update(changes)
    return {"chart": {"result": [result], "error": None}}


def answer(request: httpx.Request) -> httpx.Response:
    if request.url.host != "query1.finance.yahoo.com":
        raise AssertionError(f"unexpected request to {request.url.host}")
    if CASE == "connect":
        raise httpx.ConnectError("no route", request=request)
    if CASE in ("429", "503"):
        return httpx.Response(int(CASE), text="Too Many Requests\r\n")
    if CASE == "429date":
        return httpx.Response(429, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, text="Too Many Requests")
    if CASE == "404":
        return httpx.Response(404, json={"chart": {"result": None, "error": {
            "code": "Not Found", "description": "No data found, symbol may be delisted"}}})
    if CASE == "badjson":
        return httpx.Response(200, text="<html>Will be right back</html>")
    if CASE == "empty":
        result = chart()
        del result["chart"]["result"][0]["timestamp"]
        return httpx.Response(200, json=result)
    if CASE == "nulls":
        quote = {name: [None] * 5 for name in ("open", "high", "low", "close", "volume")}
        return httpx.Response(200, json=chart(indicators={"quote": [quote]}))
    return httpx.Response(200, json=FIXTURE)


httpx.HTTPTransport.handle_request = lambda self, request: answer(request)
time.sleep = lambda seconds: None
cli.main(sys.argv[2:])
