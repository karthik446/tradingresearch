"""w6l3.4 twelve rows, fewest first: `pick(found)` chooses COUNT rows from the candidates `candidates` found, one
concept at a time in CONCEPTS order and round after round, each row from the ticker with the fewest rows so far
(ties by ticker name, then that ticker's newest 10-Q), at most MAX_PER_TICKER rows per ticker and never the same
ticker and concept twice; when a round adds nothing it stops with a SystemExit that says how many rows could be
made and how many were wanted. COUNT and MAX_PER_TICKER are the module's constants, set smaller here for some
checks; every call is given five seconds. Two contexts: hand-built candidate lists and the rows `candidates` builds
from the hand-built FakeA and Gizmo inputs.
"""

import copy
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import numeric  # noqa: E402

gen = numeric.generator()

CONCEPTS = [name for name, *_ in gen.CONCEPTS]  # revenue, net_income, eps_diluted, operating_income, gross_profit, cash


@pytest.fixture(autouse=True)
def _uncapture(request):
    """pytest captures fd 2 during a test; numeric.capped gets pytest's capture suspend, so the one line it writes when
    a bare `except:` in your code swallowed its stop reaches the real stderr (see numeric.UNCAPTURE)."""
    numeric.UNCAPTURE = request.config.pluginmanager.getplugin("capturemanager").suspend_global_capture


@pytest.fixture
def limits(monkeypatch):
    """Set the module's COUNT and MAX_PER_TICKER for one test."""
    def set_limits(count: int, per_ticker: int = 2) -> None:
        monkeypatch.setattr(gen, "COUNT", count)
        monkeypatch.setattr(gen, "MAX_PER_TICKER", per_ticker)
    return set_limits


def cand(ticker: str, concept: str, as_of: str = "2026-11-04") -> dict:
    return {"ticker": ticker, "as_of": as_of, "kind": "numeric", "concept": concept,
            "text": f"{ticker} {concept} {as_of}", "answer": "$1 million", "gold": []}


def many(tickers: tuple[str, ...], concepts=CONCEPTS) -> list[dict]:
    return [cand(t, c) for t in tickers for c in concepts]


def pick(found: list[dict]):
    try:
        got = numeric.capped(5, gen.pick, found)
    except NotImplementedError as exc:
        raise AssertionError(f"pick raised NotImplementedError: {exc}") from None
    except numeric.OutOfTime:
        raise AssertionError(
            f"pick on {len(found)} candidates did not return within 5 seconds (COUNT {gen.COUNT}, MAX_PER_TICKER "
            f"{gen.MAX_PER_TICKER}): a round that adds nothing must stop the loop") from None
    assert isinstance(got, list), f"pick returned {type(got).__name__}; expected a list of candidate rows"
    return got


def keys(rows: list[dict]) -> list[tuple[str, str]]:
    return [(r["ticker"], r["concept"]) for r in rows]


EIGHT = ("AAPL", "AMZN", "CAT", "HD", "JPM", "KO", "UNH", "XOM")


def test_count_rows_at_most_two_per_ticker_and_no_pair_twice():
    found = many(EIGHT)
    got = pick(found)
    assert len(got) == gen.COUNT, (
        f"pick on 8 tickers x 6 concepts returned {len(got)} rows; expected COUNT = {gen.COUNT}")
    per_ticker = {t: sum(1 for r in got if r["ticker"] == t) for t in EIGHT}
    assert max(per_ticker.values()) <= gen.MAX_PER_TICKER, (
        f"pick gave a ticker more than MAX_PER_TICKER = {gen.MAX_PER_TICKER} rows: {per_ticker}")
    assert len(set(keys(got))) == len(got), f"pick repeated a ticker and concept: {keys(got)}"
    for row in got:
        assert row in found, f"pick returned a row that is not one of the candidates: {row!r}"


def test_one_concept_at_a_time_from_the_ticker_with_the_fewest_rows(limits):
    limits(count=4)
    three = ["revenue", "net_income", "eps_diluted"]
    found = [cand("KO", c, "2026-10-28") for c in three] + [cand("HD", c, "2026-08-25") for c in three]
    got = keys(pick(found))
    assert got == [("HD", "revenue"), ("KO", "net_income"), ("HD", "eps_diluted"), ("KO", "revenue")], (
        f"pick on KO (10-Q of 2026-10-28) and HD (10-Q of 2026-08-25), revenue, net income and EPS each, with COUNT "
        f"= 4 gave {got}; expected [('HD', 'revenue'), ('KO', 'net_income'), ('HD', 'eps_diluted'), ('KO', "
        f"'revenue')]: revenue first from HD (no rows yet for either, HD first by name whatever the dates), net "
        f"income from KO (none yet), EPS from HD (both at one, HD by name), then a second round starting again at "
        f"revenue, which KO has not given")


def test_fewest_first_beats_the_alphabet(limits):
    limits(count=3)
    found = many(("AAPL",), ["revenue", "net_income", "eps_diluted", "operating_income"]) + many(
        ("XOM",), ["net_income", "eps_diluted"])
    got = keys(pick(found))
    assert got == [("AAPL", "revenue"), ("XOM", "net_income"), ("AAPL", "eps_diluted")], (
        f"pick on AAPL (four concepts) and XOM (two) with COUNT = 3 gave {got}; expected [('AAPL', 'revenue'), "
        f"('XOM', 'net_income'), ('AAPL', 'eps_diluted')]: net income goes to XOM because it has no rows yet, "
        f"although AAPL comes first by name")


def test_a_tickers_newest_ten_q_comes_first(limits):
    limits(count=1)
    older, newer = cand("KO", "revenue", "2026-07-29"), cand("KO", "revenue", "2026-10-28")
    for found in ([older, newer], [newer, older]):
        got = pick(found)
        assert [r["as_of"] for r in got] == ["2026-10-28"], (
            f"pick on KO revenue from two 10-Qs ({[r['as_of'] for r in found]}) gave as_of "
            f"{[r['as_of'] for r in got]}; expected ['2026-10-28']: the newest 10-Q, whatever the order of the list")


def test_the_second_round_takes_the_concepts_the_tickers_have_not_given(limits):
    limits(count=12, per_ticker=6)
    got = pick(many(("GIZMO", "FAKEA")))
    assert len(got) == 12 and sorted(keys(got)) == sorted(keys(many(("FAKEA", "GIZMO")))), (
        f"pick on two tickers x 6 concepts with COUNT = 12 and MAX_PER_TICKER = 6 gave {keys(got)}; expected every "
        f"ticker and concept once: the first round gives six rows, three per ticker, and the second round the other "
        f"six")
    assert keys(got)[:2] == [("FAKEA", "revenue"), ("GIZMO", "net_income")], (
        f"pick started with {keys(got)[:2]}; expected [('FAKEA', 'revenue'), ('GIZMO', 'net_income')]")


def counts_in_order(message: str, made: int, wanted: int) -> bool:
    """The stop message names the rows it could make, then the rows wanted, as the page quotes it."""
    return re.search(rf"\b{made}\b.*\b{wanted}\b", message) is not None


def test_the_per_ticker_cap_is_the_constant(limits):
    found = many(("AAPL",)) + [cand("XOM", "net_income")]
    limits(count=4, per_ticker=3)
    got = keys(pick(found))
    assert got == [("AAPL", "revenue"), ("XOM", "net_income"), ("AAPL", "eps_diluted"), ("AAPL", "operating_income")], (
        f"pick with MAX_PER_TICKER = 3 and COUNT = 4 gave {got}; expected AAPL revenue, XOM net income, AAPL EPS, "
        f"AAPL operating income: AAPL may give three rows")
    limits(count=4, per_ticker=2)
    with pytest.raises(SystemExit) as stop:
        pick(found)
    assert counts_in_order(str(stop.value), 3, 4), (
        f"pick with MAX_PER_TICKER = 2 and COUNT = 4 stopped with {str(stop.value)!r}; expected a message with the 3 "
        f"rows that could be made, then the 4 wanted: AAPL is capped at two and XOM has one concept")


def test_never_the_same_ticker_and_concept_twice(limits):
    limits(count=3, per_ticker=3)
    found = [cand("KO", "revenue", "2026-10-28"), cand("KO", "revenue", "2026-07-29"), cand("KO", "net_income")]
    with pytest.raises(SystemExit) as stop:
        pick(found)
    assert counts_in_order(str(stop.value), 2, 3), (
        f"pick on KO revenue from two 10-Qs and KO net income with COUNT = 3 stopped with {str(stop.value)!r}; "
        f"expected a stop naming the 2 rows made, then the 3 wanted: the older revenue row is the same ticker and "
        f"concept again, and a row is never a second question on the same number")


def test_fewer_than_count_is_a_stop_that_says_how_many():
    with pytest.raises(SystemExit) as stop:
        pick(many(("AAPL", "KO", "XOM")))
    message = str(stop.value)
    assert counts_in_order(message, 6, gen.COUNT), (
        f"pick on 3 tickers x 6 concepts stopped with {message!r}; expected a message naming the 6 rows that can be "
        f"made, then the {gen.COUNT} wanted, so whoever runs the script knows what to add")


def test_the_candidates_are_left_as_they_were():
    found = many(EIGHT)
    before = copy.deepcopy(found)
    pick(found)
    assert found == before, "pick changed the candidate list or its rows; it chooses from them and leaves them as they were"


def test_the_candidates_keep_their_order_whatever_their_dates(limits):
    limits(count=1)
    found = [cand("KO", "revenue", "2026-07-29"), cand("KO", "revenue", "2026-10-28"), cand("HD", "revenue", "2026-08-25")]
    before = copy.deepcopy(found)
    pick(found)
    assert found == before, (
        f"pick left the candidates as {keys(found)} with dates {[r['as_of'] for r in found]}; expected the list as "
        f"it was given (KO 2026-07-29, KO 2026-10-28, HD 2026-08-25): sorting the caller's list by date in place "
        f"reorders it; sort a copy, or take the newest with max")


def test_the_same_rows_whatever_the_order_of_the_candidates():
    found = many(EIGHT)
    first, again, reverse = keys(pick(found)), keys(pick(found)), keys(pick(list(reversed(found))))
    assert first == again, f"pick gave {first} then {again} on the same list; expected the same rows both times"
    assert first == reverse, (
        f"pick gave {first} on the list and {reverse} on the reversed list; expected the same rows: the choice is "
        f"decided by rows so far, ticker name and date, never by the order of the list")


def test_the_rows_candidates_builds_from_the_hand_built_inputs(limits, tmp_path):
    gen.NAMES.update(FAKEA="FakeA", GIZMO="Gizmo")
    found = gen.candidates(numeric.index(), numeric.edgar(tmp_path))
    assert len(found) == 8, f"candidates on the hand-built index found {len(found)} rows; expected 8 (FakeA 6, Gizmo 2)"
    limits(count=4)
    got = keys(pick(found))
    assert got == [("FAKEA", "revenue"), ("GIZMO", "net_income"), ("FAKEA", "eps_diluted"), ("GIZMO", "cash")], (
        f"pick on the rows candidates built, COUNT = 4, gave {got}; expected [('FAKEA', 'revenue'), ('GIZMO', "
        f"'net_income'), ('FAKEA', 'eps_diluted'), ('GIZMO', 'cash')]: Gizmo files only net income and cash")


def test_count_is_reached_inside_a_round(limits):
    limits(count=4)
    got = keys(pick(many(("AAPL", "HD", "KO"), CONCEPTS[:3])))
    assert got == [("AAPL", "revenue"), ("HD", "net_income"), ("KO", "eps_diluted"), ("HD", "revenue")], (
        f"pick on 3 tickers x 3 concepts with COUNT = 4 gave {got}; expected [('AAPL', 'revenue'), ('HD', "
        f"'net_income'), ('KO', 'eps_diluted'), ('HD', 'revenue')]: the first round gives three rows and the second "
        f"round's revenue is the fourth, where the loop stops; COUNT is checked before each row, not only between "
        f"rounds")
