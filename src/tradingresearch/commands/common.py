"""Helpers shared by the `tr` commands: session parsing, API clients, gathered context."""

from __future__ import annotations

from datetime import UTC, date, datetime

from .. import alpaca, analyze as an, journal, sessions, yahoo
from ..config import alpaca_only, require
from ..edgar import Edgar


def session_arg(text: str | None) -> date:
    day = date.fromisoformat(text) if text else sessions.last_completed(datetime.now(UTC))
    if not sessions.is_session(day):
        raise SystemExit(f"{day} is not an NYSE session")
    return day


def edgar_client(cfg) -> Edgar:
    return Edgar(require(cfg.sec_user_agent, "TR_SEC_USER_AGENT"), cfg.data_dir / "edgar")


KEYLESS = "; or set TR_BARS_SOURCE=yahoo (or leave it empty) for keyless bars from Yahoo Finance"


def alpaca_client(cfg):
    """Alpaca's market-data client, for the steps Yahoo cannot serve (news, corporate actions, 1-minute history)."""
    if cfg.feed == yahoo.FEED:
        raise SystemExit(alpaca_only())
    return alpaca.client(require(cfg.alpaca_key_id, "APCA_API_KEY_ID"), require(cfg.alpaca_secret, "APCA_API_SECRET_KEY"))


def bars_client(cfg):
    """The client daily and 1-minute bars come from: Yahoo Finance (no key) when the feed is `yahoo`, else Alpaca."""
    if cfg.feed == yahoo.FEED:
        return yahoo.client()
    return alpaca.client(require(cfg.alpaca_key_id, "APCA_API_KEY_ID", KEYLESS),
                         require(cfg.alpaca_secret, "APCA_API_SECRET_KEY", KEYLESS))


def source_token(cfg) -> str:
    """`  source yahoo` for a header line when the bars come from Yahoo Finance; nothing for Alpaca's feeds."""
    return f"  source {yahoo.FEED}" if cfg.feed == yahoo.FEED else ""


def context_for(args, cfg):
    day = session_arg(args.session)
    conn = journal.connect(cfg.db_path)
    with bars_client(cfg) as http:
        ctx = an.gather(conn, http, edgar_client(cfg), args.ticker, day, cfg.data_dir, cfg.feed)
    return conn, ctx
