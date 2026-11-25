"""w6l3.1 the number as the table prints it: `rendered(value, unit)` writes a company-facts value the way a filing's
table prints it (USD in whole millions with a thousands separator and no sign, a per-share value to two decimals,
None for a USD value that is not a whole number of millions), and `row_quote(text, number, words)` finds the first
table row whose label holds one of `words` and whose first value cell prints that number (`$`, the parentheses of a
loss and spaces around it set aside), and returns `<label> | <first value cell>`, at most 25 words, else None. Two
contexts: the recorded exhibit 99.1 statement and a hand-built 10-Q statement (tools/numeric.py).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import numeric  # noqa: E402

gen = numeric.generator()


def rendered(value, unit):
    try:
        got = gen.rendered(value, unit)
    except NotImplementedError as exc:
        raise AssertionError(f"rendered raised NotImplementedError on ({value!r}, {unit!r}): {exc}") from None
    assert got is None or isinstance(got, str), (
        f"rendered({value!r}, {unit!r}) returned {type(got).__name__}; expected a str, or None when no table prints "
        f"the value this way")
    return got


def row_quote(text, number, words):
    try:
        got = gen.row_quote(text, number, words)
    except NotImplementedError as exc:
        raise AssertionError(f"row_quote raised NotImplementedError: {exc}") from None
    assert got is None or isinstance(got, str), (
        f"row_quote(..., {number!r}, {words!r}) returned {type(got).__name__}; expected a str or None")
    return got


@pytest.mark.parametrize("value, want", [
    (701_000_000, "701"),
    (3_210_000_000, "3,210"),
    (109_417_000_000, "109,417"),
    (1_000_000_000_000, "1,000,000"),
    (2_980_000_000.0, "2,980"),
    (1_000_000, "1"),
    (0, "0"),
    (-45_000_000, "45"),
    (-2_060_000_000, "2,060"),
], ids=["hundreds", "thousands", "hundred_thousands", "trillion", "float", "one_million", "zero", "loss",
        "loss_with_separator"])
def test_usd_in_whole_millions_with_separators_and_no_sign(value, want):
    got = rendered(value, "USD")
    assert got == want, (
        f"rendered({value!r}, 'USD') = {got!r}; expected {want!r}: a filing's table prints USD in millions, with a "
        f"thousands separator and without a sign (a loss is printed in parentheses, which the row quote sets aside)")


@pytest.mark.parametrize("value", [4_766_500_000, 3_210_400_000, 701_000_001, 999_999, 1, 0.5, -45_000_000.5],
                         ids=["half_million", "below_half", "one_dollar_over", "under_a_million", "one", "half",
                              "loss_fraction"])
def test_a_usd_value_that_is_not_whole_millions_prints_nowhere(value):
    got = rendered(value, "USD")
    assert got is None, (
        f"rendered({value!r}, 'USD') = {got!r}; expected None: {value!r} is not a whole number of millions, so no "
        f"table prints it in millions as a whole number; rounding it would quote a number the filing does not print")


@pytest.mark.parametrize("value, want", [(1.23, "1.23"), (2.02, "2.02"), (1.1, "1.10"), (7, "7.00"), (7.13, "7.13"),
                                         (-0.5, "-0.50"), (0.0, "0.00")],
                         ids=["cents", "two_dollars", "one_decimal", "whole", "seven_thirteen", "loss", "zero"])
def test_per_share_to_two_decimals(value, want):
    got = rendered(value, "USD/shares")
    assert got == want, (
        f"rendered({value!r}, 'USD/shares') = {got!r}; expected {want!r}: a per-share value is printed as it is, to "
        f"two decimals; it is never a number of millions, and only the USD rendering drops the sign")


def test_the_unit_decides_not_the_size():
    assert rendered(1.23, "USD/shares") == "1.23" and rendered(1.23, "USD") is None, (
        f"rendered(1.23, 'USD/shares') = {rendered(1.23, 'USD/shares')!r} and rendered(1.23, 'USD') = "
        f"{rendered(1.23, 'USD')!r}; expected '1.23' and None: the unit says how the table prints the value")
    assert rendered(701_000_000, "USD/shares") == "701000000.00", (
        f"rendered(701000000, 'USD/shares') = {rendered(701_000_000, 'USD/shares')!r}; expected '701000000.00': "
        f"a per-share value is not divided by a million")


# ---- row_quote --------------------------------------------------------------------------------------------------

REVENUE = ("revenue", "net sales")
NET_INCOME = ("net income", "net earnings")


@pytest.mark.parametrize("number, words, want", [
    ("701", NET_INCOME, "Net income | $701"),
    ("3,210", REVENUE, "Widget revenue | $3,210"),
    ("4,255", REVENUE, "Total net revenue | $4,255"),
    ("912", ("operating income", "income from operations"), "Operating income | 912"),
    ("45", ("restructuring",), "Restructuring charges | (45)"),
    ("1.23", ("diluted",), "Diluted earnings per share | $1.23"),
], ids=["net_income", "first_revenue_row", "later_revenue_row", "no_dollar", "loss_in_parentheses", "per_share"])
def test_the_first_row_whose_label_and_first_value_match_in_the_exhibit(number, words, want):
    got = row_quote(numeric.EX991_TABLE, number, words)
    assert got == want, (
        f"row_quote(exhibit 99.1, {number!r}, {words!r}) = {got!r}; expected {want!r}: the first row whose label "
        f"holds one of the words and whose first value cell prints the number, as `<label> | <first value cell>`")


@pytest.mark.parametrize("number, words, want", [
    ("701", NET_INCOME, "Net income | $701"),
    ("4,255", REVENUE, "Net sales | $4,255"),
    ("1,753", ("gross profit", "gross margin"), "Gross profit | 1,753"),
    ("1.23", ("diluted",), "Earnings per share – diluted | $1.23"),
    ("2,980", ("cash and cash equivalents",), "Cash and cash equivalents | $2,980"),
    ("45", ("restructuring",), "Restructuring charges | (45)"),
], ids=["net_income", "net_sales", "gross_profit", "per_share", "balance_sheet", "loss"])
def test_the_same_in_the_ten_q_statement(number, words, want):
    got = row_quote(numeric.TENQ_TABLE, number, words)
    assert got == want, (
        f"row_quote(10-Q statement, {number!r}, {words!r}) = {got!r}; expected {want!r}: the first row whose label "
        f"holds one of the words and whose first value cell prints the number; the quote stops after that cell")


@pytest.mark.parametrize("text, number, words, why", [
    (numeric.EX991_TABLE, "633", NET_INCOME, "633 is the second value cell of the net income row, last year's; only "
                                             "the first value cell counts"),
    (numeric.EX991_TABLE, "3210", REVENUE, "the row prints $3,210 with its separator, and 3210 is not that"),
    (numeric.EX991_TABLE, "701", ("gross profit", "gross margin"), "no row with one of these words prints 701"),
    (numeric.TENQ_TABLE, "2,060", NET_INCOME, "2,060 is the nine-month column of the net income row, not its first "
                                              "value cell"),
    (numeric.TENQ_TABLE, "701", ("million",), "'Net income was $701 million for the quarter' is prose, not a table "
                                              "row: it has no cells"),
    ("Net income |  | $701\n", "701", NET_INCOME, "the first value cell is empty; the quote stops after the first "
                                                  "cell and does not look further along the row"),
    ("Net income | | $701\n", "701", NET_INCOME, "`| $701` is the first value cell, a bar glued to the number; the "
                                                 "cell is not 701 as printed"),
], ids=["second_cell", "no_separator", "wrong_label", "nine_month_cell", "prose_line", "empty_first_cell",
        "glued_bar"])
def test_no_row_qualifies(text, number, words, why):
    got = row_quote(text, number, words)
    assert got is None, f"row_quote(..., {number!r}, {words!r}) = {got!r}; expected None: {why}"


def test_the_label_holds_the_word_anywhere_in_it():
    got = row_quote(numeric.TENQ_TABLE, "21,400", ("assets", "total"))
    assert got == "Total assets | 21,400", (
        f"row_quote(10-Q statement, '21,400', ('assets', 'total')) = {got!r}; expected 'Total assets | 21,400': a "
        f"word is looked for anywhere in the label cell, and the cell may hold more than the word")


def test_the_words_are_matched_in_the_label_cell_whatever_its_case():
    table = ("Three Months Ended | Net income | 701\n"
             "NET INCOME ATTRIBUTABLE TO SHAREOWNERS | $701 | $633\n"
             "Net income per share | $1.23 | $1.10\n")
    got = row_quote(table, "701", NET_INCOME)
    assert got == "NET INCOME ATTRIBUTABLE TO SHAREOWNERS | $701", (
        f"row_quote(three rows, '701', {NET_INCOME!r}) = {got!r}; expected 'NET INCOME ATTRIBUTABLE TO SHAREOWNERS "
        f"| $701': the words are looked for in the label cell, whatever its case, not in the other cells (the first "
        f"row has 'Net income' in a value cell and 'Three Months Ended' as its label)")
    got = row_quote("Memo | net income reclassified | 701\n", "701", NET_INCOME)
    assert got is None, (
        f"row_quote('Memo | net income reclassified | 701', '701', ...) = {got!r}; expected None: the label is "
        f"'Memo'; a word in a value cell does not make the row")
    got = row_quote("Memo | $701 | net income reclassified\n", "701", NET_INCOME)
    assert got is None, (
        f"row_quote('Memo | $701 | net income reclassified', '701', ...) = {got!r}; expected None: the label is "
        f"'Memo', the number sits beside a cell that holds the words; the words are looked for in the label cell only")


@pytest.mark.parametrize("label_words, found", [(23, True), (25, False), (30, False)],
                         ids=["within", "over", "far_over"])
def test_a_quote_over_25_words_is_not_used(label_words, found):
    label = " ".join(["net"] + ["income"] * (label_words - 1))
    table = f"{label} | $701 | $633\nNet income | $701 | $633\n"
    got = row_quote(table, "701", NET_INCOME)
    if found:
        assert got == f"{label} | $701", (
            f"row_quote on a row whose label has {label_words} words = {got!r}; expected the row itself: the quote "
            f"`<label> | $701` has {label_words + 2} words, within 25")
    else:
        assert got == "Net income | $701", (
            f"row_quote on a row whose label has {label_words} words = {got!r}; expected 'Net income | $701', the "
            f"row after it: a quote of more than 25 words (the label, the bar and the value) is not used, and the "
            f"next rows are still tried")


def test_two_tables_in_a_row_do_not_mix():
    first = row_quote(numeric.EX991_TABLE, "4,255", REVENUE)
    second = row_quote(numeric.TENQ_TABLE, "4,255", REVENUE)
    third = row_quote(numeric.GIZMO_TABLE, "58", NET_INCOME)
    assert (first, second, third) == ("Total net revenue | $4,255", "Net sales | $4,255", "Net earnings | $58"), (
        f"row_quote on three tables in a row gave {(first, second, third)!r}; expected ('Total net revenue | "
        f"$4,255', 'Net sales | $4,255', 'Net earnings | $58'): each call reads the table it is given")


@pytest.mark.parametrize("text, number, words, want, why", [
    ("Net income | $ 701 | $633\n", "701", NET_INCOME, "Net income | $ 701",
     "the cell prints `$ 701`: the dollar sign, the parentheses and the spaces around the number are set aside, and "
     "the quote keeps the cell as printed"),
    ("Cash and cash equivalents | $2,980\n", "2,980", ("cash",), "Cash and cash equivalents | $2,980",
     "a row with a label and one value cell is a row: two cells are enough"),
    ("Total revenue | $14,255 | $12,100\nNet sales | $4,255 | $4,001\n", "4,255", REVENUE, "Net sales | $4,255",
     "$14,255 holds 4,255 but is not it: the whole cell is compared with the number, so the second row is the one"),
], ids=["spaces_in_the_cell", "one_value_cell", "whole_cell_not_substring"])
def test_the_value_cell_is_read_whole_and_stripped(text, number, words, want, why):
    got = row_quote(text, number, words)
    assert got == want, f"row_quote({text!r}, {number!r}, {words!r}) = {got!r}; expected {want!r}: {why}"


@pytest.mark.parametrize("text, number, words, want, why", [
    ("Net income | $7010 | $633\nNet income | $701 | $633\n", "701", NET_INCOME, "Net income | $701",
     "$7010 begins with 701 but does not print it; the cell is the number whole, so the second row is the one"),
    ("Diluted earnings per share | $1.234\n", "1.23", ("per share",), None,
     "$1.234 begins with 1.23 but is not it; no row prints 1.23"),
    ("Net income | $1,701 | $633\nNet income | $701 | $633\n", "701", NET_INCOME, "Net income | $701",
     "$1,701 ends with 701 but does not print it; the second row is the one"),
], ids=["prefix", "per_share_prefix", "suffix"])
def test_the_cell_prints_exactly_the_number(text, number, words, want, why):
    got = row_quote(text, number, words)
    assert got == want, f"row_quote({text!r}, {number!r}, {words!r}) = {got!r}; expected {want!r}: {why}"


def test_the_bar_counts_as_a_word_of_the_quote():
    label = " ".join(["net"] + ["income"] * 23)
    got = row_quote(f"{label} | $701 | $633\nNet income | $701 | $633\n", "701", NET_INCOME)
    assert got == "Net income | $701", (
        f"row_quote on a row whose label has 24 words = {got!r}; expected 'Net income | $701', the row after it: the "
        f"quote `<label> | $701` has 26 words, the bar among them, and 26 is over 25")
