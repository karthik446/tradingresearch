"""Which source serves the bars, Yahoo's chart JSON to the bars frame, the source recorded with every bar, Yahoo's
failures as one line, and Alpaca unchanged for key holders. Recorded fixtures and mocked HTTP; only the test marked
live touches the network."""

import json
import os
import re
import sqlite3
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import httpx
import pandas as pd
import pytest

from tradingresearch import alpaca, cli, indicators, journal, sessions, yahoo
from tradingresearch.config import alpaca_keys, settings

FIXTURES = Path(__file__).parent / "fixtures"
DAILY = json.loads((FIXTURES / "yahoo_aapl_1d.json").read_text())  # AAPL 2026-11-30..2026-12-04, recorded
MINUTE = json.loads((FIXTURES / "yahoo_aapl_1m.json").read_text())  # AAPL 2026-12-04: 3 opening bars, 2 at the close
KEY_ID, SECRET = "PKFAKE0000", "fake-secret-0000"
WEEK = (date(2026, 11, 30), date(2026, 12, 4))


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Write the tmp env file with the given lines and point tr at it; returns its path."""
    path = tmp_path / "test.env"
    monkeypatch.setenv("TR_ENV_FILE", str(path))
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    for name in ("TR_PROVIDER", "TR_BARS_SOURCE", "TR_FEED"):
        monkeypatch.delenv(name, raising=False)

    def write(*lines: str):
        path.write_text("".join(f"{line}\n" for line in lines))
        return path
    return write


def mock(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def replying(body: dict, status: int = 200):
    return mock(lambda request: httpx.Response(status, json=body))


def with_quote(**changes) -> dict:
    body = json.loads(json.dumps(DAILY))
    body["chart"]["result"][0]["indicators"]["quote"][0].update(changes)
    return body


# ---------- which source ----------

@pytest.mark.parametrize("lines, source", [
    ((), "yahoo"),
    (("TR_BARS_SOURCE=",), "yahoo"),
    ((f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}"), "alpaca"),
    ((f"APCA_API_KEY_ID={KEY_ID}",), "yahoo"),
    ((f"APCA_API_SECRET_KEY={SECRET}",), "yahoo"),
    ((f"APCA_API_KEY_ID={KEY_ID}", "APCA_API_SECRET_KEY="), "yahoo"),
    ((f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_BARS_SOURCE=yahoo"), "yahoo"),
    ((f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_BARS_SOURCE="), "alpaca"),
    (("TR_BARS_SOURCE=alpaca",), "alpaca"),
])
def test_the_bars_source_follows_tr_bars_source_else_both_alpaca_keys(env, lines, source):
    env(*lines)
    cfg = settings()
    assert cfg.bars_source == source
    assert cfg.feed == ("sip" if source == "alpaca" else "yahoo")


def test_tr_bars_source_in_the_shell_wins_over_the_file(env, monkeypatch):
    env(f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}")
    monkeypatch.setenv("TR_BARS_SOURCE", "yahoo")
    assert settings().bars_source == "yahoo"


def test_a_bad_tr_bars_source_names_the_two_values(env):
    env("TR_BARS_SOURCE=google")
    with pytest.raises(SystemExit, match=r"^TR_BARS_SOURCE must be alpaca or yahoo, not 'google'$"):
        settings()


@pytest.mark.parametrize("lines, missing", [
    (("TR_BARS_SOURCE=alpaca",), "APCA_API_KEY_ID"),
    (("TR_BARS_SOURCE=alpaca", f"APCA_API_KEY_ID={KEY_ID}"), "APCA_API_SECRET_KEY"),
])
def test_alpaca_chosen_without_its_keys_names_the_key_and_the_keyless_choice(env, lines, missing):
    path = env(*lines)
    with pytest.raises(SystemExit) as stop:
        alpaca_keys(settings())
    assert stop.value.code == (f"{missing} is not set: add it to {path}, or set TR_BARS_SOURCE=yahoo for bars with no "
                               "key (see the README, Prerequisites)")


# ---------- Yahoo's JSON to the bars frame ----------

def test_daily_bars_map_the_recorded_reply():
    frame = yahoo.daily_bars(replying(DAILY), ["AAPL"], *WEEK)
    quote = DAILY["chart"]["result"][0]["indicators"]["quote"][0]
    assert list(frame.columns) == ["ticker", "session", *alpaca.BAR_COLUMNS]
    assert list(frame["session"]) == [date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2), date(2026, 12, 3),
                                      date(2026, 12, 4)]
    assert list(frame["c"]) == quote["close"]  # the split-adjusted close, not adjclose
    assert list(frame["o"]) == quote["open"] and list(frame["v"]) == quote["volume"]
    assert frame["v"].dtype == "int64"
    assert frame["n"].isna().all() and frame["vw"].isna().all()


def test_the_session_is_the_new_york_date_not_the_utc_date():
    body = json.loads(json.dumps(DAILY))
    body["chart"]["result"][0]["timestamp"][-1] = 1796443200  # 2026-12-05 04:00 UTC = 2026-12-04 23:00 New York
    frame = yahoo.daily_bars(replying(body), ["AAPL"], *WEEK)
    assert frame["session"].iloc[-1] == date(2026, 12, 4)


def test_a_row_with_no_prices_is_skipped_and_said(capsys):
    body = with_quote(close=[354.0, 351.19, None, 346.85, 345.87])
    frame = yahoo.daily_bars(replying(body), ["AAPL"], *WEEK)
    assert date(2026, 12, 2) not in set(frame["session"]) and len(frame) == 4
    assert capsys.readouterr().err == ("Yahoo Finance: skipped 1 AAPL daily row(s) with no prices (a session still "
                                       "trading, or a gap at Yahoo)\n")


def test_each_ticker_is_one_request():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=DAILY)
    frame = yahoo.daily_bars(mock(handler), ["AAPL", "SPY"], *WEEK)
    assert [r.url.path.rsplit("/", 1)[-1] for r in seen] == ["AAPL", "SPY"]
    assert dict(frame["ticker"].value_counts()) == {"AAPL": 5, "SPY": 5}
    assert yahoo.client().headers["User-Agent"] == "Mozilla/5.0"  # Yahoo answers 429 without one


def test_a_share_class_ticker_is_requested_with_a_dash_and_stored_as_given():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        return httpx.Response(200, json=DAILY)
    frame = yahoo.daily_bars(mock(handler), ["BRK.B"], *WEEK)
    assert seen == ["/v8/finance/chart/BRK-B"] and set(frame["ticker"]) == {"BRK.B"}
    assert "/chart/BRK-B?" in yahoo.bars_source(frame.assign(session=pd.to_datetime(frame["session"])),
                                                ticker="BRK.B").uri


def test_an_unfinished_session_is_left_out_and_said(monkeypatch, capsys):
    monkeypatch.setattr(sessions, "last_completed", lambda now=None: date(2026, 12, 3))
    frame = yahoo.daily_bars(replying(DAILY), ["AAPL"], *WEEK)
    assert len(frame) == 4 and frame["session"].max() == date(2026, 12, 3)
    assert capsys.readouterr().err == ("Yahoo Finance: left out the AAPL bar for 2026-12-04: the session is not "
                                       "finished, so the bar is not final\n")
    with pytest.raises(yahoo.YahooError, match=re.escape(
            "Yahoo Finance: no finished daily bars for AAPL in 2026-12-04..2026-12-04 (the last finished session "
            "is 2026-12-03)")):
        yahoo.daily_bars(replying(DAILY), ["AAPL"], date(2026, 12, 4), date(2026, 12, 4))


# ---------- retries ----------

@pytest.mark.parametrize("retry_after, attempt, wait", [
    ("7", 0, 7.0),
    ("86400", 0, yahoo.WAIT_CAP),
    ("-5", 0, 0.0),
    ("Wed, 21 Oct 2015 07:28:00 GMT", 0, 0.0),  # a date already past
    ("soon", 1, 2.0),  # unreadable: the backoff
    ("nan", 3, 8.0),
    (None, 2, 4.0),
])
def test_retry_after_is_seconds_or_a_date_capped_else_the_backoff(retry_after, attempt, wait):
    assert yahoo.retry_wait(retry_after, attempt) == wait


def test_retry_after_as_a_future_date_waits_until_then():
    soon = format_datetime(datetime.now(UTC) + timedelta(seconds=10), usegmt=True)
    assert 8.0 <= yahoo.retry_wait(soon, 0) <= 10.0


def retrying(monkeypatch, *replies):
    """A client answering with `replies` in turn (an exception is raised), and the list of waits slept."""
    waits, queue = [], list(replies)
    monkeypatch.setattr(yahoo.time, "sleep", waits.append)

    def handler(request):
        reply = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(reply, Exception):
            raise reply
        return reply
    return mock(handler), waits


def test_a_long_retry_after_waits_at_most_the_cap_and_never_after_the_last_try(monkeypatch):
    http, waits = retrying(monkeypatch, httpx.Response(429, headers={"Retry-After": "86400"}))
    with pytest.raises(yahoo.YahooError, match=r"^Yahoo Finance: rate limited \(429\) for AAPL, gave up after 4 tries$"):
        yahoo.daily_bars(http, ["AAPL"], *WEEK)
    assert waits == [yahoo.WAIT_CAP] * 3


def test_a_retry_after_date_is_honoured_then_the_reply_is_used(monkeypatch):
    http, waits = retrying(monkeypatch, httpx.Response(429, headers={"Retry-After": "Wed, 21 Oct 2015 07:28:00 GMT"}),
                           httpx.Response(200, json=DAILY))
    assert len(yahoo.daily_bars(http, ["AAPL"], *WEEK)) == 5 and waits == [0.0]


def test_a_lost_connection_is_retried_with_backoff(monkeypatch):
    http, waits = retrying(monkeypatch, httpx.ConnectError("no route"), httpx.Response(200, json=DAILY))
    assert len(yahoo.daily_bars(http, ["AAPL"], *WEEK)) == 5 and waits == [1.0]
    http, waits = retrying(monkeypatch, httpx.ReadTimeout("slow"))
    with pytest.raises(yahoo.YahooError, match=r"^Yahoo Finance: could not reach Yahoo for AAPL \(ReadTimeout\), "
                                               r"gave up after 4 tries$"):
        yahoo.daily_bars(http, ["AAPL"], *WEEK)
    assert waits == [1.0, 2.0, 4.0]


def test_minute_bars_keep_the_regular_session_and_cache_under_yahoo(tmp_path):
    session = date(2026, 12, 4)
    frame = yahoo.minute_bars(replying(MINUTE), tmp_path, "AAPL", session)
    open_utc, close_utc = sessions.open_close(session)
    assert len(frame) == 4 and frame["t"].min() == open_utc and frame["t"].max() < close_utc  # the close bar is out
    cached = tmp_path / "yahoo" / "AAPL" / "2026-12-04.csv"
    assert cached.exists()
    again = yahoo.minute_bars(mock(lambda request: pytest.fail("fetched again")), tmp_path, "AAPL", session)
    assert list(again.columns) == ["t", *alpaca.BAR_COLUMNS] and len(again) == 4


def test_an_old_session_has_no_minutes_and_says_so(tmp_path, capsys):
    reply = {"chart": {"result": None, "error": {"code": "Unprocessable Entity", "description": "1m data not available"}}}
    assert yahoo.minute_bars(replying(reply, 422), tmp_path, "AAPL", date(2026, 9, 1)) is None
    assert capsys.readouterr().err == ("Yahoo Finance: 1-minute data is unavailable from Yahoo for AAPL on 2026-09-01 "
                                       "(it keeps about the last 30 days); vwap_session is left out\n")
    assert not (tmp_path / "yahoo").exists()


def test_vwap_session_uses_the_typical_price_only_where_vw_is_missing(tmp_path):
    minutes = yahoo.minute_bars(replying(MINUTE), tmp_path, "AAPL", date(2026, 12, 4))
    typical = (minutes["h"] + minutes["l"] + minutes["c"]) / 3
    assert indicators.vwap_session(minutes) == pytest.approx((typical * minutes["v"]).sum() / minutes["v"].sum())
    with_vw = pd.DataFrame({"vw": [10.0, 11, 12], "v": [100, 200, 100], "h": [99.0] * 3, "l": [1.0] * 3, "c": [5.0] * 3})
    assert indicators.vwap_session(with_vw) == 11.0  # Alpaca bars: each bar's own vw, h/l/c unused


# ---------- the source travels with the bar ----------

def test_a_yahoo_bar_is_stored_and_cited_as_yahoo(tmp_path):
    conn = journal.connect(tmp_path / "journal.db")
    frame = yahoo.daily_bars(replying(DAILY), ["AAPL"], *WEEK)
    alpaca.store_daily(conn, frame, feed=yahoo.FEED, adjustment="split")
    rows = conn.execute("SELECT feed, n, vw, v FROM bars_daily WHERE ticker = 'AAPL' ORDER BY session").fetchall()
    assert rows[0] == ("yahoo", None, None, 62214900) and {r[0] for r in rows} == {"yahoo"}
    assert alpaca.load_daily(conn, "AAPL", WEEK[1], feed="sip").empty  # never read as an Alpaca bar
    stored = alpaca.load_daily(conn, "AAPL", WEEK[1], feed=yahoo.FEED)
    ref = yahoo.bars_source(stored, ticker="AAPL")
    assert ref.feed == "yahoo" and ref.kind == "bars_daily"
    assert ref.uri == ("https://query1.finance.yahoo.com/v8/finance/chart/AAPL?period1=1796014800&period2=1796446800"
                       "&interval=1d&events=div%7Csplit")
    assert "personal and research use only" in ref.licence_note and "do not redistribute" in ref.licence_note


# ---------- Alpaca key holders: unchanged ----------

def alpaca_bar(t: str, c: float) -> dict:
    return {"t": t, "o": c - 1, "h": c + 1, "l": c - 2, "c": c, "v": 1000, "n": 10, "vw": c - 0.5}


def test_alpaca_key_holders_still_get_alpaca_bars(env, monkeypatch, capsys, tmp_path):
    env(f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}")
    seen = []

    def handler(self, request):
        seen.append(request)
        return httpx.Response(200, json={"bars": {"AAPL": [alpaca_bar("2026-12-03T05:00:00Z", 346.85),
                                                           alpaca_bar("2026-12-04T05:00:00Z", 345.87)]},
                                         "next_page_token": None})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handler)
    cli.main(["bars", "AAPL", "--session", "2026-12-04", "--sessions", "2"])
    assert [r.url.host for r in seen] == ["data.alpaca.markets"]
    assert seen[0].url.params["feed"] == "sip" and seen[0].headers["APCA-API-KEY-ID"] == KEY_ID
    rows = sqlite3.connect(tmp_path / "data" / "journal.db").execute(
        "SELECT ticker, session, o, h, l, c, v, n, vw, feed, adjustment FROM bars_daily ORDER BY session").fetchall()
    sent = [alpaca_bar("2026-12-03T05:00:00Z", 346.85), alpaca_bar("2026-12-04T05:00:00Z", 345.87)]
    assert rows == [("AAPL", day, b["o"], b["h"], b["l"], b["c"], 1000, 10, b["vw"], "sip", "split")
                    for day, b in zip(("2026-12-03", "2026-12-04"), sent)]
    assert all(type(row[7]) is int and type(row[8]) is float for row in rows)
    assert capsys.readouterr().out.splitlines()[0] == "AAPL: 2 daily bars 2026-12-03..2026-12-04 feed=sip"


def test_tr_feed_still_picks_alpacas_feed(env, monkeypatch):
    env(f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_FEED=iex")
    cfg = settings()
    assert (cfg.bars_source, cfg.feed) == ("alpaca", "iex")


@pytest.mark.parametrize("lines", [
    ["TR_FEED=yahoo"],
    ["TR_BARS_SOURCE=yahoo", "TR_FEED=yahoo"],
    [f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_FEED=yahoo"],
    [f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_BARS_SOURCE=alpaca", "TR_FEED=yahoo"],
])
def test_tr_feed_accepts_only_sip_or_iex(env, lines):
    env(*lines)
    with pytest.raises(SystemExit, match=re.escape("TR_FEED must be sip or iex, not 'yahoo' "
                                                   "(TR_BARS_SOURCE=yahoo picks Yahoo)")):
        settings()


@pytest.mark.parametrize("lines, host", [
    ([], "query1.finance.yahoo.com"),
    ([f"APCA_API_KEY_ID={KEY_ID}"], "query1.finance.yahoo.com"),
    ([f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_BARS_SOURCE=yahoo"], "query1.finance.yahoo.com"),
    ([f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_BARS_SOURCE=yahoo", "TR_FEED=iex"],
     "query1.finance.yahoo.com"),
    ([f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}"], "data.alpaca.markets"),
    ([f"APCA_API_KEY_ID={KEY_ID}", f"APCA_API_SECRET_KEY={SECRET}", "TR_FEED=iex"], "data.alpaca.markets"),
])
def test_no_request_to_yahoo_carries_an_alpaca_header(env, monkeypatch, lines, host):
    env(*lines)
    seen = []

    def handler(self, request):
        seen.append(request)
        if request.url.host == "query1.finance.yahoo.com":
            return httpx.Response(200, json=DAILY)
        return httpx.Response(200, json={"bars": {"AAPL": [alpaca_bar("2026-12-04T05:00:00Z", 345.87)]},
                                         "next_page_token": None})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handler)
    cli.main(["bars", "AAPL", "--session", "2026-12-04", "--sessions", "5"])
    assert seen and {r.url.host for r in seen} == {host}
    assert not [name for r in seen if r.url.host == "query1.finance.yahoo.com"
                for name in r.headers if name.lower().startswith("apca-")]


# ---------- the real tr ----------

TR = os.path.join(os.path.dirname(__file__), "tr_yahoo_fixture.py")
BARS = ["bars", "ZZZZ", "--session", "2026-12-04", "--sessions", "5"]
NO_DATA = "Yahoo Finance: no daily bars for ZZZZ (unknown ticker or no data in 2026-11-30..2026-12-04)"


def run_tr(tmp_path, case: str, argv: list[str], *lines: str) -> subprocess.CompletedProcess:
    path = tmp_path / "test.env"
    path.write_text("".join(f"{line}\n" for line in lines))
    environ = {k: v for k, v in os.environ.items()
               if k not in ("TR_PROVIDER", "TR_ENV_FILE", "TR_DATA_DIR", "TR_BARS_SOURCE", "TR_FEED")}
    environ |= {"TR_ENV_FILE": str(path), "TR_DATA_DIR": str(tmp_path / "data")}
    return subprocess.run([sys.executable, TR, case, *argv], env=environ, capture_output=True, text=True, timeout=120,
                          cwd=os.path.dirname(os.path.dirname(TR)))


@pytest.mark.parametrize("case, line", [
    ("429", "Yahoo Finance: rate limited (429) for ZZZZ, gave up after 4 tries"),
    ("429date", "Yahoo Finance: rate limited (429) for ZZZZ, gave up after 4 tries"),
    ("503", "Yahoo Finance: server error (503) for ZZZZ, gave up after 4 tries"),
    ("404", NO_DATA),
    ("empty", NO_DATA),
    ("nulls", NO_DATA),
    ("connect", "Yahoo Finance: could not reach Yahoo for ZZZZ (ConnectError), gave up after 4 tries"),
    ("badjson", "Yahoo Finance: unreadable reply for ZZZZ (not the chart JSON)"),
])
def test_each_yahoo_failure_is_one_line_and_exit_1(tmp_path, case, line):
    done = run_tr(tmp_path, case, BARS)
    assert done.returncode == 1
    assert done.stderr == line + "\n" and "Traceback" not in done.stderr and done.stdout == ""


def test_tr_bars_with_no_keys_stores_yahoo_bars_and_says_so(tmp_path):
    done = run_tr(tmp_path, "ok", ["bars", "AAPL", "--session", "2026-12-04", "--sessions", "5"])
    assert done.returncode == 0, done.stderr
    assert done.stdout.splitlines()[0] == "AAPL: 5 daily bars 2026-11-30..2026-12-04 feed=yahoo  source yahoo"
    feeds = sqlite3.connect(tmp_path / "data" / "journal.db").execute("SELECT DISTINCT feed FROM bars_daily").fetchall()
    assert feeds == [("yahoo",)]


def test_tr_bars_with_alpaca_chosen_and_no_keys_exits_with_one_line(tmp_path):
    done = run_tr(tmp_path, "ok", BARS, "TR_BARS_SOURCE=alpaca")
    assert done.returncode == 1 and "Traceback" not in done.stderr
    assert done.stderr == (f"APCA_API_KEY_ID is not set: add it to {tmp_path / 'test.env'}, or set "
                           "TR_BARS_SOURCE=yahoo for bars with no key (see the README, Prerequisites)\n")


# ---------- the real endpoint ----------

@pytest.mark.live
def test_yahoo_serves_daily_and_minute_bars_live(tmp_path):
    end = sessions.last_completed()
    start = sessions.recent(5, end)[0]
    with yahoo.client() as http:
        frame = yahoo.daily_bars(http, ["AAPL", "SPY"], start, end)
        minutes = yahoo.minute_bars(http, tmp_path, "AAPL", end)
    assert set(frame["ticker"]) == {"AAPL", "SPY"} and frame["session"].max() == end
    assert frame["v"].dtype == "int64" and (frame["c"] > 0).all() and frame["vw"].isna().all()
    assert minutes is not None and len(minutes) > 300 and "vwap_session" in indicators.snapshot_values(
        frame[frame["ticker"] == "AAPL"].reset_index(drop=True), minutes)
