"""`tr check <id>` ends on the grader scores the run file stores for the analysis's reply, read back, never re-graded.
A real `tr analyze` writes each run file, with every request answered by tr_days_fixture.py: nothing here touches the
network."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from gigai_core.run import RUN_LINE, ScoreLine
from gigai_core.score import ScoreRecord

import tr_days_fixture as fx
from tradingresearch import cli

FAKE_AN = "sk-ant-fake-0000"


@pytest.fixture
def tr(tmp_path, monkeypatch):
    """A fake Anthropic key, Yahoo bars and a tmp data dir."""
    path = tmp_path / "test.env"
    path.write_text(f"ANTHROPIC_API_KEY={FAKE_AN}\n")
    monkeypatch.setenv("TR_ENV_FILE", str(path))
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_BARS_SOURCE", "yahoo")
    monkeypatch.delenv("TR_PROVIDER", raising=False)
    monkeypatch.setattr(fx, "MISSING", set())
    monkeypatch.setattr(fx, "STATUSES", [])
    monkeypatch.setattr(fx, "REQUESTS", [])
    fx.install(monkeypatch.setattr)


def tr_out(capsys, *argv):
    """`tr ...`: (stdout lines, exit code or message, or None when it returned)."""
    try:
        cli.main(list(argv))
        code = None
    except SystemExit as stop:
        code = stop.code
    return capsys.readouterr().out.splitlines(), code


def analyzed(capsys) -> tuple[str, Path]:
    """`tr analyze AAPL --session 2026-11-16`: the analysis id and its run file."""
    lines, code = tr_out(capsys, "analyze", "AAPL", "--session", "2026-11-16")
    assert code is None
    analysis_id = lines[0].split()[1]
    run_path = Path(next(line for line in lines if line.startswith("run="))[4:])
    return analysis_id, run_path


def edit_run(run_path: Path, keep, add=()) -> None:
    """Rewrite the run file: drop the score lines `keep` refuses (or edit them in place), then append records `add`."""
    lines = [json.loads(raw) for raw in run_path.read_text().splitlines()]
    kept = [line if line["kind"] != "score" else keep(line) for line in lines]
    body = "".join(json.dumps(line) + "\n" for line in kept if line is not None)
    body += "".join(RUN_LINE.dump_json(ScoreLine(score=record)).decode() + "\n" for record in add)
    run_path.write_text(body)


def record(trace_id: str, **fields) -> ScoreRecord:
    return ScoreRecord(score_id=f"score_{fields['grader_id']}", trace_id=trace_id, recorded_at=datetime.now(UTC),
                       **{"grader_version": "1", "value": 1.0, **fields})


def trace_of(lines) -> str:
    return lines[0].rsplit("trace=", 1)[1]


def test_the_stored_code_score_is_printed_after_the_claims(tr, capsys, monkeypatch):
    two = fx.claims

    def eleven(prompt):  # 8 claims that pass and 3 with a number in their text
        ok, bad = two(prompt)["claims"]
        return {"claims": [{**(ok if i < 8 else bad), "id": f"c{i + 1}"} for i in range(11)]}

    monkeypatch.setattr(fx, "claims", eleven)
    analysis_id, _ = analyzed(capsys)
    lines, code = tr_out(capsys, "check", analysis_id)
    assert code is None
    assert lines[-2:] == [
        "kept 8, rejected 3",
        "score  claims_valid v2  kind=code  0.727 (8/11)  first reason: number_in_text  judge: none (code grader)",
    ]


def test_the_claim_lines_are_unchanged_and_the_score_comes_last(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, code = tr_out(capsys, "check", analysis_id)
    [source_id] = {line.split()[1] for line in lines if line.startswith("    src:")}
    close = lines[2].rsplit("value=", 1)[1]
    assert code is None
    assert lines == [
        f"{analysis_id}  AAPL 2026-11-16  prompt=analyze-1  run={run_path.stem}  trace={trace_of(lines)}",
        "c1 [fact] ok",
        f"    text: Close was {{value}} USD.  value={close}",
        f"    src:  {source_id} close = {close}",
        "c2 [fact] REJECTED number_in_text: Close was 999 USD.",
        f"    text: Close was 999 USD.  value={close}",
        f"    src:  {source_id} close = {close}",
        "kept 1, rejected 1",
        "score  claims_valid v2  kind=code  0.500 (1/2)  first reason: number_in_text  judge: none (code grader)",
    ]


def test_a_value_that_does_not_reconcile_with_the_claims_has_no_fraction(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    edit_run(run_path, lambda line: {**line, "score": {**line["score"], "value": 0.6}})
    lines, _ = tr_out(capsys, "check", analysis_id)
    assert lines[-1] == "score  claims_valid v2  kind=code  0.600  first reason: number_in_text  judge: none (code grader)"


def test_a_judge_record_prints_its_model_and_spans(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, _ = tr_out(capsys, "check", analysis_id)
    judge = record(trace_of(lines), grader_id="faithful", kind="model", value=0.8, explanation="cites the close row",
                   judge_model="anthropic/claude-haiku-4-5", judge_span_ids=("span_a", "span_b"))
    edit_run(run_path, lambda line: line, [judge])
    lines, code = tr_out(capsys, "check", analysis_id)
    assert code is None
    assert lines[-2].startswith("score  claims_valid v2  kind=code  0.500 (1/2)")
    assert lines[-1] == ("score  faithful v1  kind=model  0.800  explanation: cites the close row  "
                         "judge: model=anthropic/claude-haiku-4-5 spans=span_a,span_b")


def test_a_human_record_names_no_judge(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, _ = tr_out(capsys, "check", analysis_id)
    edit_run(run_path, lambda line: None, [record(trace_of(lines), grader_id="review", kind="human", value=0.5)])
    lines, _ = tr_out(capsys, "check", analysis_id)
    assert lines[-2:] == ["kept 1, rejected 1", "score  review v1  kind=human  0.500  judge: none (human grader)"]


def test_only_the_claims_valid_grader_gets_a_fraction(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, _ = tr_out(capsys, "check", analysis_id)
    judge = record(trace_of(lines), grader_id="faithful", kind="model", value=0.5,  # 1 of the 2 claims, by value
                   judge_model="anthropic/claude-haiku-4-5", judge_span_ids=("span_a",))
    edit_run(run_path, lambda line: line, [judge])
    lines, _ = tr_out(capsys, "check", analysis_id)
    assert lines[-2].startswith("score  claims_valid v2  kind=code  0.500 (1/2)  ")
    assert lines[-1] == "score  faithful v1  kind=model  0.500  judge: model=anthropic/claude-haiku-4-5 spans=span_a"


def test_a_claims_valid_record_that_is_not_code_gets_neither_fraction_nor_first_reason(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, _ = tr_out(capsys, "check", analysis_id)
    review = record(trace_of(lines), grader_id="claims_valid", kind="human", value=0.5, explanation="a, b")
    edit_run(run_path, lambda line: None, [review])
    lines, _ = tr_out(capsys, "check", analysis_id)
    assert lines[-1] == "score  claims_valid v1  kind=human  0.500  explanation: a, b  judge: none (human grader)"


def test_a_score_for_another_reply_is_not_shown(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    edit_run(run_path, lambda line: None, [record("trace_other", grader_id="review", kind="human")])
    lines, code = tr_out(capsys, "check", analysis_id)
    assert code is None
    assert lines[-2:] == ["kept 1, rejected 1", "score  none stored for this analysis"]


def test_no_stored_score_is_one_line_after_the_claims(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    edit_run(run_path, lambda line: None)
    lines, code = tr_out(capsys, "check", analysis_id)
    assert code is None
    assert lines[1:3] == ["c1 [fact] ok", "    text: Close was {value} USD.  value=" + lines[2].rsplit("value=", 1)[1]]
    assert lines[-2:] == ["kept 1, rejected 1", "score  none stored for this analysis"]


def test_a_missing_run_file_is_the_header_and_one_line(tr, capsys):
    analysis_id, run_path = analyzed(capsys)
    lines, _ = tr_out(capsys, "check", analysis_id)
    run_path.unlink()
    after, code = tr_out(capsys, "check", analysis_id)
    assert code is None
    assert after == [lines[0], f"run file {run_path.stem} not found, no claims or score to show"]
