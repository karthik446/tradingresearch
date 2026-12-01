"""The lab's invented scorecard inputs as the shipped report code's own types, for the week-9 checks and observe.

labs/w9/data/cards.json (the shown dataset) and cards-hidden.json (the hidden one) each hold a `since` date and one
card per (arm, horizon): its last-state counts, fills, no-trades, decisions and graded trades, as `report.card` counts
them from a journal. Tickers FAKEA..FAKEJ, sessions, ids and numbers are invented.

`stand_in(cards)` gives replacements for `report.card` and `report.arms_shown` that serve those cards instead of the
journal's, so `tr report` counts, prints and exports them exactly as it would a journal's; everything else the
command reads (the pre-live line, the cost line) comes from the real, empty scratch journal.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from tradingresearch import report

DATA = Path(__file__).resolve().parents[1] / "data"
SETS = ("cards", "cards-hidden")
TICKERS = tuple(f"FAKE{c}" for c in "ABCDEFGHIJ")


def load(name: str = "cards") -> tuple[date, list[report.Card]]:
    """(the dataset's `since`, its cards in report order: champion then challenger, day, short, swing)."""
    doc = json.loads((DATA / f"{name}.json").read_text())
    return date.fromisoformat(doc["since"]), [card(c) for c in doc["cards"]]


def card(c: dict) -> report.Card:
    trades = tuple(report.Trade(t["thesis_id"], date.fromisoformat(t["session"]), t["r_net"], t["shadow_r_net"],
                                t["mfe_r"], t["mae_r"], t["p1"]) for t in c["trades"])
    return report.Card(c["arm"], c["horizon"], dict(c["states"]), c["filled"], c["no_trades"], c["answered"], trades)


def ids(cards: list[report.Card]) -> set[str]:
    """Every thesis id the cards' trades carry: none of them may reach an export."""
    return {t.thesis_id for c in cards for t in c.trades}


def stand_in(cards: list[report.Card]) -> dict:
    """{name: replacement} for report.card and report.arms_shown, serving `cards` (a missing pair: an empty card)."""
    by = {(c.arm, c.horizon): c for c in cards}

    def card_(conn, arm: str, horizon: str, since=None) -> report.Card:
        if arm not in report.ARMS:
            raise ValueError(f"arm {arm!r} has no scorecard: only {', '.join(report.ARMS)}")
        return by.get((arm, horizon), report.Card(arm, horizon, {}, 0, 0, 0, ()))

    def arms_shown(conn, since=None) -> list[str]:
        return [a for a in report.ARMS if any(c.arm == a for c in cards)] or ["champion"]

    return {"card": card_, "arms_shown": arms_shown}
