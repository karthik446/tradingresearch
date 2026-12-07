"""Yahoo Finance bars over its public chart endpoint, no key: daily bars (journal) and 1-minute bars (CSV cache).

The endpoint is unofficial: personal and research use only. Its volume is consolidated across venues, so volume
features differ from Alpaca's IEX feed and results from the two sources are not comparable.
"""

from __future__ import annotations

import math
import sys
import time
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
import pandas as pd

from . import sessions
from .alpaca import BAR_COLUMNS
from .hashing import digest
from .records import SourceRef

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{ticker}"
FEED = "yahoo"  # the value in bars_daily.feed and SourceRef.feed, so a Yahoo bar never reads as an Alpaca bar
LICENCE = "Yahoo Finance (unofficial chart endpoint): personal and research use only; do not redistribute"
HEADERS = {"User-Agent": "Mozilla/5.0"}  # without a User-Agent Yahoo answers 429
MINUTE_DAYS = 30  # Yahoo serves 1-minute bars for about the last 30 days only
NO_DATA = (400, 404, 422)  # an unknown ticker, or a range Yahoo does not serve
QUOTE = {"o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"}  # our column: Yahoo's quote field
WAIT_CAP = 30.0  # seconds: the longest wait between tries, whatever Retry-After asks for


class YahooError(Exception):
    """A Yahoo failure as one line that names Yahoo and the ticker, never the response body."""


def client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, timeout=httpx.Timeout(30.0))


def chart_url(ticker: str) -> str:
    """The chart endpoint for `ticker`. Yahoo writes share classes with a dash (BRK-B for BRK.B); the ticker is
    stored as given."""
    return CHART_URL.format(ticker=ticker.replace(".", "-"))


def retry_wait(retry_after: str | None, attempt: int) -> float:
    """Seconds to wait before the next try: Retry-After as seconds or an HTTP date, else 2**attempt; at most
    WAIT_CAP."""
    wait = 2.0**attempt
    if retry_after:
        try:
            wait = float(retry_after)
        except ValueError:
            try:
                wait = (parsedate_to_datetime(retry_after) - datetime.now(UTC)).total_seconds()
            except (TypeError, ValueError):  # unparseable, or a date with no timezone
                pass
    if not math.isfinite(wait):
        wait = 2.0**attempt
    return min(max(wait, 0.0), WAIT_CAP)


def chart(http: httpx.Client, ticker: str, params: dict[str, str], *, tries: int = 4) -> dict | None:
    """chart.result[0] for one ticker, or None when Yahoo has no data for it. Retries 429, 5xx and connection
    failures like Alpaca, waiting between tries and never after the last one."""
    wait = 0.0
    for attempt in range(tries):
        if attempt:
            time.sleep(wait)
        try:
            response = http.get(chart_url(ticker), params=params)
        except httpx.TransportError as error:
            failure = f"could not reach Yahoo for {ticker} ({type(error).__name__})"
            wait = retry_wait(None, attempt)
            continue
        if response.status_code == 429 or response.status_code >= 500:
            reason = "rate limited" if response.status_code == 429 else "server error"
            failure = f"{reason} ({response.status_code}) for {ticker}"
            wait = retry_wait(response.headers.get("Retry-After"), attempt)
            continue
        break
    else:
        raise YahooError(f"Yahoo Finance: {failure}, gave up after {tries} tries")
    if response.status_code in NO_DATA:
        return None
    if response.status_code != 200:
        raise YahooError(f"Yahoo Finance: HTTP {response.status_code} for {ticker}")
    try:
        result = response.json()["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        raise YahooError(f"Yahoo Finance: unreadable reply for {ticker} (not the chart JSON)") from None
    return result[0] if result else None


def bars_frame(result: dict | None, ticker: str) -> tuple[pd.DataFrame, int]:
    """Rows t, session, o, h, l, c, v, n, vw from one chart result, and how many rows were skipped.

    `t` is UTC; `session` is its date in the exchange's own timezone. Yahoo's quote OHLC is split-adjusted. It has no
    trade count or VWAP, so n and vw are NULL. A row with a missing price or volume (a session still trading, a gap
    at Yahoo) is skipped, never filled in.
    """
    if result is None or not result.get("timestamp"):
        return pd.DataFrame(columns=["t", "session", *BAR_COLUMNS]), 0
    try:
        quote = result["indicators"]["quote"][0]
        frame = pd.DataFrame({"t": pd.to_datetime(result["timestamp"], unit="s", utc=True),
                              **{column: quote[field] for column, field in QUOTE.items()}})
        zone = result["meta"]["exchangeTimezoneName"]
    except (KeyError, IndexError, TypeError, ValueError):
        raise YahooError(f"Yahoo Finance: unreadable reply for {ticker} (not the chart JSON)") from None
    complete = frame[list(QUOTE)].notna().all(axis=1)
    frame = frame[complete].astype({"o": "float64", "h": "float64", "l": "float64", "c": "float64", "v": "int64"})
    frame = frame.assign(session=frame["t"].dt.tz_convert(zone).dt.date, n=float("nan"), vw=float("nan"))
    return frame, int((~complete).sum())


def window(start: date, end: date) -> dict[str, str]:
    """period1/period2 for the New York days start..end, both included."""
    first = datetime.combine(start, clock.min, sessions.NY)
    last = datetime.combine(end + timedelta(days=1), clock.min, sessions.NY)
    return {"period1": str(int(first.timestamp())), "period2": str(int(last.timestamp()))}


def daily_params(start: date, end: date) -> dict[str, str]:
    return {**window(start, end), "interval": "1d", "events": "div|split"}


def daily_bars(
    http: httpx.Client, symbols: list[str], start: date, end: date, *, feed: str = FEED, adjustment: str = "split"
) -> pd.DataFrame:
    """Daily bars with a `session` column (the exchange-timezone date), one request per ticker; the same frame
    shape as alpaca.daily_bars. `feed` and `adjustment` keep Alpaca's call shape: Yahoo serves split-adjusted only.

    Yahoo answers with running values for a session still trading, so a session after sessions.last_completed()
    is dropped, with one line on stderr: a stored bar is always a finished one.
    """
    if feed != FEED or adjustment != "split":
        raise ValueError(f"Yahoo serves feed={FEED} adjustment=split bars, not feed={feed} adjustment={adjustment}")
    finished = sessions.last_completed()
    frames = []
    for ticker in symbols:
        frame, skipped = bars_frame(chart(http, ticker, daily_params(start, end)), ticker)
        frame = frame[(frame["session"] >= start) & (frame["session"] <= end)]
        unfinished = frame[frame["session"] > finished]
        frame = frame[frame["session"] <= finished]
        if frame.empty:
            raise YahooError(f"Yahoo Finance: no finished daily bars for {ticker} in {start}..{end} (the last "
                             f"finished session is {finished})" if len(unfinished) else
                             f"Yahoo Finance: no daily bars for {ticker} (unknown ticker or no data in {start}..{end})")
        for session in unfinished["session"]:
            print(f"Yahoo Finance: left out the {ticker} bar for {session}: the session is not finished, so the "
                  "bar is not final", file=sys.stderr)
        if skipped:
            print(f"Yahoo Finance: skipped {skipped} {ticker} daily row(s) with no prices (a session still trading, "
                  "or a gap at Yahoo)", file=sys.stderr)
        frames.append(frame.assign(ticker=ticker))
    return pd.concat(frames, ignore_index=True)[["ticker", "session", *BAR_COLUMNS]]


def bars_source(frame: pd.DataFrame, *, ticker: str, feed: str = FEED, adjustment: str = "split") -> SourceRef:
    """A content-addressed SourceRef for the daily bars an IndicatorSnapshot was computed from; `uri` is the chart
    request for those sessions."""
    content = digest({
        "ticker": ticker, "feed": feed, "adjustment": adjustment,
        "bars": frame.assign(session=frame["session"].astype(str)).to_dict(orient="records"),
    })
    first, last = frame["session"].iloc[0], frame["session"].iloc[-1]
    uri = httpx.URL(chart_url(ticker), params=daily_params(first.date(), last.date()))
    return SourceRef(
        source_id="src_" + content.removeprefix("sha256:")[:16], kind="bars_daily", uri=str(uri),
        retrieved_at=datetime.now(UTC), content_sha256=content, feed=feed, licence_note=LICENCE,
    )


def minute_bars(
    http: httpx.Client, cache_dir: Path, ticker: str, session: date, *, feed: str = FEED
) -> pd.DataFrame | None:
    """Regular-session 1-minute bars for one ticker-day, cached as CSV on first use, like alpaca.minute_bars.

    None, with one line on stderr, when Yahoo has no 1-minute data for that date (it answers 422 for a day older
    than about MINUTE_DAYS days). The snapshot then leaves the minute-derived value out.
    """
    path = cache_dir / feed / ticker / f"{session.isoformat()}.csv"
    if path.exists():
        return pd.read_csv(path, parse_dates=["t"])
    open_utc, close_utc = sessions.open_close(session)
    params = {"period1": str(int(open_utc.timestamp())), "period2": str(int(close_utc.timestamp())),
              "interval": "1m", "includePrePost": "false"}
    frame, _ = bars_frame(chart(http, ticker, params), ticker)
    # The window is [open, close): a bar stamped at the close itself belongs to the after-hours session.
    frame = frame[(frame["t"] >= open_utc) & (frame["t"] < close_utc)]
    if frame.empty:
        print(f"Yahoo Finance: 1-minute data is unavailable from Yahoo for {ticker} on {session} (it keeps about the "
              f"last {MINUTE_DAYS} days); vwap_session is left out", file=sys.stderr)
        return None
    frame = frame[["t", *BAR_COLUMNS]]
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return frame
