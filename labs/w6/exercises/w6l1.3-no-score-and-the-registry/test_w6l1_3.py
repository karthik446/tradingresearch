"""w6l1.3 no score, and the registry: a reply with no graded claim (the recorded one: 12 claims, none citing a
passage), with no claims list, or that did not parse gets no score: `grade` raises CannotGrade with a message starting
`no_claims`. An arm without retrieval has no "passages" in `expected`, so every cited chunk is `not_retrieved` there.
The class is registered under the id `citation_accuracy` as a code grader: evals.GRADERS holds it, evals.graders builds
it from its name as an experiment arm does, and retrieval.evaluate.citation_grader() finds it.
"""

import sys
from pathlib import Path

import pytest
from gigai_core.graders.protocol import CannotGrade

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import evals  # noqa: E402
from tradingresearch.retrieval import evaluate  # noqa: E402

GRADER = "citation_accuracy"
EX991, UNSEEN = fakea.EX991, fakea.UNSEEN


def grader():
    assert GRADER in evals.GRADERS, (
        f"evals.GRADERS has no {GRADER!r}: {sorted(evals.GRADERS)}; expected CitationAccuracy registered under its id "
        f"with the decorator every grader in evals.py carries")
    return evals.CitationAccuracy()


def grade(parsed, parse_status: str = "ok", view: dict | None = None):
    try:
        return grader().grade(fakea.sample_of(parsed, parse_status), fakea.expected() if view is None else view)
    except NotImplementedError as exc:
        raise AssertionError(f"grade raised NotImplementedError on {fakea.describe(parsed)}: {exc}") from None


def no_score(parsed, parse_status: str = "ok") -> str:
    """The CannotGrade message grade raises on the reply; a returned Score fails the test."""
    try:
        score = grade(parsed, parse_status)
    except CannotGrade as exc:
        return str(exc)
    raise AssertionError(f"grade returned {score!r} on {fakea.describe(parsed)} (parse_status {parse_status!r}); "
                         f"expected CannotGrade: no graded claim, or a reply that did not parse, is no score, never 1.0 "
                         f"and never 0.0")


def test_the_registered_code_grader():
    cls = evals.GRADERS.get(GRADER)
    assert cls is evals.CitationAccuracy, f"evals.GRADERS[{GRADER!r}] is {cls!r}; expected CitationAccuracy"
    [built] = evals.graders([GRADER])
    kind, version = getattr(built, "kind", None), getattr(built, "version", None)
    assert (built.id, kind) == (GRADER, "code"), (
        f"evals.graders([{GRADER!r}]) built id {built.id!r} of kind {kind!r}; expected ({GRADER!r}, 'code'): a grader "
        f"carries id, kind and version")
    assert isinstance(version, str) and version, f"version {version!r}; expected a string like '1'"
    assert evaluate.citation_grader() is evals.CitationAccuracy, (
        f"retrieval.evaluate.citation_grader() returned {evaluate.citation_grader()!r}; expected CitationAccuracy")


@pytest.mark.parametrize("parsed, parse_status", [
    (None, "not_json"),
    ({"claims": []}, "ok"),
    ({}, "ok"),
    ({"claims": "none"}, "ok"),
    ("recorded", "ok"),
    ([fakea.cites("p1", EX991, value=701.0)], "ok"),
], ids=["not_parsed", "no_claims", "no_claims_key", "claims_not_a_list", "recorded", "a_list_not_an_object"])
def test_nothing_to_grade_is_no_score(parsed, parse_status):
    parsed = fakea.recorded() if parsed == "recorded" else parsed
    message = no_score(parsed, parse_status)
    assert message.startswith("no_claims"), (
        f"CannotGrade({message!r}) on {fakea.describe(parsed)}; expected a message starting `no_claims`")


def test_a_reply_that_did_not_parse_is_no_score_whatever_output_parsed_holds():
    parsed = {"claims": [fakea.cites("p1", EX991, value=701.0)]}
    message = no_score(parsed, "not_json")
    assert message.startswith("no_claims"), (
        f"CannotGrade({message!r}) with parse_status 'not_json'; expected `no_claims...`: parse_status decides, not "
        f"what output_parsed happens to hold")


@pytest.mark.parametrize("view", ["bare", "empty"], ids=["no_passages_key", "empty_passages"])
def test_an_arm_without_passages_finds_every_cited_chunk_not_retrieved(view):
    expected = fakea.bare_expected() if view == "bare" else fakea.expected() | {"passages": {}}
    score = grade({"claims": [fakea.cites("p1", EX991, value=701.0), fakea.cites("p2", UNSEEN)]}, view=expected)
    assert (score.value, (score.explanation or "").split(":")[0]) == (0.0, "not_retrieved"), (
        f"score {score.value} ({score.explanation!r}) with passages {expected.get('passages', '(no key)')!r}; expected "
        f"0.0 with `not_retrieved`: the none arm retrieved nothing, so no cited chunk can be among its passages")


def test_the_recorded_reply_in_the_none_arm_is_no_score_too():
    try:
        score = grade(fakea.recorded(), view=fakea.bare_expected())
    except CannotGrade as exc:
        assert str(exc).startswith("no_claims"), f"CannotGrade({str(exc)!r}); expected a message starting `no_claims`"
        return
    raise AssertionError(f"grade returned {score!r} on the recorded reply in the none arm (no passages); expected "
                         f"CannotGrade `no_claims...`: none of its 12 claims cites a chunk, so there is nothing to "
                         f"grade, and an arm that retrieved nothing does not turn that into a 0.0")


def test_the_grader_still_scores_the_cases_of_w6l1_2():
    [built] = evals.graders([GRADER])
    holds = built.grade(fakea.sample_of({"claims": fakea.recorded()["claims"] + [fakea.cites("p1", EX991, value=703.0)]}),
                        fakea.expected())
    assert holds.value == 1.0, f"score {holds.value} ({holds.explanation!r}); expected 1.0 for 703 against $701"
    share = built.grade(fakea.sample_of({"claims": [fakea.cites("p1", EX991, value=701.0),
                                                    fakea.cites("p2", EX991, value=750.0), fakea.cites("p3", UNSEEN)]}),
                        fakea.expected())
    assert (share.value, (share.explanation or "").split(":")[0]) == (pytest.approx(1 / 3), "not_retrieved, number_mismatch"), (
        f"score {share.value} ({share.explanation!r}); expected 1/3 with `not_retrieved, number_mismatch` first")
