"""`tr check <id>` ends with the score the run file stores for the analysis's sample, read back and never re-graded: a
code grader's kept/total and first rejection reason, a judge's model and spans, a human's mark, one line when no score
is stored, and one line when the run file is gone. Through the real CLI on the mock market of test_analyze_days. $0."""

import json
import re

import pytest
import test_analyze_days
from gigai_core import open_run, save_run
from gigai_core.score import ScoreRecord
from test_analyze_days import MONDAY, REPLY, market, stored  # noqa: F401  (market: fixture)

from tradingresearch.cli import main

CODE = "score  claims_valid v2  kind=code  0.727 (8/11)  first reason: number_in_text  judge: none (code grader)"


def eleven(prompt: str) -> dict:
    """Eight facts citing the first eight numeric SOURCES rows at their values (kept), two with a digit in the text and
    one citing no row (rejected): claims_valid 8/11, reasons number_in_text and unknown_source."""
    rows = [(m[1], float(m[2])) for m in re.finditer(r"^(\S+) \| \S+ \| (-?[0-9.]+) \| ", prompt, re.M)][:8]
    claims = [dict(id=f"c{n}", tag="fact", text="The value was {value}.", value=value, unit=None, source_ids=[sid],
                   derived_from=[], steps=None) for n, (sid, value) in enumerate(rows, 1)]
    claims += [dict(id=f"c{n}", tag="fact", text=f"It rose {n} percent.", value=None, unit=None, source_ids=[],
                    derived_from=[], steps=None) for n in (9, 10)]
    claims.append(dict(id="c11", tag="fact", text="The stock rose.", value=None, unit=None, source_ids=["no_such_row"],
                       derived_from=[], steps=None))
    body = json.loads(json.dumps(REPLY))
    body["choices"][0]["message"]["content"] = json.dumps({"claims": claims})
    return body


@pytest.fixture
def analyzed(market, monkeypatch, tmp_path, capsys):  # noqa: F811
    """One analysis of AAPL on Monday with the eleven-claim reply; its id and run file."""
    market()
    monkeypatch.setattr(test_analyze_days, "reply", eleven)
    main(["analyze", "AAPL", "--session", MONDAY.isoformat()])
    capsys.readouterr()
    a = stored(tmp_path / "data", MONDAY)
    return a.analysis_id, tmp_path / "data" / "runs" / f"{a.run_id}.jsonl"


def checked(analysis_id: str, capsys) -> list[str]:
    main(["check", analysis_id])
    return capsys.readouterr().out.splitlines()


def changed(path, **changes) -> ScoreRecord:
    """The run file's one stored score record with `changes` applied."""
    (score,) = open_run(path).scores
    return score.model_copy(update=changes)


def resave(path, *scores: ScoreRecord) -> None:
    """Rewrite the run file with exactly these score records."""
    run = open_run(path)
    path.unlink()
    save_run(run.model_copy(update={"scores": scores}), path, inputs_by_reference=False)


def test_the_code_graders_stored_score_follows_the_claims(analyzed, capsys):
    analysis_id, _ = analyzed
    out = checked(analysis_id, capsys)
    assert out[-1] == CODE
    assert out[-2] == "kept 8, rejected 3"
    assert [line.split(" ", 1)[1] for line in out if line.startswith("c")] == ["[fact] ok"] * 8 + [
        "[fact] REJECTED number_in_text: It rose 9 percent.", "[fact] REJECTED number_in_text: It rose 10 percent.",
        "[fact] REJECTED unknown_source: no_such_row"]


def test_no_stored_score_is_one_line_and_the_claim_lines_are_unchanged(analyzed, capsys):
    analysis_id, path = analyzed
    with_score = checked(analysis_id, capsys)
    resave(path)
    assert checked(analysis_id, capsys) == with_score[:-1] + ["score  none stored for this analysis"]


def test_a_value_that_is_not_a_share_of_the_claims_has_no_fraction(analyzed, capsys):
    analysis_id, path = analyzed
    resave(path, changed(path, value=0.7, explanation=None))  # 0.7 of 11 claims is 7.7: no kept/total reconciles
    assert checked(analysis_id, capsys)[-1] == "score  claims_valid v2  kind=code  0.700  judge: none (code grader)"


def test_a_judge_score_prints_its_model_and_spans(analyzed, capsys):
    analysis_id, path = analyzed
    resave(path, changed(path, grader_id="thesis_judge", grader_version="1", kind="model", value=0.4,
                         explanation="the thesis follows from c1, not c3", judge_model="openai/gpt-5.5",
                         judge_span_ids=("span_a", "span_b")))
    assert checked(analysis_id, capsys)[-1] == (
        "score  thesis_judge v1  kind=model  0.400  explanation: the thesis follows from c1, not c3  "
        "judge: model=openai/gpt-5.5 spans=span_a,span_b")


def test_a_human_score_names_no_judge_and_has_no_fraction(analyzed, capsys):
    """1.0 is 11/11 of the claims, but only the claims_valid grader counts claims: no fraction for a human mark."""
    analysis_id, path = analyzed
    resave(path, changed(path, grader_id="analyst_label", grader_version="1", kind="human", value=1.0,
                         explanation="agrees"))
    assert checked(analysis_id, capsys)[-1] == (
        "score  analyst_label v1  kind=human  1.000  explanation: agrees  judge: none (human grader)")


def test_a_score_of_another_trace_in_the_run_file_is_not_shown(analyzed, capsys):
    analysis_id, path = analyzed
    resave(path, changed(path), changed(path, score_id="score_other", trace_id="trace_other", grader_id="other"))
    out = checked(analysis_id, capsys)
    assert out[-1] == CODE
    assert not any(line.startswith("score  other") for line in out)


def test_a_missing_run_file_is_the_header_and_one_line(analyzed, capsys):
    analysis_id, path = analyzed
    header = checked(analysis_id, capsys)[0]
    path.unlink()
    assert checked(analysis_id, capsys) == [header, f"run file {path.stem} not found, no claims or score to show"]
