"""`tr analyze TICKER --days N`: the last N NYSE sessions ending at --session, oldest first, the daily bars fetched
once for the whole span, each day computed from the bars up to it (no look-ahead), one paid call per day, a failed day
reported and skipped, a refused key ending the loop. Every HTTP request is answered by a mock market (synthetic bars,
the same for a symbol-day whatever range is asked) and a mock model, never the network; fake keys in a tmp env file."""

import json
import math
import os
import re
import subprocess
import sys
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import httpx
import pytest

from tradingresearch import analyze as an, journal, sessions
from tradingresearch.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
REPLY = json.loads((FIXTURES / "week4" / "turn2.reply.json").read_text())
MODELS = {"data": [{"id": an.DEFAULT_MODEL, "pricing": {"prompt": "0.000003", "completion": "0.000015"}}]}
KEYS = ("OPENROUTER_API_KEY=sk-or-fake-OOOO", "APCA_API_KEY_ID=placeholder-id", "APCA_API_SECRET_KEY=placeholder-secret")
COST = REPLY["usage"]["cost"]  # each mocked call's recorded spend
INIT = httpx.Client.__init__  # the real one: a second Market wraps it, not the first Market's
MONDAY = date(2026, 11, 16)
WEEK = [date(2026, 11, 12), date(2026, 11, 13), MONDAY]  # Thursday, Friday, then Monday over the weekend


def bar(symbol: str, day: date, scale: float = 1.0) -> dict:
    """A synthetic daily bar that depends only on the symbol and the day; `scale` moves its prices."""
    k = day.toordinal()
    c = ((400.0 if symbol == "SPY" else 100.0) + 10 * math.sin(k / 9) + (k % 7) * 0.3) * scale
    midnight = datetime.combine(day, time(), sessions.NY).astimezone(UTC)
    return {"t": midnight.strftime("%Y-%m-%dT%H:%M:%SZ"), "o": c - 0.4, "h": c + 1.1, "l": c - 1.3, "c": c,
            "v": 1_000_000 + (k % 11) * 1000, "n": 5000 + k % 13, "vw": c - 0.1}


def reply(prompt: str) -> dict:
    """One fact citing the first numeric SOURCES row at its value (kept) and one citing no row (rejected)."""
    sid, value = next((m[1], float(m[2])) for m in re.finditer(r"^(\S+) \| \S+ \| (-?[0-9.]+) \| ", prompt, re.M))
    claims = [dict(id="c1", tag="fact", text="The value was {value}.", value=value, unit=None, source_ids=[sid],
                   derived_from=[], steps=None),
              dict(id="c2", tag="fact", text="The stock rose.", value=None, unit=None, source_ids=["no_such_row"],
                   derived_from=[], steps=None)]
    body = json.loads(json.dumps(REPLY))
    body["choices"][0]["message"]["content"] = json.dumps({"claims": claims})
    return body


class Market:
    """The mock data and model APIs. `poison` scales every bar after that day; `missing` holds (symbol, day) bars not
    served; `status` answers a day's model call with that HTTP status instead of a reply."""

    def __init__(self, poison: date | None = None, missing=(), status=None):
        self.poison, self.missing, self.status = poison, set(missing), dict(status or {})
        self.daily: list[dict] = []  # the params of every daily-bars request
        self.minutes: list[str] = []  # the symbol of every 1-minute request
        self.prompts: dict[date, str] = {}  # the user prompt of each day's model call

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.host == "data.alpaca.markets":
            params = dict(request.url.params)
            if params["timeframe"] == "1Min":
                self.minutes.append(params["symbols"])
                start = datetime.fromisoformat(params["start"])
                bars = [{"t": (start + timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "o": 100.0, "h": 100.5,
                         "l": 99.5, "c": 100.2, "v": 1000, "n": 10, "vw": 100.1} for m in range(3)]
                return httpx.Response(200, json={"bars": {params["symbols"]: bars}, "next_page_token": None})
            self.daily.append(params)
            days = sessions.between(date.fromisoformat(params["start"]), date.fromisoformat(params["end"]))
            bars = {s: [bar(s, d, 1.5 if self.poison and d > self.poison else 1.0) for d in days
                        if (s, d) not in self.missing] for s in params["symbols"].split(",")}
            return httpx.Response(200, json={"bars": bars, "next_page_token": None})
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json=MODELS)
        if request.url.path.endswith("/chat/completions"):
            prompt = next(m["content"] for m in json.loads(request.content)["messages"] if m["role"] == "user")
            day = date.fromisoformat(re.search(r"SESSION: (\S+)", prompt)[1])
            self.prompts[day] = prompt
            if day in self.status:
                return httpx.Response(self.status[day], json={"error": {"message": "refused"}})
            return httpx.Response(200, json=reply(prompt))
        raise AssertionError(f"unexpected request {request.url}")

    def patches(self) -> list[tuple[object, str, object]]:
        """The mock transport under every httpx client, no EDGAR facts, and a token count that needs no download."""
        transport = httpx.MockTransport(self.handle)

        def init(client, *args, **kwargs):
            INIT(client, *args, **(kwargs | {"transport": transport}))
        return [(httpx.Client, "__init__", init), (an, "edgar_rows", lambda edgar, ticker, session: ([], [])),
                (an, "context_tokens", lambda system, prompt: len(prompt.split()))]


@pytest.fixture
def market(monkeypatch, tmp_path):
    """Install a Market on a tmp data dir and env file; `market(**options)` swaps in another one."""
    (tmp_path / "tr.env").write_text("".join(f"{line}\n" for line in KEYS))
    monkeypatch.setenv("TR_ENV_FILE", str(tmp_path / "tr.env"))
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_SEC_USER_AGENT", "tests placeholder@example.com")

    def install(**options) -> Market:
        mock = Market(**options)
        for owner, name, value in mock.patches():
            monkeypatch.setattr(owner, name, value)
        return mock
    return install


def stored(data_dir: Path, day: date) -> an.Analysis:
    """The latest analysis of `day` in the journal."""
    return journal.analyses(journal.connect(data_dir / "journal.db"), day, "main")[-1]


def headers(out: str) -> list[str]:
    return re.findall(r"^day \d+/\d+ \S+$", out, re.M)


def summary(done: int, failed: int = 0) -> str:
    tail = f", {failed} failed" if failed else ""
    return f"{done} analyses, {done} claims kept, {done} rejected, recorded spend ${done * COST:.4f}{tail}"


def test_three_days_ending_on_a_monday_skip_the_weekend(market, capsys):
    mock = market()
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    out = capsys.readouterr().out
    assert headers(out) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13", "day 3/3 2026-11-16"]
    assert list(mock.prompts) == WEEK  # one paid call per session, oldest first
    assert out.rstrip().splitlines()[-1] == summary(3)


def test_three_days_ending_after_thanksgiving_skip_the_holiday(market, capsys):
    """NYSE is closed on Thanksgiving, Thursday 2026-11-26; Friday 2026-11-27 is an early close but a session."""
    mock = market()
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-27"])
    out = capsys.readouterr().out
    assert headers(out) == ["day 1/3 2026-11-24", "day 2/3 2026-11-25", "day 3/3 2026-11-27"]
    assert list(mock.prompts) == [date(2026, 11, 24), date(2026, 11, 25), date(2026, 11, 27)]


@pytest.mark.parametrize("days", ["0", "-2"])
def test_days_below_one_is_one_line_before_anything_is_sent(market, capsys, days):
    mock = market()
    with pytest.raises(SystemExit) as stop:
        main(["analyze", "AAPL", "--days", days, "--session", "2026-11-16"])
    assert stop.value.code == f"--days must be 1 or more, not {days}"
    assert (mock.daily, mock.minutes, mock.prompts) == ([], [], {})
    assert capsys.readouterr().out == ""


@pytest.mark.parametrize("days", ["6000", "4900"])  # the span itself, or only its 300-session history, too early
def test_days_reaching_before_the_calendar_is_one_line(market, capsys, days):
    mock = market()
    with pytest.raises(SystemExit) as stop:
        main(["analyze", "AAPL", "--days", days, "--session", "2026-11-16"])
    assert stop.value.code == f"--days {days} reaches before the first calendar session"
    assert (mock.daily, mock.minutes, mock.prompts) == ([], [], {})
    assert capsys.readouterr().out == ""


def test_days_1_prints_what_no_flag_prints(market, capsys):
    def masked(argv: list[str]) -> str:
        main(argv)
        return re.sub(r"\b(an|run)_[0-9a-f]+", r"\1_ID", capsys.readouterr().out)
    market()
    plain = masked(["analyze", "AAPL", "--session", "2026-11-16"])
    assert plain.startswith("analysis an_ID  AAPL 2026-11-16")
    assert masked(["analyze", "AAPL", "--days", "1", "--session", "2026-11-16"]) == plain


def test_the_daily_bars_of_the_span_are_fetched_once(market):
    mock = market()
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    assert len(mock.daily) == 1  # one request for the span, not one per day
    assert mock.daily[0]["symbols"] == "AAPL,SPY"
    assert mock.daily[0]["start"] == sessions.recent(an.LOOKBACK, WEEK[0])[0].isoformat()
    assert mock.daily[0]["end"] == WEEK[-1].isoformat()
    assert mock.minutes == ["AAPL"] * 3  # the 1-minute bars are per day


def test_each_day_equals_its_standalone_single_day_analysis(market, tmp_path):
    mock = market()
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    spans = {day: stored(tmp_path / "data", day) for day in WEEK}
    for day in WEEK:
        alone = market()
        main(["analyze", "AAPL", "--session", day.isoformat()])
        single = stored(tmp_path / "data", day)
        assert single.analysis_id != spans[day].analysis_id
        assert single.snapshot.model_dump() == spans[day].snapshot.model_dump()  # values and levels
        assert single.input_hash == spans[day].input_hash
        assert alone.prompts[day] == mock.prompts[day]


def test_a_changed_bar_after_a_day_does_not_change_that_day(market, tmp_path, monkeypatch):
    clean = market()
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    before = {day: stored(tmp_path / "data", day) for day in WEEK}
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "poisoned"))
    poisoned = market(poison=WEEK[0])  # every AAPL and SPY bar after day 1 scaled by 1.5
    main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    after = {day: stored(tmp_path / "poisoned", day) for day in WEEK}
    assert after[WEEK[0]].snapshot.model_dump() == before[WEEK[0]].snapshot.model_dump()
    assert after[WEEK[0]].input_hash == before[WEEK[0]].input_hash
    assert poisoned.prompts[WEEK[0]] == clean.prompts[WEEK[0]]
    assert after[WEEK[2]].snapshot.values["close"] != before[WEEK[2]].snapshot.values["close"]  # the poison is real


@pytest.mark.parametrize(("cause", "options"), [
    ("no sip daily bar for AAPL on 2026-11-13", {"missing": {("AAPL", WEEK[1])}}),
    ("model call failed:", {"status": {WEEK[1]: 400}}),
])
def test_a_failed_day_is_reported_and_the_next_day_still_runs(market, capsys, cause, options):
    mock = market(**options)
    with pytest.raises(SystemExit) as stop:
        main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    assert stop.value.code == 1
    lines = capsys.readouterr().out.rstrip().splitlines()
    failed = lines.index("day 2/3 2026-11-13") + 1
    assert lines[failed].startswith(f"failed 2026-11-13: {cause}")
    assert lines[failed + 1] == "day 3/3 2026-11-16" and lines[failed + 2].startswith("analysis an")
    assert WEEK[2] in mock.prompts
    assert lines[-1] == summary(2, failed=1)


def test_a_refused_key_stops_the_loop_after_the_summary(market, capsys, tmp_path):
    mock = market(status={WEEK[1]: 401})
    with pytest.raises(SystemExit) as stop:
        main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    path = tmp_path / "tr.env"
    assert stop.value.code == f"OpenRouter rejected OPENROUTER_API_KEY (401 Unauthorized). Check the key in {path}."
    out = capsys.readouterr().out
    assert headers(out) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13"]
    assert list(mock.prompts) == WEEK[:2]  # day 3 is never sent
    assert out.rstrip().splitlines()[-1] == summary(1, failed=1)


def test_a_failed_days_line_masks_a_configured_key(market, capsys, monkeypatch):
    """An error whose text carries a key (here the Alpaca secret from the env file) is printed with the key masked."""
    market()
    context_at = an.context_at

    def leaky(conn, http, edgar, ticker, day, *rest):
        if day == WEEK[1]:
            raise RuntimeError("upstream said: bad secret placeholder-secret\nsecond line")
        return context_at(conn, http, edgar, ticker, day, *rest)
    monkeypatch.setattr(an, "context_at", leaky)
    with pytest.raises(SystemExit):
        main(["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    out = capsys.readouterr().out
    assert "failed 2026-11-13: upstream said: bad secret [REDACTED:alpaca_secret]\n" in out
    assert "placeholder-secret" not in out and "second line" not in out


# ---------- the real `tr`, through the mock market ----------

HOOK = '''\
"""Test-only (tests/test_analyze_days.py): the mock market answers every httpx request. No network, no model call."""
from test_analyze_days import Market

for owner, name, value in Market().patches():
    setattr(owner, name, value)
'''


def real_tr(tmp_path: Path, argv: list[str]) -> subprocess.CompletedProcess:
    """`tr argv` as a shell runs it, with `sitecustomize` installing the mock market."""
    hook = tmp_path / "hook"
    hook.mkdir(exist_ok=True)
    (hook / "sitecustomize.py").write_text(HOOK)
    (tmp_path / "tr.env").write_text("".join(f"{line}\n" for line in KEYS))
    env = {name: value for name, value in os.environ.items() if not name.startswith(("TR_", "PYTHON"))}
    env |= {"TR_ENV_FILE": str(tmp_path / "tr.env"), "TR_DATA_DIR": str(tmp_path / "data"),
            "TR_LEDGER": str(tmp_path / "l.jsonl"), "TR_SEC_USER_AGENT": "tests placeholder@example.com",
            "PYTHONPATH": os.pathsep.join([str(hook), str(Path(__file__).parent)])}
    return subprocess.run([Path(sys.executable).with_name("tr"), *argv], env=env, capture_output=True, text=True,
                          timeout=120)


def test_the_real_tr_analyzes_three_days(tmp_path):
    done = real_tr(tmp_path, ["analyze", "AAPL", "--days", "3", "--session", "2026-11-16"])
    assert done.returncode == 0, done.stderr
    assert headers(done.stdout) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13", "day 3/3 2026-11-16"]
    assert done.stdout.rstrip().splitlines()[-1] == summary(3)
    assert len(list((tmp_path / "data" / "runs").glob("*.jsonl"))) == 3  # one run file per day
