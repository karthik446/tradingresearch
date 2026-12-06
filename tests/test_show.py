"""`tr show` on a stored analysis: header, snapshot line, every claim in order with the model's own id and its resolved
sources, the counts; a drop arm's hidden rows; a retrieval arm's passage; the run file missing or not holding the
trace; an unknown id. Built on real journals and run files from fakes (test_masking, test_retrieval_analyze). $0."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest
from test_masking import PAIR, keyed, pair_prompts, pinned_tokens, reply, run_pair, served, ten  # noqa: F401
from test_retrieval_analyze import cited_arm
from test_week4 import prices

from tradingresearch import experiment, journal
from tradingresearch.commands.check import cmd_check
from tradingresearch.commands.show import cmd_show, shown_text
from tradingresearch.records import Analysis
from tradingresearch.retrieval import store

CLOSE = "src_98651de31e6271aa"  # c1 of the recorded FAKEA reply cites the close row first


def args(tmp_path, analysis_id: str):
    return SimpleNamespace(analysis_id=analysis_id), SimpleNamespace(db_path=tmp_path / "journal.db", data_dir=tmp_path)


def shown(tmp_path, analysis_id: str, capsys) -> str:
    cmd_show(*args(tmp_path, analysis_id))
    return capsys.readouterr().out


def fakea(conn, run_id: str) -> Analysis:
    (analysis_id,) = conn.execute("SELECT analysis_id FROM analysis WHERE json_extract(body, '$.run_id') = ? "
                                  "AND json_extract(body, '$.ticker') = 'FAKEA'", (run_id,)).fetchone()
    return journal.get(conn, Analysis, analysis_id)


@pytest.fixture
def pair(tmp_path, pinned_tokens):  # noqa: F811
    """FAKEA's analysis on each arm of the drop pair: the full arm keeps c1-c6 and c12 (c3 the inference), the
    no-edgar arm rejects c12."""
    _, conn, results = run_pair(tmp_path, [])
    return [fakea(conn, result.run.record.run_id) for result in results]


@pytest.fixture
def stored(pair):
    return pair[0]


def test_show_prints_the_header_the_snapshot_every_claim_in_order_and_the_counts(tmp_path, capsys, stored):
    a = stored
    out = shown(tmp_path, a.analysis_id, capsys)
    lines = out.splitlines()
    for field in (a.analysis_id, a.ticker, str(a.session), a.created_at.isoformat(), f"arm={a.arm}",
                  f"prompt={a.prompt_version}", f"model={a.model}", f"run={a.run_id}", f"trace={a.sample_trace_id}",
                  f"context_tokens={a.context_tokens}", f"route={a.provider_route}", f"terms={a.terms_class}"):
        assert field in "\n".join(lines[:3]), field
    assert lines[3].startswith(f"snapshot: regime={a.snapshot.regime}  ")
    assert "close=101.4 USD" in lines[3] and "rsi_14=61.3 index" in lines[3]
    assert "not found" not in out and "drop arm" not in out

    assert [c.tag for c in a.claims] == ["fact", "fact", "inference", "fact", "fact", "fact", "fact"]
    raw = ("c1", "c2", "c3", "c4", "c5", "c6", "c12")
    starts = [out.index(f"\n{c.claim_id} ({r}) [{c.tag:<9}] ") for c, r in zip(a.claims, raw, strict=True)]
    assert starts == sorted(starts), "claims print in stored order"
    c1, c2, c3, _, c5, c6, _ = a.claims
    assert f"\n{c1.claim_id} (c1) [fact     ] FAKEA closed at 101.4 USD on 2026-11-13, above its sma_200.\n" in out
    assert f"\n{c5.claim_id} (c5) [fact     ] The rsi_14 is 61.3 index, a moderately" in out
    assert f"\n{c6.claim_id} (c6) [fact     ] Relative volume was 1.45 x, so volume" in out
    assert f"\n    src:  {CLOSE} close = 101.4 USD\n" in out
    assert c3.derived_from == (c1.claim_id, c2.claim_id) and c3.steps
    assert (f"\n{c3.claim_id} (c3) [inference] {c3.text}\n    from: {c1.claim_id} (c1), {c2.claim_id} (c2)\n"
            f"    steps: {c3.steps}\n") in out
    assert out.endswith("7 claims: facts 6, inferences 1, opinions 0\n")


@pytest.mark.parametrize(("text", "unit", "expected"), [
    ("Close was {value}.", "USD", "Close was 101.4 USD."),
    ("Close was {value} USD.", "USD", "Close was 101.4 USD."),
    ("Close was USD {value}.", "USD", "Close was USD 101.4."),
    ("Close was ${value}.", "USD", "Close was $101.4."),
    ("A {value} and B {value}.", "USD", "A 101.4 USD and B {value}."),
    ("A {value} and B {value}.", None, "A 101.4 and B {value}."),
    ("Close was {value}.", None, "Close was 101.4."),
    ("Close is above the average.", "USD", "Close is above the average."),
])
def test_only_the_first_placeholder_is_filled_and_a_written_unit_is_not_repeated(stored, text, unit, expected):
    assert shown_text(stored.claims[0].model_copy(update={"text": text, "unit": unit})) == expected


def test_a_value_less_claim_keeps_its_text(stored):
    assert shown_text(stored.claims[0].model_copy(update={"text": "Close {value}.", "value": None})) == "Close {value}."


def test_raw_ids_stay_right_when_a_middle_claim_was_rejected(tmp_path, capsys, pinned_tokens):  # noqa: F811
    """c2 is rejected (a number its source does not hold), so the stored claims are c1, c4, c5, c7, c6: the inference
    c7 names c4 and c5 in its steps, and show prints c4 second with its raw id, not as `c2`."""
    c1, c2, _, c4, c5, c6, _ = json.loads(reply()["choices"][0]["message"]["content"])["claims"]
    c7 = dict(id="c7", tag="inference", text="The close is near its range high on firm momentum.", value=None,
              unit=None, source_ids=[], derived_from=["c4", "c5"], steps="c4 puts the close by the high_20; c5 is firm.")
    raw = reply()
    raw["choices"][0]["message"]["content"] = json.dumps({"claims": [c1, {**c2, "value": 999.0}, c4, c5, c7, c6]})
    (tmp_path / "pair.toml").write_text(PAIR)
    config = experiment.load(tmp_path / "pair.toml")
    full, masked = pair_prompts()
    conn = journal.connect(tmp_path / "journal.db")
    results = experiment.run_arms(conn, config, ten(), keyed({p: served(raw, "Google") for p in full + masked}, []),
                                  prices(), tmp_path)
    a = fakea(conn, results[0].run.record.run_id)
    assert [c.text for c in a.claims] == [c1["text"], c4["text"], c5["text"], c7["text"], c6["text"]]

    out = shown(tmp_path, a.analysis_id, capsys)
    lines = out.splitlines()
    second = next(i for i, line in enumerate(lines) if line.startswith(a.claims[1].claim_id))
    assert lines[second] == f"{a.claims[1].claim_id} (c4) [fact     ] The high_20 is 102.1 USD. The close is just below " \
                            "it, and the pivot high at the same price is the nearest resistance."
    stored_c4, stored_c5 = a.claims[1].claim_id, a.claims[2].claim_id
    assert (f"\n{a.claims[3].claim_id} (c7) [inference] {c7['text']}\n    from: {stored_c4} (c4), {stored_c5} (c5)\n"
            f"    steps: {c7['steps']}\n") in out
    assert " (c2) " not in out


def test_a_drop_arms_analysis_prints_tr_checks_hidden_rows_line(tmp_path, capsys, pair):
    _, dropped = pair
    out = shown(tmp_path, dropped.analysis_id, capsys)
    cmd_check(*args(tmp_path, dropped.analysis_id))
    hidden_line = capsys.readouterr().out.splitlines()[1]
    assert hidden_line.startswith("drop arm: ") and hidden_line.endswith("rows not shown to the model (edgar)")
    assert out.splitlines()[4] == hidden_line
    assert out.endswith(f"{len(dropped.claims)} claims: facts 5, inferences 1, opinions 0\n")


@pytest.mark.usefixtures("pinned_tokens")
def test_a_retrieval_arms_passage_citation_prints_as_a_passage(tmp_path, capsys):
    config, top, _, provider = cited_arm(tmp_path)
    conn = journal.connect(tmp_path / "journal.db")
    experiment.run_arms(conn, config, ten(), provider, prices(), tmp_path)
    (row,) = [row for row in store.rows(conn) if row["ticker"] == "FAKEA"]
    out = shown(tmp_path, row["analysis_id"], capsys)
    assert f"\n    src:  {top.chunk_id} passage\n" in out


def test_without_the_run_file_the_claims_keep_raw_source_ids_and_exit_0(tmp_path, capsys, stored):
    a = stored
    (tmp_path / "runs" / f"{a.run_id}.jsonl").unlink()
    out = shown(tmp_path, a.analysis_id, capsys)
    lines = out.splitlines()
    assert lines[3].startswith(f"snapshot (fixed list): regime={a.snapshot.regime}  close=101.4 USD")
    assert lines[4] == f"run file not found: {tmp_path / 'runs' / f'{a.run_id}.jsonl'} (sources shown as raw ids)"
    assert f"\n    src:  {CLOSE}\n" in out and " = " not in out.split("\n", 5)[5]
    for c in a.claims:
        assert f"\n{c.claim_id} [{c.tag:<9}] " in out
    assert out.endswith("7 claims: facts 6, inferences 1, opinions 0\n")


def test_a_run_file_without_the_trace_is_read_as_missing(tmp_path, capsys, pair):
    a, other = pair
    path = tmp_path / "runs" / f"{a.run_id}.jsonl"
    shutil.copy(tmp_path / "runs" / f"{other.run_id}.jsonl", path)
    out = shown(tmp_path, a.analysis_id, capsys)
    assert out.splitlines()[4] == f"trace {a.sample_trace_id} not in {path} (sources shown as raw ids)"
    assert f"\n    src:  {CLOSE}\n" in out and " (c1) " not in out
    assert out.endswith("7 claims: facts 6, inferences 1, opinions 0\n")


def test_an_unknown_id_exits_non_zero_naming_the_id_without_a_traceback(tmp_path, capsys, stored):
    with pytest.raises(SystemExit) as exit_:
        shown(tmp_path, "an_does_not_exist", capsys)
    assert exit_.value.code == f"no analysis an_does_not_exist in {tmp_path / 'journal.db'}"

    done = subprocess.run([sys.executable, "-c", "from tradingresearch.cli import main; main()", "show",
                           "an_does_not_exist"], capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "TR_DATA_DIR": str(tmp_path),
                               "TR_ENV_FILE": str(tmp_path / "absent.env"), "TR_LEDGER": str(tmp_path / "l.jsonl")})
    assert done.returncode == 1
    assert done.stderr == f"no analysis an_does_not_exist in {tmp_path / 'journal.db'}\n"
    assert "Traceback" not in done.stderr and done.stdout == ""


def test_an_empty_data_dir_is_an_unknown_id_and_creates_no_journal(tmp_path, capsys):
    with pytest.raises(SystemExit, match="no analysis an_x in "):
        shown(tmp_path, "an_x", capsys)
    assert not (tmp_path / "journal.db").exists()
