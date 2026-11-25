"""w6l1.2 the two reasons: evals.CitationAccuracy.grade on a parsed reply and a retrieval arm's grading view
(tools/fakea.py `expected`: the three recorded passages under "passages"). The graded claims are those citing at
least one chunk id (`<doc id>#<n>`) in source_ids; a claim citing only SOURCES rows (`src_...`), such as the recorded
reply's 12, is not graded. A graded claim fails `not_retrieved` when a chunk id it cites is not among the passages,
else `number_mismatch` when its value is not null and no number written in a passage it cites is within
analyze.REL_TOL (0.5%) of it, signs ignored (a value that is not a number matches nothing); else its citation holds.
Score = the share of graded claims whose citation holds; below 1.0 the explanation starts with the sorted, distinct
reasons joined by ", ".

Two inputs: hand-made claims alone, and the same claims after the recorded reply's 12.
"""

import sys
from pathlib import Path

import pytest
from gigai_core.score import Score

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import evals  # noqa: E402

EX991, RECALL, TENQ, UNSEEN = fakea.EX991, fakea.RECALL, fakea.TENQ, fakea.UNSEEN


def grade(*claims: dict, after_recorded: bool = False, view: dict | None = None) -> Score:
    parsed = {"claims": (fakea.recorded()["claims"] if after_recorded else []) + list(claims)}
    try:
        score = evals.CitationAccuracy().grade(fakea.sample_of(parsed), fakea.expected() if view is None else view)
    except NotImplementedError as exc:
        raise AssertionError(f"grade raised NotImplementedError on {fakea.describe(parsed)}: {exc}") from None
    assert isinstance(score, Score), f"grade returned {score!r}; expected a Score"
    assert isinstance(score.value, (int, float)) and 0 <= score.value <= 1, f"score value {score.value!r} is not a share"
    return score


def reasons(score: Score) -> str:
    return (score.explanation or "").split(":")[0]


@pytest.mark.parametrize("chunks, value", [
    ((EX991,), 701.0),  # Net income $701
    ((EX991,), 701),  # an integer value
    ((EX991,), 703.0),  # within 0.5% of 701
    ((EX991,), 3210.0),  # $3,210: the thousands separator is ignored
    ((EX991,), -45.0),  # (45): the sign is ignored
    ((EX991,), 1.23),  # diluted EPS
    ((EX991, TENQ), 2980.0),  # cash is in the 10-Q, the second cited passage, and not in the statement
    ((TENQ, EX991), 2980.0),  # the same two chunks cited the other way round: the 10-Q is now the first
    (("src_0001", EX991), 701.0),  # a SOURCES row beside the chunk id: the row is not a citation, the chunk is
    ((RECALL,), None),  # no number to check
    ((TENQ, EX991), None),
], ids=["exact", "integer", "rounded", "separator", "parenthesised", "decimal", "second_passage", "first_passage",
        "beside_a_sources_row", "no_value", "no_value_two_passages"])
@pytest.mark.parametrize("after_recorded", [False, True], ids=["alone", "after_recorded"])
def test_a_citation_holds_when_its_passages_were_retrieved_and_hold_its_value(chunks, value, after_recorded):
    score = grade(fakea.cites("p1", *chunks, value=value), after_recorded=after_recorded)
    assert score.value == 1.0, (
        f"p1 cites {list(chunks)} with value {value!r}: score {score.value} ({score.explanation!r}); expected 1.0: "
        f"every cited chunk was retrieved and the value matches a number written in a cited passage (a SOURCES row "
        f"beside a chunk id is neither a passage to find nor a reason to skip the claim)"
        f"{', and the 12 recorded claims cite no passage, so they are not graded' if after_recorded else ''}")


@pytest.mark.parametrize("chunks, value", [
    ((EX991,), 750.0),  # no number near 750 in the statement
    ((EX991,), 2980.0),  # cash is in the 10-Q, which p1 does not cite
    ((RECALL,), 701.0),  # net income is in the statement, not the 8-K
    ((EX991,), "seven hundred"),  # not a number
    ((EX991,), 0.0),  # a value of zero is a value: no passage writes a 0
], ids=["wrong", "in_an_uncited_passage", "not_in_the_passage", "not_a_number", "zero"])
@pytest.mark.parametrize("after_recorded", [False, True], ids=["alone", "after_recorded"])
def test_a_value_no_cited_passage_holds_is_number_mismatch(chunks, value, after_recorded):
    score = grade(fakea.cites("p1", *chunks, value=value), after_recorded=after_recorded)
    assert (score.value, reasons(score)) == (0.0, "number_mismatch"), (
        f"p1 cites {list(chunks)} with value {value!r}: score {score.value} ({score.explanation!r}); expected 0.0 "
        f"with an explanation starting `number_mismatch`: no number written in a cited passage is within 0.5% of it"
        f"{', and the 12 recorded claims before it are not graded' if after_recorded else ''}")


@pytest.mark.parametrize("value, holds", [
    (704.51, True), (704.6, False), (697.5, True), (697.4, False),  # around 701, both sides
    (2994.0, True), (2995.5, False),  # around 2,980: a bigger number allows a bigger gap
    (1.236, True), (1.237, False),  # around 1.23: a smaller one allows a smaller gap
], ids=["701_above_in", "701_above_out", "701_below_in", "701_below_out", "2980_in", "2980_out", "1.23_in", "1.23_out"])
def test_the_tolerance_is_relative(value, holds):
    chunks = (TENQ,) if 2900 < value < 3000 else (EX991,)
    score = grade(fakea.cites("p1", *chunks, value=value))
    want = (1.0, "") if holds else (0.0, "number_mismatch")
    assert (score.value, reasons(score) if not holds else "") == want, (
        f"p1 cites {list(chunks)} with value {value}: score {score.value} ({score.explanation!r}); expected "
        f"{want[0]}: the tolerance is analyze.REL_TOL of the larger of the two numbers, not a fixed amount")


@pytest.mark.parametrize("chunks, value", [
    ((UNSEEN,), None),
    ((EX991, UNSEEN), 701.0),  # one of two not retrieved, though the value is in the other
    ((EX991, UNSEEN), 750.0),  # both faults: not_retrieved is the reason
    ((RECALL.rsplit("#", 1)[0] + "#1",), 2026.0),  # the retrieved filing's other chunk: a chunk id, not a filing
    (("src_0001", UNSEEN), 701.0),  # a SOURCES row beside an unseen chunk: the chunk is what is checked
], ids=["unseen", "one_of_two_unseen", "unseen_and_wrong", "sibling_chunk", "sources_row_and_unseen"])
@pytest.mark.parametrize("after_recorded", [False, True], ids=["alone", "after_recorded"])
def test_citing_a_chunk_that_was_not_retrieved_is_not_retrieved(chunks, value, after_recorded):
    score = grade(fakea.cites("p1", *chunks, value=value), after_recorded=after_recorded)
    assert (score.value, reasons(score)) == (0.0, "not_retrieved"), (
        f"p1 cites {list(chunks)} with value {value!r}: score {score.value} ({score.explanation!r}); expected 0.0 "
        f"with an explanation starting `not_retrieved`: {chunks[-1]} is not among the passages (a citation names a "
        f"chunk, not a filing), and a claim fails for that before its value is looked at"
        f"{', whatever the 12 recorded claims before it say' if after_recorded else ''}")


def test_only_claims_citing_a_chunk_id_are_graded():
    uncited = [fakea.cites("u1", "src_98651de31e6271aa", value=101.4), fakea.cites("u2"), fakea.cites("u3", value=5.0),
               {**fakea.cites("u4", value=5.0), "source_ids": None}, {**fakea.cites("u5"), "source_ids": [5]}]
    del uncited[2]["source_ids"]
    score = grade(*uncited, fakea.cites("p1", EX991, value=701.0), after_recorded=True)
    assert score.value == 1.0, (
        f"score {score.value} ({score.explanation!r}) on {fakea.describe(uncited)}; p1: 701.0 <- [{EX991}]; expected "
        f"1.0: only p1 cites a chunk id, so only p1 is graded; a claim citing a SOURCES row, nothing, or no list is not")


def test_a_claim_is_graded_whatever_its_tag():
    inference = fakea.cites("p1", UNSEEN) | {"tag": "inference"}
    score = grade(inference)
    assert (score.value, reasons(score)) == (0.0, "not_retrieved"), (
        f"p1 is tagged 'inference' and cites [{UNSEEN}]: score {score.value} ({score.explanation!r}); expected 0.0 "
        f"with `not_retrieved`: a claim is graded for citing a chunk id, whatever its tag; the tag is not this "
        f"grader's business")


def test_the_number_is_looked_for_in_the_passage_not_in_the_claim():
    score = grade(fakea.cites("p1", EX991, value=750.0, text="Net income was 750 million"))
    assert (score.value, reasons(score)) == (0.0, "number_mismatch"), (
        f"p1 cites [{EX991}] with value 750.0 and says 'Net income was 750 million': score {score.value} "
        f"({score.explanation!r}); expected 0.0 with `number_mismatch`: the value is looked for in the cited passage, "
        f"never in the claim's own text, which is what the citation is meant to back")


def test_the_score_is_the_share_with_the_sorted_reasons_first():
    holds, wrong, unseen = (fakea.cites("p1", EX991, value=701.0), fakea.cites("p2", EX991, value=750.0),
                            fakea.cites("p3", UNSEEN))
    for after_recorded, order in [(False, (holds, wrong, unseen)), (False, (wrong, unseen, holds)),
                                  (False, (unseen, holds, wrong)), (True, (holds, wrong, unseen))]:
        score = grade(*order, after_recorded=after_recorded)
        assert (score.value, reasons(score)) == (pytest.approx(1 / 3), "not_retrieved, number_mismatch"), (
            f"score {score.value} ({score.explanation!r}) on {fakea.describe(list(order))}"
            f"{' after the 12 recorded claims' if after_recorded else ''}; expected 1/3 with the explanation starting "
            f"`not_retrieved, number_mismatch`: one of the three graded claims holds, whatever the order of the claims "
            f"and whatever else the reply claims; the distinct reasons, sorted")
    score = grade(wrong, fakea.cites("p4", RECALL, value=701.0), holds, fakea.cites("p5", TENQ, value=2980.0))
    assert (score.value, reasons(score)) == (0.5, "number_mismatch"), (
        f"score {score.value} ({score.explanation!r}); expected 0.5 with `number_mismatch` once: two of four hold")


def test_one_claim_counts_once_whatever_it_gets_wrong():
    both = fakea.cites("p1", EX991, UNSEEN, value=750.0)
    score = grade(both, fakea.cites("p2", EX991, value=701.0))
    assert (score.value, reasons(score)) == (0.5, "not_retrieved"), (
        f"score {score.value} ({score.explanation!r}); expected 0.5 with `not_retrieved`: p1 cites an unseen chunk "
        f"and a wrong value, and still fails once; one of two claims holds")
