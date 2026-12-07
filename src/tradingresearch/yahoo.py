"""Yahoo Finance bars over its public chart endpoint, no key: daily bars (journal) and 1-minute bars (CSV cache).

The endpoint is unofficial and undocumented: personal and research use only, never redistributed (README, "Reader
setup"). Its volume is consolidated across venues while Alpaca's IEX feed counts IEX trades only, so `rel_volume`
differs by source and results from the two sources are not comparable.
"""

from __future__ import annotations

import sys
from datetime import UTC, date, datetime, timedelta
from datetime import time as clock
from pathlib import Path

import httpx
import pandas as pd

from . import sessions
from .alpaca import BAR_COLUMNS
from .hashing import digest
from .records import SourceRef
from .retry import DEFAULT, HttpError, Policy, retry_after

CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}"
FEED = "yahoo"  # bars_daily.feed and SourceRef.feed, so a Yahoo bar never overwrites or reads as an Alpaca bar
LICENCE = "Yahoo Finance (unofficial chart endpoint): personal and research use only; do not redistribute"
HEADERS = {"User-Agent": "Mozilla/5.0"}  # without a User-Agent Yahoo answers 429
MINUTE_DAYS = 30  # Yahoo serves 1-minute bars for about the last 30 days (and at most 8 days per request)
NO_DATA = (400, 404, 422)  # an unknown ticker, or a range Yahoo does not serve


class YahooError(Exception):
    """A Yahoo failure as one line that names Yahoo and the ticker: never the reply body. `tr` exits 1 with it."""


def client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, timeout=httpx.Timeout(30.0))


def chart_url(ticker: str) -> str:
    return CHART_URL.format(symbol=ticker.replace(".", "-"))  # Yahoo spells a share class BRK-B, Alpaca BRK.B


def chart(http: httpx.Client, ticker: str, params: dict[str, str], *, policy: Policy = DEFAULT) -> dict | None:
    """chart.result[0] for one ticker, or None when Yahoo has no data for it. 429, 5xx and connection errors are
    retried under the shared policy, like alpaca.get_json; what still fails is a YahooError."""
    def once() -> httpx.Response:
        response = http.get(chart_url(ticker), params=params)
        if response.status_code == 429 or response.status_code >= 500:
            raise HttpError("Yahoo Finance", response.status_code, "", retry_after(response.headers.get("Retry-After")))
        return response

    try:
        response = policy.call(once)
    except HttpError as error:
        reason = "rate limited (429)" if error.status == 429 else f"server error ({error.status})"
        tries = getattr(error, "attempts", policy.tries)
        raise YahooError(f"Yahoo Finance: {reason} for {ticker}, gave up after {tries} tries") from None
    except httpx.TransportError as error:
        tries = getattr(error, "attempts", 1)
        raise YahooError(f"Yahoo Finance: could not reach Yahoo for {ticker} ({type(error).__name__}, gave up after "
                         f"{tries} {'try' if tries == 1 else 'tries'})") from None
    if response.status_code in NO_DATA:
        return None
    if response.status_code != 200:
        raise YahooError(f"Yahoo Finance: HTTP {response.status_code} for {ticker}")
    try:
        result = response.json()["chart"]["result"]
    except (ValueError, KeyError, TypeError):
        raise YahooError(f"Yahoo Finance: unreadable reply for {ticker} (not the chart JSON)") from None
    return result[0] if result else None


def bars_frame(result: dict | None, ticker: str) -> tuple[pd.DataFrame, int, str]:
    """Rows t, o, h, l, c, v, n, vw from one chart result, how many rows were skipped, and the exchange timezone.

    Yahoo's quote OHLC is split-adjusted (`adjclose`, which is also dividend-adjusted, is not used). It has no trade
    count or VWAP, so `n` and `vw` are NULL. A row with a missing price or volume (a session still trading, a gap at
    Yahoo) is skipped, never filled in.
    """
    zone = "America/New_York"
    if result is None or not result.get("timestamp"):
        return pd.DataFrame(columns=["t", *BAR_COLUMNS]), 0, zone
    try:
        quote = result["indicators"]["quote"][0]
        frame = pd.DataFrame({"t": pd.to_datetime(result["timestamp"], unit="s", utc=True),
                              "o": quote["open"], "h": quote["high"], "l": quote["low"], "c": quote["close"],
                              "v": quote["volume"]})
        zone = result.get("meta", {}).get("exchangeTimezoneName") or zone
    except (KeyError, IndexError, TypeError, ValueError):
        raise YahooError(f"Yahoo Finance: unreadable reply for {ticker} (not the chart JSON)") from None
    complete = frame[["o", "h", "l", "c", "v"]].notna().all(axis=1)
    frame = frame[complete].astype({"o": "float64", "h": "float64", "l": "float64", "c": "float64", "v": "int64"})
    return frame.assign(n=None, vw=float("nan")), int((~complete).sum()), zone


def daily_params(start: date, end: date) -> dict[str, str]:
    """The chart query for the New York days start..end, both included."""
    first = datetime.combine(start, clock.min, sessions.NY)
    last = datetime.combine(end + timedelta(days=1), clock.min, sessions.NY)
    return {"period1": str(int(first.timestamp())), "period2": str(int(last.timestamp())), "interval": "1d",
            "events": "div|split"}


def daily_bars(
    http: httpx.Client, symbols: list[str], start: date, end: date, *, feed: str = FEED, adjustment: str = "split",
    now: datetime | None = None,
) -> pd.DataFrame:
    """Daily bars with a `session` column (the exchange's date, not UTC's), one request per ticker; the same frame
    shape as alpaca.daily_bars. A ticker with no bars in the range is a YahooError: nothing is invented.

    Yahoo serves the running values of a session still trading as its daily row; a session after
    sessions.last_completed(now) is dropped, with one line, so an unfinished day is never stored as a final bar."""
    if adjustment != "split":
        raise ValueError(f"Yahoo serves split-adjusted bars only, not adjustment={adjustment}")
    last = sessions.last_completed(now)
    frames = []
    for ticker in symbols:
        frame, skipped, zone = bars_frame(chart(http, ticker, daily_params(start, end)), ticker)
        late = ""
        if not frame.empty:
            frame["session"] = frame["t"].dt.tz_convert(zone).dt.date
            frame = frame[(frame["session"] >= start) & (frame["session"] <= end)]
            late = ", ".join(str(day) for day in frame.loc[frame["session"] > last, "session"])
            frame = frame[frame["session"] <= last]
        if frame.empty and late:
            raise YahooError(f"Yahoo Finance: no finished daily bars for {ticker} in {start}..{end} ({late} has not "
                             "closed yet; a bar is kept from 15 minutes after the close)")
        if frame.empty:
            raise YahooError(f"Yahoo Finance: no daily bars for {ticker} (unknown ticker or no data in {start}..{end})")
        if skipped:
            print(f"Yahoo Finance: skipped {skipped} {ticker} daily row(s) with no prices (a session still trading, "
                  "or a gap at Yahoo)", file=sys.stderr)
        if late:
            print(f"Yahoo Finance: dropped the {ticker} bar for {late}, a session not finished yet (a bar is kept from "
                  "15 minutes after the close)", file=sys.stderr)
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
    http: httpx.Client, cache_dir: Path, ticker: str, session: date, *, feed: str = FEED, adjustment: str = "split",
    now: datetime | None = None,
) -> pd.DataFrame | None:
    """Regular-session 1-minute bars for one ticker-day, cached as CSV on first use like alpaca.minute_bars.

    None, with one line on stderr, when Yahoo has no 1-minute data for that date (it keeps about the last MINUTE_DAYS
    days before `now`) or the session has not finished by `now` (its minutes are never cached): the snapshot then
    leaves `vwap_session` out, as it does for any missing minutes.
    """
    folder = feed if adjustment == "split" else f"{feed}-{adjustment}"
    path = cache_dir / folder / ticker / f"{session.isoformat()}.csv"
    if path.exists():
        return pd.read_csv(path, parse_dates=["t"])
    now = now or datetime.now(UTC)
    if session > sessions.last_completed(now):
        print(f"Yahoo Finance: {ticker} 1-minute bars for {session} are not kept, a session not finished yet; "
              "vwap_session is left out", file=sys.stderr)
        return None
    frame = pd.DataFrame(columns=["t", *BAR_COLUMNS])
    if session >= now.date() - timedelta(days=MINUTE_DAYS):
        open_utc, close_utc = sessions.open_close(session)
        params = {"period1": str(int(open_utc.timestamp())), "period2": str(int(close_utc.timestamp())),
                  "interval": "1m", "includePrePost": "false"}
        frame, _, _ = bars_frame(chart(http, ticker, params), ticker)  # a minute with no trade has no row, as at Alpaca
        # The window is [open, close): a bar stamped at the close itself belongs to the after-hours session.
        frame = frame[(frame["t"] >= open_utc) & (frame["t"] < close_utc)]
    if frame.empty:
        print(f"Yahoo Finance: 1-minute data is unavailable from Yahoo for {ticker} on {session} (it keeps about the "
              f"last {MINUTE_DAYS} days); vwap_session is left out", file=sys.stderr)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return frame
