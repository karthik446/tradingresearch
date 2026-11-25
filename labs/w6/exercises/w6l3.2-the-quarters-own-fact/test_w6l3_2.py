"""w6l3.2 the quarter's own fact: `quarter_fact(facts, concepts, unit, accession)` returns, from a company-facts
file, the row the 10-Q with that accession reports for its own quarter: concepts tried in order, only that
accession's 10-Q rows, the latest end date they report, and among those the instant (a balance, no start) or the
duration of 80 to 100 days; the row comes back with a `concept` key. None when nothing qualifies. Two contexts: the
hand-built FakeA facts and the Gizmo facts of tools/numeric.py, plus rows built here for the boundaries.
"""

import copy
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import numeric  # noqa: E402

gen = numeric.generator()

ACCN = numeric.TENQ_ACCN
REVENUE = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax")


def quarter_fact(facts, concepts, unit, accession):
    try:
        got = gen.quarter_fact(facts, concepts, unit, accession)
    except NotImplementedError as exc:
        raise AssertionError(f"quarter_fact raised NotImplementedError: {exc}") from None
    assert got is None or isinstance(got, dict), (
        f"quarter_fact(..., {concepts!r}, {unit!r}, {accession!r}) returned {type(got).__name__}; expected the row "
        f"as a dict, or None")
    return got


def facts_with(concept: str, rows: list[dict], unit: str = "USD", **more) -> dict:
    """A company-facts file holding one concept (and any `more` concepts) with the given rows."""
    gaap = {concept: {"units": {unit: rows}}}
    gaap.update({name: {"units": {unit: rs}} for name, rs in more.items()})
    return {"cik": 1, "facts": {"us-gaap": gaap}}


def row(end: str, val: float, start: str | None = None, accn: str = ACCN, form: str = "10-Q") -> dict:
    r = {"accn": accn, "form": form, "end": end, "val": val}
    return r if start is None else {"start": start, **r}


def test_the_three_month_row_ending_on_the_latest_date_the_filing_reports():
    got = quarter_fact(numeric.FACTS, ("NetIncomeLoss",), "USD", ACCN)
    assert got is not None, (
        f"quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', {ACCN!r}) = None; expected the 701,000,000 row: the "
        f"10-Q reports net income for the three months ended 2026-09-30")
    assert got.get("val") == 701_000_000 and got.get("start") == "2026-07-01" and got.get("end") == "2026-09-30", (
        f"quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', {ACCN!r}) = {got!r}; expected the row with val "
        f"701000000, start 2026-07-01, end 2026-09-30: the nine-month row (2,060,000,000) comes first in the file "
        f"but is not the quarter, and last year's quarter (633,000,000) does not end on the latest date")


def test_the_row_comes_back_with_its_concept_and_its_own_keys():
    got = quarter_fact(numeric.FACTS, ("NetIncomeLoss",), "USD", ACCN)
    assert got is not None, "quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', ...) = None; expected a row"
    assert got.get("concept") == "NetIncomeLoss", (
        f"quarter_fact(...)['concept'] = {got.get('concept')!r}; expected 'NetIncomeLoss': the row comes back with "
        f"the concept that held it, so the generator can name it in the notes")
    for key in ("accn", "form", "end", "val", "fy", "filed"):
        assert key in got, (
            f"quarter_fact(...) lost the row's {key!r} key: the returned dict is the row itself with `concept` added")
    assert got["accn"] == ACCN and got["form"] == "10-Q", f"quarter_fact(...) returned a row of another filing: {got!r}"


def test_concepts_are_tried_in_order():
    got = quarter_fact(numeric.FACTS, REVENUE, "USD", ACCN)
    assert got is not None and got.get("val") == 4_255_000_000, (
        f"quarter_fact(FakeA facts, {REVENUE!r}, 'USD', {ACCN!r}) = {got!r}; expected the 4,255,000,000 row: FakeA "
        f"files no `Revenues` at all, so the second concept holds the quarter")
    assert got.get("concept") == "RevenueFromContractWithCustomerExcludingAssessedTax", (
        f"quarter_fact(...)['concept'] = {got.get('concept')!r}; expected the concept that held the row")
    both = facts_with("Revenues", [row("2026-09-30", 4_255_000_000, "2026-07-01")],
                      RevenueFromContractWithCustomerExcludingAssessedTax=[row("2026-09-30", 4_000_000_000,
                                                                              "2026-07-01")])
    got = quarter_fact(both, REVENUE, "USD", ACCN)
    assert got is not None and got.get("val") == 4_255_000_000 and got.get("concept") == "Revenues", (
        f"quarter_fact(both concepts filed, {REVENUE!r}, ...) = {got!r}; expected the `Revenues` row (4,255,000,000): "
        f"the first concept that yields a quarter fact wins, whatever the later ones hold")


def test_a_first_concept_with_rows_but_no_quarter_gives_way_to_the_next():
    facts = facts_with("Revenues", [row("2026-09-30", 12_480_000_000, "2026-01-01")],
                       RevenueFromContractWithCustomerExcludingAssessedTax=[row("2026-09-30", 4_255_000_000,
                                                                               "2026-07-01")])
    got = quarter_fact(facts, REVENUE, "USD", ACCN)
    assert got is not None and got.get("val") == 4_255_000_000, (
        f"quarter_fact(Revenues holds only the nine months, ...) = {got!r}; expected the second concept's "
        f"4,255,000,000 row: a concept whose rows for the filing hold no three-month duration yields nothing, and "
        f"the next concept is tried")


def test_the_unit_is_the_one_asked_for():
    got = quarter_fact(numeric.FACTS, ("EarningsPerShareDiluted",), "USD/shares", ACCN)
    assert got is not None and got.get("val") == 1.23, (
        f"quarter_fact(FakeA facts, ('EarningsPerShareDiluted',), 'USD/shares', ...) = {got!r}; expected the 1.23 row")
    got = quarter_fact(numeric.FACTS, ("EarningsPerShareDiluted",), "USD", ACCN)
    assert got is None, (
        f"quarter_fact(FakeA facts, ('EarningsPerShareDiluted',), 'USD', ...) = {got!r}; expected None: the concept "
        f"is filed in USD/shares only, and a missing unit is no fact, not an error")


def test_a_balance_is_the_instant_at_the_latest_date():
    got = quarter_fact(numeric.FACTS, ("CashAndCashEquivalentsAtCarryingValue",), "USD", ACCN)
    assert got is not None and got.get("val") == 2_980_000_000 and "start" not in got, (
        f"quarter_fact(FakeA facts, cash, 'USD', {ACCN!r}) = {got!r}; expected the 2,980,000,000 instant at "
        f"2026-09-30: the 10-Q's balance sheet also reports the year-end 2,500,000,000 under the same accession, "
        f"and that instant is earlier")


def test_another_accession_is_its_own_quarter():
    got = quarter_fact(numeric.FACTS, ("NetIncomeLoss",), "USD", numeric.Q2_ACCN)
    assert got is not None and got.get("val") == 640_000_000 and got.get("end") == "2026-06-30", (
        f"quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', {numeric.Q2_ACCN!r}) = {got!r}; expected the "
        f"640,000,000 row ending 2026-06-30: the rows of the Q2 10-Q, not the later Q3 ones")
    got = quarter_fact(numeric.FACTS, ("CashAndCashEquivalentsAtCarryingValue",), "USD", numeric.Q2_ACCN)
    assert got is not None and got.get("val") == 2_700_000_000, (
        f"quarter_fact(FakeA facts, cash, 'USD', {numeric.Q2_ACCN!r}) = {got!r}; expected the 2,700,000,000 instant")


def test_rows_of_other_filings_are_ignored_even_when_later():
    got = quarter_fact(numeric.FACTS, REVENUE, "USD", ACCN)
    assert got is not None and got.get("end") == "2026-09-30" and got.get("accn") == ACCN, (
        f"quarter_fact(FakeA facts, {REVENUE!r}, 'USD', {ACCN!r}) = {got!r}; expected a row ending 2026-09-30 of "
        f"that accession: the file also holds the next year's 10-K (ending 2026-12-31) and Q1 10-Q (2027-03-31), "
        f"and those filings' rows are not this one's")
    got = quarter_fact(numeric.FACTS, ("NetIncomeLoss",), "USD", "0009999999-26-000999")
    assert got is None, (
        f"quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', an accession the file never mentions) = {got!r}; "
        f"expected None")


def test_a_ten_k_accession_is_not_a_quarter():
    got = quarter_fact(numeric.FACTS, ("CashAndCashEquivalentsAtCarryingValue",), "USD", numeric.TENK_ACCN)
    assert got is None, (
        f"quarter_fact(FakeA facts, cash, 'USD', {numeric.TENK_ACCN!r}) = {got!r}; expected None: the accession is "
        f"the FY2025 10-K, whose balance sheet has a cash instant at 2025-12-31; only rows of form 10-Q count, "
        f"whatever the accession")
    got = quarter_fact(numeric.FACTS, ("NetIncomeLoss",), "USD", numeric.TENK_ACCN)
    assert got is None, (
        f"quarter_fact(FakeA facts, ('NetIncomeLoss',), 'USD', {numeric.TENK_ACCN!r}) = {got!r}; expected None: "
        f"the 10-K's net income row is a year, and the form is not 10-Q")


def test_the_latest_end_wins_whatever_the_order_of_the_rows():
    facts = facts_with("NetIncomeLoss", [row("2025-09-30", 633_000_000, "2025-07-01"),
                                         row("2026-06-30", 640_000_000, "2026-04-01"),
                                         row("2026-09-30", 701_000_000, "2026-07-01")])
    got = quarter_fact(facts, ("NetIncomeLoss",), "USD", ACCN)
    assert got is not None and got.get("val") == 701_000_000, (
        f"quarter_fact(three quarters under one accession, listed oldest first) = {got!r}; expected the 701,000,000 "
        f"row: the quarter the filing is about ends on the latest date it reports, not on the first row's date")


@pytest.mark.parametrize("start, days, qualifies", [("2026-07-13", 79, False), ("2026-07-12", 80, True),
                                                    ("2026-07-01", 91, True), ("2026-06-22", 100, True),
                                                    ("2026-06-21", 101, False), ("2026-01-01", 272, False)],
                         ids=["79_days", "80_days", "91_days", "100_days", "101_days", "272_days"])
def test_a_quarter_is_80_to_100_days(start, days, qualifies):
    facts = facts_with("OperatingIncomeLoss", [row("2026-09-30", 912_000_000, start)])
    got = quarter_fact(facts, ("OperatingIncomeLoss",), "USD", ACCN)
    if qualifies:
        assert got is not None and got.get("val") == 912_000_000, (
            f"quarter_fact(one row of {days} days, {start} to 2026-09-30) = {got!r}; expected that row: a duration "
            f"of 80 to 100 days is a fiscal quarter")
    else:
        assert got is None, (
            f"quarter_fact(one row of {days} days, {start} to 2026-09-30) = {got!r}; expected None: {days} days is "
            f"not a quarter (80 to 100 days), and no other row ends on that date")


def test_the_duration_row_is_found_behind_a_year_to_date_row():
    facts = facts_with("GrossProfit", [row("2026-09-30", 5_140_000_000, "2026-01-01"),
                                       row("2026-09-30", 1_753_000_000, "2026-07-01")])
    got = quarter_fact(facts, ("GrossProfit",), "USD", ACCN)
    assert got is not None and got.get("val") == 1_753_000_000, (
        f"quarter_fact(a nine-month row then the quarter) = {got!r}; expected the 1,753,000,000 row: the first row "
        f"at the latest date is the year to date; the quarter is the one of 80 to 100 days")


@pytest.mark.parametrize("facts, why", [
    ({"cik": 1, "facts": {}}, "a file with no us-gaap facts at all"),
    (facts_with("Revenues", []), "a concept with no rows in that unit"),
    (facts_with("NetIncomeLoss", [row("2026-09-30", 701_000_000, "2026-07-01")]), "the concept asked for is absent"),
    (facts_with("GrossProfit", [row("2026-09-30", 1_753_000_000, "2026-07-01", accn=numeric.Q2_ACCN)]),
     "the only row belongs to another accession"),
], ids=["no_facts", "no_rows", "concept_absent", "other_accession"])
def test_nothing_qualifies_is_none_not_an_error(facts, why):
    got = quarter_fact(facts, ("GrossProfit",), "USD", ACCN)
    assert got is None, f"quarter_fact(...) = {got!r}; expected None: {why}"


def test_the_second_company():
    got = quarter_fact(numeric.GIZMO_FACTS, ("NetIncomeLoss",), "USD", numeric.GIZMO_ACCN)
    assert got is not None and got.get("val") == 58_000_000 and got.get("concept") == "NetIncomeLoss", (
        f"quarter_fact(Gizmo facts, ('NetIncomeLoss',), 'USD', {numeric.GIZMO_ACCN!r}) = {got!r}; expected the "
        f"58,000,000 row with concept NetIncomeLoss")
    got = quarter_fact(numeric.GIZMO_FACTS, ("CashAndCashEquivalentsAtCarryingValue",), "USD", numeric.GIZMO_ACCN)
    assert got is not None and got.get("val") == 412_000_000, (
        f"quarter_fact(Gizmo facts, cash, 'USD', ...) = {got!r}; expected the 412,000,000 instant")
    got = quarter_fact(numeric.GIZMO_FACTS, REVENUE, "USD", numeric.GIZMO_ACCN)
    assert got is None, f"quarter_fact(Gizmo facts, {REVENUE!r}, ...) = {got!r}; expected None: Gizmo files no revenue"


def test_a_latest_end_with_only_a_year_to_date_row_is_none_not_last_years_quarter():
    facts = facts_with("GrossProfit", [row("2026-09-30", 5_140_000_000, "2026-01-01"),
                                       row("2025-09-30", 1_690_000_000, "2025-07-01")])
    got = quarter_fact(facts, ("GrossProfit",), "USD", ACCN)
    assert got is None, (
        f"quarter_fact(a nine-month row to 2026-09-30 and last year's quarter to 2025-09-30) = {got!r}; expected "
        f"None: the quarter is looked for at the latest end the filing reports, 2026-09-30, and only the year to "
        f"date ends there; a quarter-length row at an earlier end is another quarter's fact, not this filing's")


def test_the_facts_are_left_as_they_were():
    facts = facts_with("NetIncomeLoss", [row("2026-09-30", 2_060_000_000, "2026-01-01"),
                                         row("2026-09-30", 701_000_000, "2026-07-01")])
    before = copy.deepcopy(facts)
    quarter_fact(facts, ("NetIncomeLoss",), "USD", ACCN)
    assert facts == before, (
        f"quarter_fact changed the facts it was given: {facts['facts']['us-gaap']['NetIncomeLoss']['units']['USD']}; "
        f"expected the rows as they were: build a new dict with the concept added; do not write into the fact")


def test_the_first_qualifying_row_at_the_latest_end_is_returned():
    facts = facts_with("Revenues", [row("2026-09-30", 4_255_000_000, "2026-07-01"),
                                    row("2026-09-30", 4_260_000_000, "2026-07-01")])
    got = quarter_fact(facts, ("Revenues",), "USD", ACCN)
    assert got is not None and got.get("val") == 4_255_000_000, (
        f"quarter_fact(two quarter rows at the latest end, 4,255,000,000 then 4,260,000,000) = {got!r}; expected the "
        f"4,255,000,000 row: the first such row in the file's order is the fact, as the exercise says")
