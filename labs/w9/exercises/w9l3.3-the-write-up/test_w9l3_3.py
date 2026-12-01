"""Lab w9l3.3: the write-up's numbers, a typed [writeup] table checked against the exported scorecards.

The write-up is docs/writeup.md. Its prose is for a reader and is not graded; its numbers sit in the [writeup] table of
a ```toml block, one [[writeup.row]] per card of labs/w9/data/scorecards.json (the invented export of the week-9
report). Each row is compared with that export, key by key (labs/w9/tools/derive.py), and the claim and the MDE with
what the export supports. The same values must not also fit the hidden export (scorecards-hidden.json).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "tools"))
import derive  # noqa: E402
import fields  # noqa: E402

ROOT = HERE.parents[4]
WRITEUP = ROOT / "docs" / "writeup.md"
TABLE = {"claim": ("no_edge_detected", "edge_detected", "insufficient"), "mde_r": fields.FLOAT,
         "names_interval": fields.BOOL, "row": fields.LIST}
COUNTS = ("n", "open_trades")
RATES = ("win_rate", "win_ci_lower", "win_ci_upper", "mean_r")
# A write-up rounds to 2 places; a copy to 2 places or more is within this of the export's value.
WITHIN = 0.005 + 1e-9


def must(ok: bool, message: str) -> None:
    """A plain AssertionError: pytest's rewritten `assert` would print the export's number beside the message."""
    if not ok:
        raise AssertionError(message)


def row_schema(row: object) -> dict:
    s = {"arm": fields.STR, "horizon": fields.STR, "n": fields.INT, "win_rate": fields.FLOAT,
         "win_ci_lower": fields.FLOAT, "win_ci_upper": fields.FLOAT, "mean_r": fields.FLOAT}
    if isinstance(row, dict) and "mean_ci" in row:
        s["mean_ci"] = ("insufficient",)
    else:
        s.update({"mean_ci_lower": fields.FLOAT, "mean_ci_upper": fields.FLOAT})
    return s | {"open_trades": fields.INT}


def writeup() -> dict:
    must(WRITEUP.exists(), "no docs/writeup.md; the write-up is written there")
    found, why = fields.read(WRITEUP.read_text())
    must(why is None, f"docs/writeup.md: {why}; the numbers go in a ```toml block holding a [writeup] table")
    table = found.get("writeup")
    problems = fields.check("writeup", table, TABLE)
    must(not problems, "; ".join(problems))
    for n, row in enumerate(table["row"], 1):
        problems = fields.check(f"writeup.row {n}", row, row_schema(row))
        must(not problems, "; ".join(problems) + f" ([[writeup.row]] number {n}, counting from 1)")
    return table


def close(a: float, b: float) -> bool:
    return abs(a - b) <= WITHIN


def fits(row: dict, want: dict) -> bool:
    """Whether one row holds the export's numbers for its card."""
    ci = want["mean_ci"]
    interval = ("mean_ci" in row) if ci is None else (
        "mean_ci_lower" in row and close(row["mean_ci_lower"], ci[0]) and close(row["mean_ci_upper"], ci[1]))
    return (all(row[k] == want[k] for k in COUNTS) and all(close(row[k], want[k]) for k in RATES) and interval)


def by_card(table: dict) -> dict[tuple[str, str], dict]:
    return {(r["arm"], r["horizon"]): r for r in table["row"]}


def check_row(card: tuple[str, str], row: dict, want: dict) -> None:
    label = f"[[writeup.row]] {card[0]} {card[1]}"
    must(row["n"] == want["n"], f"{label}: `n` is {row['n']}; it is the card's graded trades, the export's `n`: not "
         "the closed count from `states`, which also holds trades that closed without a grade")
    for key in RATES:
        must(close(row[key], want[key]), f"{label}: `{key}` is {row[key]!r}; copy it from the card's entry in the "
             "export to 0.005 as a share between 0 and 1 (a win rate of 3 in 8 is 0.375, not 37.5), the win interval "
             "as the export's Wilson interval, not a normal approximation around the rate, and the mean before "
             "rounding it to one place")
    ci = want["mean_ci"]
    if ci is None:
        must("mean_ci" in row, f"{label}: the row gives `mean_ci_lower` and `mean_ci_upper`, but the export has no "
             "mean interval for this card (`ci95` is null: too few sessions for the bootstrap); write "
             "`mean_ci = \"insufficient\"`, never an interval the export does not have")
    else:
        must("mean_ci_lower" in row, f"{label}: the row says the mean interval is insufficient, but the export has "
             "one for this card; write its two ends as `mean_ci_lower` and `mean_ci_upper`")
        must(close(row["mean_ci_lower"], ci[0]) and close(row["mean_ci_upper"], ci[1]), f"{label}: the mean interval "
             f"[{row['mean_ci_lower']}, {row['mean_ci_upper']}] is not the export's `mean_r_net` `ci95` to 0.005")
    must(row["open_trades"] == want["open_trades"], f"{label}: `open_trades` is {row['open_trades']}; it is the "
         "card's `open` state alone: an expired, cancelled or proposed trade is not open")


@pytest.mark.lab
def test_the_writeup_holds_its_table() -> None:
    writeup()


@pytest.mark.lab
def test_one_row_per_card_with_the_export_numbers() -> None:
    table, want = writeup(), derive.rows(derive.export())
    mine = by_card(table)
    must(len(mine) == len(table["row"]), "two [[writeup.row]] entries share an arm and a horizon; one row per card")
    missing, extra = sorted(set(want) - set(mine)), sorted(set(mine) - set(want))
    must(not missing and not extra, "the rows are not the export's cards: "
         + "; ".join([f"no row for {' '.join(c)}" for c in missing] + [f"no card {' '.join(c)} in the export" for c in extra])
         + ". Each card of the export, one per arm and horizon, is a row, including a card too small for an interval; "
         "two horizons are never pooled into one row")
    for card, numbers in want.items():
        check_row(card, mine[card], numbers)


@pytest.mark.lab
def test_the_claim_is_what_the_intervals_support() -> None:
    table, doc = writeup(), derive.export()
    must(table["claim"] == derive.claim(doc), f"[writeup] `claim` is {table['claim']!r}, which is not what the "
         "export's mean intervals support: edge_detected needs a card whose whole interval lies above zero, "
         "insufficient means no card has an interval at all, and intervals that all reach zero or below say "
         "no_edge_detected, which is not a shown absence of an edge")
    mde = derive.mde_r(doc)
    must(close(table["mde_r"], mde), f"[writeup] `mde_r` is {table['mde_r']!r}; it is the `mde_r` under `mde` in the "
         "card with the most graded trades, the smallest effect this export could have detected, to 0.005: not "
         "another card's, not the mean difference")
    must(table["names_interval"] is True, "[writeup] `names_interval` is false; a mean in the write-up stands with "
         "its interval, or with the word insufficient where the export has none, and the table says so")


@pytest.mark.lab
def test_the_numbers_were_read_off_this_export() -> None:
    table, hidden = writeup(), derive.export(hidden=True)
    want, mine = derive.rows(hidden), by_card(table)
    same = (set(mine) == set(want) and all(fits(mine[c], want[c]) for c in want)
            and table["claim"] == derive.claim(hidden))
    must(not same, "the same [writeup] values also fit the hidden export (other cards, other numbers); the write-up "
         "is read off this export")
