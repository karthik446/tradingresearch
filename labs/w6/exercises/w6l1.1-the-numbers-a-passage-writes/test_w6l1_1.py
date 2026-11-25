"""w6l1.1 the numbers a passage writes: evals.passage_numbers(text) lists every number a passage writes, in the order
written, as floats. A thousands separator is part of its number (`$3,210` is 3210.0) and so is a decimal part (`$1.23`,
`41.2%`); what surrounds the digits is not (`$`, `(45)`, `%`, `No. 2`); a sign is never read, since a filing prints a
loss as (45); a passage without digits gives []. Two contexts: hand-made lines, and the three recorded passages
(tools/fakea.py `passages`).
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import evals  # noqa: E402


def numbers(text: str) -> list:
    try:
        got = evals.passage_numbers(text)
    except NotImplementedError as exc:
        raise AssertionError(f"passage_numbers raised NotImplementedError on {text[:60]!r}: {exc}") from None
    assert isinstance(got, list), f"passage_numbers({text[:60]!r}) returned {type(got).__name__}; expected a list"
    odd = [n for n in got if isinstance(n, bool) or not isinstance(n, (int, float))]
    assert not odd, f"passage_numbers({text[:60]!r}) = {got}; expected numbers, not {odd}"
    return got


@pytest.mark.parametrize("text, want", [
    ("Net income | $701 | $633", [701.0, 633.0]),
    ("Widget revenue | $3,210 | $2,816", [3210.0, 2816.0]),
    ("Restructuring charges | (45) | (12)", [45.0, 12.0]),
    ("Diluted earnings per share | $1.23 | $1.10", [1.23, 1.1]),
    ("Gross margin | 41.2% | 39.8%", [41.2, 39.8]),
    ("Cash and cash equivalents were $2,980 million at September 30, 2026.", [2980.0, 30.0, 2026.0]),
    ("Service revenue grew 6% to $1,045 million, helped by No. 2 plant upgrades.", [6.0, 1045.0, 2.0]),
    ("Backlog reached $5.1 billion.", [5.1]),
    ("Three Months Ended September 30, 2026 | September 30, 2025", [30.0, 2026.0, 30.0, 2025.0]),
    ("a loss of -45 and a gain of +12", [45.0, 12.0]),
    ("12,345,678.9", [12345678.9]),
    ("Diluted earnings per share were $1.23.", [1.23]),
    ("Diluted EPS of $0.95", [0.95]),
    ("EPS $1.236", [1.236]),
    ("a quarterly dividend of $0.2325 per share", [0.2325]),
    ("fiscal 2025-2026", [2025.0, 2026.0]),
    ("Revenue rose in Sep. as Gizmo demand held up.", []),
    ("", []),
], ids=["dollars", "separator", "parenthesised", "decimal", "percent", "prose", "no_dot", "billion", "dates", "signs",
        "long", "sentence_final_decimal", "below_one", "three_decimals", "four_decimals", "hyphenated_pair", "no_digits",
        "empty"])
def test_every_number_written_in_order(text, want):
    got = numbers(text)
    assert got == want, (
        f"passage_numbers({text!r}) = {got}; expected {want}: every number the line writes, in order, separators "
        f"dropped, a decimal part kept as written (however many decimals, and whether or not a full stop follows), "
        f"the characters around the digits and any sign left out")


def in_order(table: list, got: list) -> bool:
    """Whether `table` is a subsequence of `got`."""
    it = iter(got)
    return all(any(n == x for x in it) for n in table)


def test_the_recorded_passages():
    """The three passages the recorded call was sent, as data/retrieved.json holds them."""
    texts = fakea.passages()
    want = {fakea.EX991: [3210.0, 2816.0, 1045.0, 990.0, 4255.0, 3806.0, 912.0, 804.0, 45.0, 12.0, 701.0, 633.0,
                          1.23, 1.1, 41.2, 39.8],
            fakea.TENQ: [6.0, 1045.0, 2.0, 2980.0, 30.0, 2026.0, 5.1],
            fakea.RECALL: [2.02, 6.0, 2026.0]}
    for chunk, table in want.items():
        got = numbers(texts[chunk])
        assert in_order(table, got), (
            f"passage_numbers of {chunk} = {got}; expected the numbers its prose and table write, {table}, in this "
            f"order (other numbers it writes, such as the dates of the column headers, may come between)")
        assert len(got) <= len(table) + 8, (
            f"passage_numbers of {chunk} = {got}: {len(got)} numbers; expected about {len(table)}, each written once")
        assert all(n >= 0 for n in got), f"passage_numbers of {chunk} reads a sign: {[n for n in got if n < 0]}"
