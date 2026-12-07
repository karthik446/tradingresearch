"""Keyless bars from Yahoo Finance: which source a config picks, the chart JSON as a bar frame, the source on every
stored row and SourceRef, one line per failure from the real `tr`, and key holders' Alpaca bars unchanged. Replies
are the recorded chart JSON in fixtures/yahoo (or built from it); only the `live` test touches the network."""

import json
import os
import sqlite3
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import httpx
import pandas as pd
import pytest

from tradingresearch import alpaca, analyze as an, config, indicators, journal, sessions, yahoo
from tradingresearch.cli import main
from tradingresearch.commands import analyze as analyze_command
from tradingresearch.commands.common import source_token

FIXTURES = Path(__file__).parent / "fixtures" / "yahoo"
DAILY = json.loads((FIXTURES / "AAPL_1d.json").read_text())
MINUTE = json.loads((FIXTURES / "AAPL_1m.json").read_text())
UNKNOWN = json.loads((FIXTURES / "ZZZZ_404.json").read_text())
KEYS = ("APCA_API_KEY_ID=placeholder-id", "APCA_API_SECRET_KEY=placeholder-secret")
END = date(2026, 11, 16)
BODY = "reply-body-never-shown"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Write the env file `tr` reads (nothing in it by default: no Alpaca keys); the data dir is a tmp one."""
    path = tmp_path / "tr.env"
    path.write_text("")
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_ENV_FILE", str(path))

    def write(*lines: str) -> Path:
        path.write_text("".join(f"{line}\n" for line in lines))
        return path
    return write


def wire(monkeypatch, handler) -> list[httpx.Request]:
    """Every httpx client answers from `handler`; the requests sent are collected."""
    sent: list[httpx.Request] = []
    original = httpx.Client.__init__

    def answer(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return handler(request)

    def init(self, *args, **kwargs):
        original(self, *args, **(kwargs | {"transport": httpx.MockTransport(answer)}))

    monkeypatch.setattr(httpx.Client, "__init__", init)
    return sent


def recorded(request: httpx.Request) -> httpx.Response:
    """The recorded AAPL daily chart; any other ticker is Yahoo's 404."""
    if request.url.path.endswith("/AAPL"):
        return httpx.Response(200, json=DAILY)
    return httpx.Response(404, json=UNKNOWN)


def mock(handler) -> httpx.Client:
    return httpx.Client(headers=yahoo.HEADERS, transport=httpx.MockTransport(handler))


def stored(data: Path, ticker: str) -> list[tuple]:
    conn = sqlite3.connect(data / "journal.db")
    return conn.execute("SELECT session, o, h, l, c, v, n, vw, feed, adjustment FROM bars_daily WHERE ticker = ? "
                        "ORDER BY session", (ticker,)).fetchall()


# ---------- which source a config picks ----------

@pytest.mark.parametrize(("lines", "source"), [
    ((*KEYS, "TR_BARS_SOURCE=yahoo"), "yahoo"),
    (("TR_BARS_SOURCE=alpaca",), "alpaca"),  # explicit: kept, and the fetch names the missing key
    (KEYS, "alpaca"),  # unset, both keys: today's source, nothing moves
    ((*KEYS, "TR_BARS_SOURCE="), "alpaca"),  # empty is unset
    ((), "yahoo"),  # unset, no keys
    (("TR_BARS_SOURCE=",), "yahoo"),
    ((KEYS[0],), "yahoo"),  # one key is not a key pair
    ((KEYS[1],), "yahoo"),
])
def test_the_bars_source_is_tr_bars_source_else_alpaca_with_both_keys_else_yahoo(env, lines, source):
    env(*lines)
    assert config.settings().feed == {"yahoo": "yahoo", "alpaca": "sip"}[source]  # Alpaca's default feed is sip


def test_the_shell_value_wins_over_the_file_and_tr_feed_stays_alpacas(env, monkeypatch):
    env(*KEYS, "TR_FEED=iex")
    assert config.settings().feed == "iex"
    monkeypatch.setenv("TR_BARS_SOURCE", "yahoo")
    assert config.settings().feed == "yahoo"  # TR_FEED picks an Alpaca feed; it never overrides Yahoo


def test_a_bad_value_is_one_line_naming_both_values(env):
    env(*KEYS, "TR_BARS_SOURCE=polygon")
    with pytest.raises(SystemExit) as bad:
        config.settings()
    assert str(bad.value.code) == "TR_BARS_SOURCE must be alpaca or yahoo, not 'polygon'"


@pytest.mark.parametrize("value", ["yahoo", "polygon"])
def test_tr_feed_is_sip_or_iex_only_in_one_line(env, value):
    env(*KEYS, f"TR_FEED={value}")
    with pytest.raises(SystemExit) as bad:
        config.settings()
    assert str(bad.value.code) == f"TR_FEED must be sip or iex, not '{value}'"


@pytest.mark.parametrize(("lines", "refused"), [
    ((*KEYS, "TR_FEED=yahoo"), True),
    ((*KEYS, "TR_BARS_SOURCE=alpaca", "TR_FEED=yahoo"), True),  # TR_FEED never overrides an explicit choice
    (("TR_FEED=yahoo",), True),
    ((*KEYS, "TR_BARS_SOURCE=yahoo"), False),
    ((*KEYS, "TR_BARS_SOURCE=yahoo", "TR_FEED=iex"), False),
    ((), False),
])
def test_no_request_to_yahoo_carries_an_alpaca_key(env, monkeypatch, lines, refused):
    env(*lines)
    sent = wire(monkeypatch, recorded)
    command = ["bars", "AAPL", "--session", END.isoformat(), "--sessions", "5"]
    if refused:
        with pytest.raises(SystemExit) as stop:
            main(command)
        assert (str(stop.value.code), sent) == ("TR_FEED must be sip or iex, not 'yahoo'", [])
        return
    main(command)
    assert {r.url.host for r in sent} == {"query1.finance.yahoo.com"}
    assert [name for r in sent for name in r.headers if name.lower().startswith("apca-")] == []


def test_explicit_alpaca_without_keys_names_the_key_and_the_keyless_choice(env, monkeypatch, capsys):
    path = env("TR_BARS_SOURCE=alpaca")
    sent = wire(monkeypatch, recorded)
    with pytest.raises(SystemExit) as stop:
        main(["bars", "AAPL", "--session", END.isoformat(), "--sessions", "5"])
    assert str(stop.value.code) == (
        f"APCA_API_KEY_ID is not set: add it to {path} (cp .env.example .env; see the README, Reader setup); or set "
        "TR_BARS_SOURCE=yahoo (or leave it empty) for keyless bars from Yahoo Finance")
    assert sent == []


def test_alpaca_only_commands_refuse_under_yahoo_with_one_line(env, monkeypatch):
    path = env()
    sent = wire(monkeypatch, recorded)
    with pytest.raises(SystemExit) as stop:
        main(["news", "AAPL"])
    assert str(stop.value.code) == (
        "this command needs Alpaca market data (news, corporate actions or 1-minute history), which Yahoo Finance "
        f"does not serve: add APCA_API_KEY_ID and APCA_API_SECRET_KEY to {path} and leave TR_BARS_SOURCE empty (or "
        "set it to alpaca)")
    assert sent == []


# ---------- the chart JSON as a bar frame ----------

def test_daily_bars_map_the_chart_to_alpacas_frame_shape(capsys):
    frame = yahoo.daily_bars(mock(recorded), ["AAPL"], date(2026, 11, 10), END)
    assert list(frame.columns) == ["ticker", "session", *alpaca.BAR_COLUMNS]  # alpaca.daily_bars' shape
    assert list(frame["session"]) == [date(2026, 11, d) for d in (10, 11, 13, 16)]  # the null 11-12 row skipped
    assert list(frame["c"]) == [227.8, 228.65, 230.3, 231.4]  # quote close (split-adjusted), not adjclose
    assert frame["v"].dtype == "int64" and list(frame["v"]) == [41234500, 38877100, 45120900, 39985200]
    assert frame["n"].isna().all() and frame["vw"].isna().all()  # Yahoo has no trade count or VWAP
    assert capsys.readouterr().err == ("Yahoo Finance: skipped 1 AAPL daily row(s) with no prices (a session still "
                                       "trading, or a gap at Yahoo)\n")


def test_a_session_still_trading_is_dropped():
    trading = datetime(2026, 11, 16, 18, 0, tzinfo=UTC)  # 13:00 in New York: the 16th has not closed
    frame = yahoo.daily_bars(mock(recorded), ["AAPL"], date(2026, 11, 10), END, now=trading)
    assert list(frame["session"]) == [date(2026, 11, d) for d in (10, 11, 13)]
    with pytest.raises(yahoo.YahooError) as only_today:
        yahoo.daily_bars(mock(recorded), ["AAPL"], END, END, now=trading)
    assert str(only_today.value) == ("Yahoo Finance: no finished daily bars for AAPL in 2026-11-16..2026-11-16 "
                                     "(2026-11-16 has not closed yet; a bar is kept from 15 minutes after the close)")


def test_tr_bars_never_stores_an_unfinished_session(env, monkeypatch, tmp_path, capsys):
    env()
    wire(monkeypatch, recorded)
    real = sessions.last_completed
    monkeypatch.setattr(sessions, "last_completed", lambda now=None: real(datetime(2026, 11, 16, 18, 0, tzinfo=UTC)))
    main(["bars", "AAPL", "--session", END.isoformat(), "--sessions", "5"])
    assert [row[0] for row in stored(tmp_path / "data", "AAPL")] == ["2026-11-10", "2026-11-11", "2026-11-13"]
    assert capsys.readouterr().err.splitlines()[-1] == (
        "Yahoo Finance: dropped the AAPL bar for 2026-11-16, a session not finished yet (a bar is kept from 15 minutes "
        "after the close)")


def test_the_session_is_the_new_york_date_not_the_utc_date():
    late = {"chart": {"result": [{"meta": {"exchangeTimezoneName": "America/New_York"},
                                  "timestamp": [int(datetime(2026, 11, 17, 1, 0, tzinfo=UTC).timestamp())],
                                  "indicators": {"quote": [{"open": [1.0], "high": [2.0], "low": [0.5], "close": [1.5],
                                                            "volume": [10]}]}}], "error": None}}
    frame = yahoo.daily_bars(mock(lambda request: httpx.Response(200, json=late)), ["AAPL"], END, END)
    assert list(frame["session"]) == [END]  # 20:00 in New York on the 16th


def test_the_request_carries_the_user_agent_the_range_and_yahoos_share_class_spelling():
    sent: list[httpx.Request] = []

    def answer(request):
        sent.append(request)
        return recorded(request) if "AAPL" in request.url.path else httpx.Response(200, json=DAILY)

    yahoo.daily_bars(mock(answer), ["AAPL", "BRK.B"], date(2026, 11, 10), END)
    assert [r.url.path for r in sent] == ["/v8/finance/chart/AAPL", "/v8/finance/chart/BRK-B"]  # one per ticker
    assert {r.headers["User-Agent"] for r in sent} == {"Mozilla/5.0"}
    params = sent[0].url.params
    assert params["interval"] == "1d"
    assert datetime.fromtimestamp(int(params["period1"]), sessions.NY) == datetime(2026, 11, 10, tzinfo=sessions.NY)
    assert datetime.fromtimestamp(int(params["period2"]), sessions.NY) == datetime(2026, 11, 17, tzinfo=sessions.NY)


def test_minute_bars_keep_the_regular_session_and_cache_under_a_yahoo_folder(tmp_path):
    day = date(2026, 12, 4)
    frame = yahoo.minute_bars(mock(lambda request: httpx.Response(200, json=MINUTE)), tmp_path, "AAPL", day,
                              now=datetime(2026, 12, 6, tzinfo=UTC))
    open_utc, _ = sessions.open_close(day)
    assert list(frame["t"]) == [open_utc, open_utc + timedelta(minutes=1)]  # pre-open, null and close bars dropped
    assert (tmp_path / "yahoo" / "AAPL" / "2026-12-04.csv").exists()
    again = yahoo.minute_bars(mock(lambda request: pytest.fail("refetched a cached day")), tmp_path, "AAPL", day)
    typical = ((235.6 + 235.0 + 235.5) / 3 * 812300 + (235.5 + 235.2 + 235.3) / 3 * 254100) / (812300 + 254100)
    assert indicators.vwap_session(frame) == pytest.approx(typical)
    assert indicators.vwap_session(again) == pytest.approx(typical)


def test_an_old_session_has_no_minutes_and_says_so(tmp_path, capsys):
    day = date(2026, 10, 1)
    found = yahoo.minute_bars(mock(lambda request: pytest.fail("asked Yahoo for a day it does not keep")), tmp_path,
                              "AAPL", day, now=datetime(2026, 12, 6, tzinfo=UTC))
    assert found is None and not (tmp_path / "yahoo").exists()
    assert capsys.readouterr().err == ("Yahoo Finance: 1-minute data is unavailable from Yahoo for AAPL on 2026-10-01 "
                                       "(it keeps about the last 30 days); vwap_session is left out\n")
    bars = pd.DataFrame({"c": [1.0, 2.0], "h": [1.0, 2.0], "l": [1.0, 2.0], "o": [1.0, 2.0], "v": [1, 2]})
    assert "vwap_session" not in indicators.snapshot_values(bars, found)


def test_minutes_of_a_session_still_trading_are_never_cached(tmp_path, capsys):
    day = date(2026, 12, 4)
    found = yahoo.minute_bars(mock(lambda request: pytest.fail("asked Yahoo for an unfinished day")), tmp_path,
                              "AAPL", day, now=datetime(2026, 12, 4, 18, 0, tzinfo=UTC))
    assert found is None and not (tmp_path / "yahoo").exists()
    assert capsys.readouterr().err == ("Yahoo Finance: AAPL 1-minute bars for 2026-12-04 are not kept, a session not "
                                       "finished yet; vwap_session is left out\n")


# ---------- the source on the stored row, the SourceRef and the header lines ----------

def test_tr_bars_stores_yahoo_rows_with_null_n_and_vw_and_says_the_source(env, monkeypatch, tmp_path, capsys):
    env()
    sent = wire(monkeypatch, recorded)
    main(["bars", "AAPL", "--session", END.isoformat(), "--sessions", "5"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "AAPL: 4 daily bars 2026-11-10..2026-11-16 feed=yahoo  source yahoo"
    assert {r.url.host for r in sent} == {"query1.finance.yahoo.com"}
    rows = stored(tmp_path / "data", "AAPL")
    assert rows[0] == ("2026-11-10", 226.1, 228.4, 225.6, 227.8, 41234500, None, None, "yahoo", "split")
    assert {r[8] for r in rows} == {"yahoo"} and all(isinstance(r[5], int) for r in rows)
    conn = journal.connect(tmp_path / "data" / "journal.db")
    loaded = alpaca.load_daily(conn, "AAPL", END, feed="yahoo")
    assert len(loaded) == 4 and alpaca.load_daily(conn, "AAPL", END, feed="sip").empty  # never read as Alpaca's
    ref = yahoo.bars_source(loaded, ticker="AAPL")
    assert (ref.feed, ref.kind, ref.licence_note) == ("yahoo", "bars_daily", yahoo.LICENCE)
    url = httpx.URL(ref.uri)
    assert (url.host, url.path, url.params["interval"]) == ("query1.finance.yahoo.com", "/v8/finance/chart/AAPL", "1d")


def synthetic(request: httpx.Request) -> httpx.Response:
    """A chart for any ticker and range: one bar per NYSE session (or per regular-session minute, at most 3)."""
    params = request.url.params
    first = datetime.fromtimestamp(int(params["period1"]), sessions.NY).date()
    last = (datetime.fromtimestamp(int(params["period2"]), sessions.NY) - timedelta(seconds=1)).date()
    if params["interval"] == "1m":
        open_utc, _ = sessions.open_close(first)
        stamps = [open_utc + timedelta(minutes=i) for i in range(3)]
    else:
        stamps = [sessions.open_close(day)[0] for day in sessions.between(first, last)]
    close = [100.0 + i * 0.25 + (i % 5) for i in range(len(stamps))]
    quote = {"open": [c - 0.5 for c in close], "high": [c + 1.0 for c in close], "low": [c - 1.0 for c in close],
             "close": close, "volume": [1_000_000 + 1000 * i for i in range(len(stamps))]}
    return httpx.Response(200, json={"chart": {"result": [{
        "meta": {"exchangeTimezoneName": "America/New_York"}, "timestamp": [int(t.timestamp()) for t in stamps],
        "indicators": {"quote": [quote]}}], "error": None}})


def test_gather_under_yahoo_records_the_source_everywhere(env, monkeypatch, tmp_path):
    env()
    monkeypatch.setattr(an, "edgar_rows", lambda edgar, ticker, session: ([], []))
    day = sessions.last_completed()
    cfg = config.settings()
    cfg.data_dir.mkdir(parents=True)
    wire(monkeypatch, synthetic)
    with yahoo.client() as http:
        ctx = an.gather(journal.connect(cfg.db_path), http, None, "AAPL", day, cfg.data_dir, cfg.feed)
    ref = ctx.sources[0]
    assert (ref.feed, ref.licence_note, ctx.snapshot.bars_source_id) == ("yahoo", yahoo.LICENCE, ref.source_id)
    assert ref.uri.startswith("https://query1.finance.yahoo.com/v8/finance/chart/AAPL?period1=")
    assert "vwap_session" in ctx.snapshot.values  # a recent session: its minutes come from Yahoo too
    assert {r[8] for r in stored(cfg.data_dir, "AAPL") + stored(cfg.data_dir, "SPY")} == {"yahoo"}
    assert (cfg.data_dir / "bars_1m" / "yahoo" / "AAPL" / f"{day}.csv").exists()


def test_tr_snapshot_under_yahoo_names_the_source_on_stderr_and_keeps_stdout_json(env, monkeypatch, capsys):
    env()
    monkeypatch.setenv("TR_SEC_USER_AGENT", "tests placeholder@example.com")
    monkeypatch.setattr(an, "edgar_rows", lambda edgar, ticker, session: ([], []))
    wire(monkeypatch, synthetic)
    day = sessions.last_completed()
    main(["snapshot", "AAPL", "--session", day.isoformat()])
    captured = capsys.readouterr()
    assert captured.err.splitlines()[-1] == f"snapshot AAPL {day}  source yahoo"
    assert json.loads(captured.out)["ticker"] == "AAPL"  # stdout parses whole, as `tr snapshot T | jq` needs


def test_tr_analyze_names_the_source_on_its_first_line_under_yahoo_only(monkeypatch, capsys):
    analysis = SimpleNamespace(analysis_id="an_1", ticker="AAPL", session=END, arm="main", prompt_version="analyze-3",
                               model="m", provider_route="r", terms_class="t", context_tokens=1, input_hash="sha256:0",
                               claims=[])
    monkeypatch.setattr(analyze_command.providers, "check_models", lambda cfg, role, models: None)
    monkeypatch.setattr(analyze_command.providers, "make_provider", lambda *a, **k: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(analyze_command.providers, "prices", lambda cfg, role, models: {})
    monkeypatch.setattr(analyze_command, "context_for", lambda args, cfg: (None, None))
    monkeypatch.setattr(an, "analyze", lambda *a, **k: SimpleNamespace(analysis=analysis, spent_usd=0.0, run_path="x",
                                                                        rejected=[]))
    args = SimpleNamespace(arm="main", teacher=None, model=an.DEFAULT_MODEL, prompt=None, max_usd=0.25)
    for feed, token in (("yahoo", "  source yahoo"), ("sip", ""), ("iex", "")):
        analyze_command.cmd_analyze(args, SimpleNamespace(feed=feed, data_dir=Path("."), provider="openrouter"))
        first = capsys.readouterr().out.splitlines()[0]
        assert first.endswith(f"terms=t{token}") and source_token(SimpleNamespace(feed=feed)) == token


# ---------- key holders: Alpaca bars, unchanged ----------

def alpaca_page(request: httpx.Request) -> httpx.Response:
    params = request.url.params
    days = sessions.between(date.fromisoformat(params["start"]), date.fromisoformat(params["end"]))
    bars = [{"t": datetime.combine(d, datetime.min.time(), sessions.NY).astimezone(UTC).isoformat()
             .replace("+00:00", "Z"), "o": 10.0 + i, "h": 11.0 + i, "l": 9.0 + i, "c": 10.5 + i, "v": 1000 + i,
             "n": 10 + i, "vw": 10.25 + i} for i, d in enumerate(days)]
    return httpx.Response(200, json={"bars": {params["symbols"]: bars}, "next_page_token": None})


@pytest.mark.parametrize(("lines", "feed"), [(KEYS, "sip"), ((*KEYS, "TR_FEED=iex"), "iex"),
                                             ((*KEYS, "TR_BARS_SOURCE=alpaca"), "sip")])
def test_key_holders_still_fetch_from_alpaca_and_store_the_same_rows(env, monkeypatch, tmp_path, capsys, lines, feed):
    env(*lines)
    sent = wire(monkeypatch, alpaca_page)
    main(["bars", "AAPL", "--session", END.isoformat(), "--sessions", "5"])
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"AAPL: 5 daily bars 2026-11-10..2026-11-16 feed={feed}"  # no source token: as before
    assert [(r.url.host, r.url.path, r.url.params["feed"]) for r in sent] == [
        ("data.alpaca.markets", "/v2/stocks/bars", feed)]
    assert sent[0].headers["APCA-API-KEY-ID"] == "placeholder-id"  # Alpaca's client, with the keys
    rows = stored(tmp_path / "data", "AAPL")
    assert rows == [(d.isoformat(), 10.0 + i, 11.0 + i, 9.0 + i, 10.5 + i, 1000 + i, 10 + i, 10.25 + i, feed, "split")
                    for i, d in enumerate(sessions.between(date(2026, 11, 10), END))]


# ---------- one line per failure, from the real `tr` ----------

HOOK = '''\
import json, os, time

import httpx

time.sleep = lambda seconds: None  # before the retry policy binds it: retries without waiting


def answer(request):
    with open(os.environ["HOOK_LOG"], "a") as log:
        log.write(request.headers.get("User-Agent", "") + "\\n")
    mode, body = os.environ["HOOK_MODE"], os.environ["HOOK_BODY"]
    if mode == "connect":
        raise httpx.ConnectError("connection refused " + body, request=request)
    if mode in ("429", "500", "503"):
        return httpx.Response(int(mode), headers={"Retry-After": "0"}, text=body)
    if mode == "404":
        return httpx.Response(404, json={"chart": {"result": None, "error": {"code": "Not Found", "description": body}}})
    if mode == "badjson":
        return httpx.Response(200, text="<html>" + body + "</html>")
    if mode == "empty":
        return httpx.Response(200, json={"chart": {"result": [], "error": None}})
    nulls = {"open": [None, None], "high": [None, None], "low": [None, None], "close": [None, None],
             "volume": [None, None]}
    return httpx.Response(200, json={"chart": {"result": [{"meta": {}, "timestamp": [1794321000, 1794407400],
                                                           "indicators": {"quote": [nulls]}}], "error": None}})


original = httpx.Client.__init__


def init(self, *args, **kwargs):
    original(self, *args, **(kwargs | {"transport": httpx.MockTransport(answer)}))


httpx.Client.__init__ = init
'''


def real_tr(tmp_path: Path, mode: str, argv: list[str]) -> subprocess.CompletedProcess:
    """`tr argv` as a shell runs it, no Alpaca keys, with `sitecustomize` putting the mock transport under httpx."""
    hook = tmp_path / "hook"
    hook.mkdir(exist_ok=True)
    (hook / "sitecustomize.py").write_text(HOOK)
    (tmp_path / "tr.env").write_text("")
    env = {name: value for name, value in os.environ.items() if not name.startswith(("TR_", "PYTHON", "APCA"))}
    env |= {"TR_ENV_FILE": str(tmp_path / "tr.env"), "TR_DATA_DIR": str(tmp_path / "data"),
            "TR_LEDGER": str(tmp_path / "l.jsonl"), "PYTHONPATH": str(hook), "HOOK_MODE": mode, "HOOK_BODY": BODY,
            "HOOK_LOG": str(tmp_path / "requests.log")}
    return subprocess.run([Path(sys.executable).with_name("tr"), *argv], env=env, capture_output=True, text=True,
                          timeout=120)


START = sessions.recent(5, END)[0]


@pytest.mark.parametrize(("mode", "line", "tries"), [
    ("429", "Yahoo Finance: rate limited (429) for ZZZZ, gave up after 4 tries", 4),
    ("503", "Yahoo Finance: server error (503) for ZZZZ, gave up after 4 tries", 4),
    ("404", f"Yahoo Finance: no daily bars for ZZZZ (unknown ticker or no data in {START}..{END})", 1),
    ("empty", f"Yahoo Finance: no daily bars for ZZZZ (unknown ticker or no data in {START}..{END})", 1),
    ("nulls", f"Yahoo Finance: no daily bars for ZZZZ (unknown ticker or no data in {START}..{END})", 1),
    ("connect", "Yahoo Finance: could not reach Yahoo for ZZZZ (ConnectError, gave up after 4 tries)", 4),
    ("badjson", "Yahoo Finance: unreadable reply for ZZZZ (not the chart JSON)", 1),
])
def test_each_yahoo_failure_is_one_line_and_exit_1(tmp_path, mode, line, tries):
    done = real_tr(tmp_path, mode, ["bars", "ZZZZ", "--session", END.isoformat(), "--sessions", "5"])
    assert done.returncode == 1
    assert done.stderr == line + "\n"
    assert done.stdout == ""
    for text in (done.stdout, done.stderr):
        assert "Traceback" not in text and BODY not in text and "placeholder" not in text
    assert (tmp_path / "requests.log").read_text().splitlines() == ["Mozilla/5.0"] * tries


# ---------- the real endpoint ----------

@pytest.mark.live
def test_live_yahoo_daily_and_minute_bars(tmp_path):
    end = sessions.last_completed()
    with yahoo.client() as http:
        frame = yahoo.daily_bars(http, ["AAPL", "SPY"], sessions.recent(5, end)[0], end)
        minutes = yahoo.minute_bars(http, tmp_path, "AAPL", end)
    assert set(frame["ticker"]) == {"AAPL", "SPY"} and end in set(frame["session"])
    assert frame["v"].dtype == "int64" and (frame["v"] > 0).all() and frame["n"].isna().all()
    assert (frame["l"] <= frame[["o", "c"]].min(axis=1)).all() and (frame["h"] >= frame[["o", "c"]].max(axis=1)).all()
    open_utc, close_utc = sessions.open_close(end)
    assert minutes is not None and minutes["t"].min() >= open_utc and minutes["t"].max() < close_utc
    assert len(minutes) > 300  # 390 regular-session minutes, a few without a trade
