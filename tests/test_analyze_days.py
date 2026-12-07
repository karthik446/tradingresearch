"""`tr analyze --days N`: which sessions, one bar fetch for the span, no look-ahead, and a failed or refused day.
Every request is answered by tr_days_fixture.py (made-up Yahoo bars, a fake Anthropic reply): nothing here touches
the network."""

import json
import re
import sqlite3
from datetime import date

import pytest

import tr_days_fixture as fx
from tradingresearch import analyze as an, cli, sessions, yahoo
from tradingresearch.config import settings

FAKE_AN = "sk-ant-fake-0000"


@pytest.fixture
def tr(tmp_path, monkeypatch):
    """A fake Anthropic key, Yahoo bars and a tmp data dir; returns the env file path."""
    path = tmp_path / "test.env"
    path.write_text(f"ANTHROPIC_API_KEY={FAKE_AN}\n")
    monkeypatch.setenv("TR_ENV_FILE", str(path))
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_BARS_SOURCE", "yahoo")
    monkeypatch.delenv("TR_PROVIDER", raising=False)
    monkeypatch.setattr(fx, "MISSING", set())
    monkeypatch.setattr(fx, "STATUSES", [])
    monkeypatch.setattr(fx, "REQUESTS", [])
    fx.install(monkeypatch.setattr)
    return path


def run(capsys, *argv):
    """`tr analyze AAPL ...`: (stdout lines, exit code or message, or None when it returned)."""
    try:
        cli.main(["analyze", "AAPL", *argv])
        code = None
    except SystemExit as stop:
        code = stop.code
    return capsys.readouterr().out.splitlines(), code


def headers(lines):
    return [line for line in lines if line.startswith("day ")]


def model_calls():
    return [r for r in fx.REQUESTS if r.url.host == "api.anthropic.com"]


# ---------- which sessions ----------

def test_the_span_steps_over_a_weekend(tr, capsys):
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")  # a Monday
    assert code is None
    assert headers(lines) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13", "day 3/3 2026-11-16"]


def test_the_span_steps_over_a_holiday(tr, capsys):
    assert not sessions.is_session(date(2026, 11, 26))  # Thanksgiving Day 2026, NYSE closed
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-27")
    assert code is None
    assert headers(lines) == ["day 1/3 2026-11-24", "day 2/3 2026-11-25", "day 3/3 2026-11-27"]


@pytest.mark.parametrize("days", ["0", "-2"])
def test_days_below_one_is_one_line_before_any_request(tr, capsys, days):
    lines, code = run(capsys, "--days", days, "--session", "2026-11-16")
    assert code == f"--days must be 1 or more, not {days}" and lines == [] and fx.REQUESTS == []


def test_a_span_older_than_the_calendar_is_one_line_before_any_request(tr, capsys):
    lines, code = run(capsys, "--days", "6000", "--session", "2026-11-16")
    assert code == "--days 6000 reaches before the first calendar session" and lines == [] and fx.REQUESTS == []


def test_days_1_prints_what_no_flag_prints(tr, capsys):
    def masked(lines):  # the analysis id and the run file are new on every run
        return [re.sub(r"an_\w+|run=\S+", "<new>", line) for line in lines]
    plain, code = run(capsys, "--session", "2026-11-16")
    assert code is None and headers(plain) == [] and plain[0].startswith("analysis an_")
    one, code = run(capsys, "--days", "1", "--session", "2026-11-16")
    assert code is None and masked(one) == masked(plain) and len(model_calls()) == 2


# ---------- one fetch, one call per day ----------

def test_the_daily_bars_are_fetched_once_for_the_span(tr, capsys, monkeypatch):
    calls = []
    real = yahoo.daily_bars
    monkeypatch.setattr(yahoo, "daily_bars", lambda *a, **kw: calls.append(a[1:4]) or real(*a, **kw))
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code is None
    assert calls == [(["AAPL", "SPY"], sessions.recent(300, date(2026, 11, 12))[0], date(2026, 11, 16))]
    charts = [dict(r.url.params)["interval"] for r in fx.REQUESTS if r.url.host == "query1.finance.yahoo.com"]
    assert charts.count("1d") == 2 and charts.count("1m") == 3  # one daily request per ticker, minute bars per day
    sent = [json.loads(r.content)["messages"][-1]["content"] for r in model_calls()]
    assert [p.splitlines()[1][9:19] for p in sent] == ["2026-11-12", "2026-11-13", "2026-11-16"]  # oldest first
    assert lines[-1] == "3 analyses, 3 claims kept, 3 rejected, recorded spend $0.0120"
    assert len(list((settings().data_dir / "runs").glob("*.jsonl"))) == 3  # one run file per day


# ---------- no look-ahead ----------

def contexts(monkeypatch):
    """Records the Context of every analysis the CLI makes."""
    seen = []
    real = an.analyze
    monkeypatch.setattr(an, "analyze", lambda conn, ctx, *a, **kw: seen.append(ctx) or real(conn, ctx, *a, **kw))
    return seen


def test_each_day_matches_a_standalone_run_on_the_same_bars(tr, capsys, monkeypatch):
    seen = contexts(monkeypatch)
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code is None and len(seen) == 3
    for many in list(seen):  # then `tr analyze AAPL --session <day>` on the same journal, one day at a time
        _, code = run(capsys, "--session", many.session.isoformat())
        alone = seen[-1]
        assert code is None and alone.session == many.session
        assert alone.snapshot == many.snapshot  # values, levels, congestion, regime, bars source
        assert an.render(alone) == an.render(many)
    prompts = [json.loads(r.content)["messages"][-1]["content"] for r in model_calls()]
    assert prompts[:3] == prompts[3:]  # the prompt sent for each day is the standalone prompt


def test_each_day_sees_bars_only_up_to_it(tr, capsys, monkeypatch):
    frames = []  # (ticker bars, SPY bars) as build_snapshot gets them, one pair per day
    real = an.build_snapshot
    monkeypatch.setattr(an, "build_snapshot", lambda ticker, bars, spy, *a, **kw:
                        frames.append((bars, spy)) or real(ticker, bars, spy, *a, **kw))
    _, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code is None
    days = [date(2026, 11, 12), date(2026, 11, 13), date(2026, 11, 16)]
    start = sessions.recent(300, days[0])[0]
    for day, (bars, spy) in zip(days, frames, strict=True):
        for frame in (bars, spy):  # the ticker's and SPY's last bar is the day itself, never a later one
            assert frame["session"].iloc[-1].date() == day and frame["session"].iloc[0].date() == start


def test_a_changed_bar_after_a_day_does_not_change_that_day(tr, capsys):
    run(capsys, "--days", "3", "--session", "2026-11-16")
    cfg = settings()
    conn = sqlite3.connect(cfg.db_path)

    def on(day):
        with yahoo.client() as http:
            return an.context_on(conn, http, None, "AAPL", day, cfg.data_dir, cfg.feed, cfg.bars_source)

    first, last = on(date(2026, 11, 12)), on(date(2026, 11, 16))
    with conn:  # poison every bar after day 1, the ticker's and SPY's
        conn.execute("UPDATE bars_daily SET c = c * 1.05, h = max(h, c * 1.05), v = v * 2 WHERE session > '2026-11-12'")
    assert on(date(2026, 11, 12)).snapshot == first.snapshot
    assert an.render(on(date(2026, 11, 12))) == an.render(first)
    assert on(date(2026, 11, 16)).snapshot != last.snapshot  # the poison is there for a later day


# ---------- a failed or refused day ----------

@pytest.mark.parametrize("failure, says", [
    ("data", "no yahoo daily bar for AAPL on 2026-11-13"),
    ("model", "model call failed: "),
    ("connection", "connection reset"),
])
def test_a_failed_day_is_reported_and_the_next_day_still_runs(tr, capsys, failure, says):
    if failure == "data":
        fx.MISSING.add(("AAPL", date(2026, 11, 13)))
    else:
        fx.STATUSES.extend([200, 400 if failure == "model" else 0])
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code == 1
    failed = [line for line in lines if line.startswith("failed ")]
    assert len(failed) == 1 and failed[0].startswith(f"failed 2026-11-13: {says}")
    assert lines.index(failed[0]) == lines.index("day 2/3 2026-11-13") + 1
    after = lines[lines.index("day 3/3 2026-11-16") + 1]
    assert after.startswith("analysis an_") and "AAPL 2026-11-16" in after
    assert lines[-1] == "2 analyses, 2 claims kept, 2 rejected, recorded spend $0.0080, 1 failed"
    assert len(model_calls()) == (2 if failure == "data" else 3)


def every_day_failed(lines, says):
    """Each day's header is followed by its failed line, its reason matching the pattern `says`."""
    assert headers(lines) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13", "day 3/3 2026-11-16"]
    for day in headers(lines):
        assert re.fullmatch(f"failed {day[-10:]}: {says}", lines[lines.index(day) + 1])
    assert lines[-1] == "0 analyses, 0 claims kept, 0 rejected, recorded spend $0.0000, 3 failed"


def test_a_cap_too_small_for_the_call_fails_each_day_and_the_loop_goes_on(tr, capsys):
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16", "--max-usd", "0.000001")
    assert code == 1 and model_calls() == []  # the per-call cap refuses each call before it is sent
    every_day_failed(lines, r"\$0\.\d+ does not fit the remaining \$0\.000001 of max_usd=1e-06")


def test_a_ticker_with_too_little_history_fails_each_day_and_the_loop_goes_on(tr, capsys):
    fx.MISSING.update(("AAPL", d) for d in sessions.recent(400, date(2026, 11, 11)))  # AAPL starts on day 1
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code == 1 and model_calls() == []
    every_day_failed(lines, "cannot convert float NaN to integer")


def test_a_failed_line_is_one_line_with_keys_masked(tr, capsys, monkeypatch):
    real = an.context_on

    def context_on(conn, http, edgar, ticker, day, *rest):
        if day == date(2026, 11, 13):
            raise RuntimeError(f"bad {FAKE_AN} and sk-or-v1-0123abcd\nTraceback (most recent call last):")
        return real(conn, http, edgar, ticker, day, *rest)

    monkeypatch.setattr(an, "context_on", context_on)
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code == 1
    assert "failed 2026-11-13: bad [REDACTED:ANTHROPIC_API_KEY] and [REDACTED]" in lines
    assert not any("Traceback" in line or "sk-" in line for line in lines)


@pytest.mark.parametrize("status, shown", [(401, "401 Unauthorized"), (403, "403 Forbidden")])
def test_a_refused_key_stops_the_loop_with_the_one_line(tr, capsys, status, shown):
    fx.STATUSES.extend([200, status])
    lines, code = run(capsys, "--days", "3", "--session", "2026-11-16")
    assert code == f"Anthropic rejected ANTHROPIC_API_KEY ({shown}). Check the key in {tr}."
    assert headers(lines) == ["day 1/3 2026-11-12", "day 2/3 2026-11-13"] and len(model_calls()) == 2
    failed = [line for line in lines if line.startswith("failed ")]
    assert len(failed) == 1 and failed[0].startswith("failed 2026-11-13: model call failed: ")
    assert lines.index(failed[0]) == lines.index("day 2/3 2026-11-13") + 1
    assert lines[-1] == "1 analyses, 1 claims kept, 1 rejected, recorded spend $0.0040, 1 failed"
    assert FAKE_AN not in "\n".join(lines)
