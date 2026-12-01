"""w8l2.2 the tables and the readings: the two tables of docs/adr/ADR-011-*.md in the shapes tests/test_week8.py
wants, every cell waiting for the run (a number before the run is a forecast dressed as a measurement); and the
readings, every backticked `tr ...` the ADR names run through the shipped `tr` parser, and every column a sentence
says a `tr usage --by <view>` view has (or lacks) checked against the columns that view prints over invented calls.
HTML comments are not read. No call is made.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402


def record() -> str:
    text = fakea.adr_text()
    if text is None:
        pytest.fail("no docs/adr/ADR-011-*.md; expected the model-routing ADR, named ADR-011-<slug>.md")
    return text


def config() -> experiment.Config:
    try:
        return fakea.capped(20, fakea.load)
    except SystemExit as refusal:  # one sentence for every refusal: the loader's, a TOML the parser rejects, a bare arm
        message = str(refusal)
    pytest.fail(f"experiment.load refused {message}; the routing table's columns are the config's arms")


def waiting_cells(header: list[str], body: list[list[str]], names: tuple[str, ...], word: str, na_ok) -> None:
    """Every table with these columns is read (a second, draft table after the waiting one is a table too)."""
    for name in names:
        cells = fakea.row(body, name)
        assert cells is not None, f"no table row for {name}; expected rows {names}, one reading each"
        assert len(cells) == len(header), f"the {name} row has {len(cells)} cells under {len(header)} columns"
        for column, cell in zip(header[1:], cells[1:]):
            if na_ok(name, column) and cell.lower() == "n/a":
                continue
            assert cell.lower() == word, (
                f"the {name} row's {column} cell reads {cell!r}; expected {word!r}: the run has not happened, and a "
                f"number written before it is a forecast dressed as a measurement")


def test_the_routing_table_has_a_column_per_arm_and_waits_for_the_run():
    text, loaded = record(), config()
    names = [arm.name.lower() for arm in loaded.arms]
    matches = fakea.tables_with(text, set(names))
    assert matches, f"no table with a column per arm {names}; expected the routing comparison table, one column each"
    base = names[0]
    for header, body in fakea.tables_with(text, set(names), any_of=True):  # a draft with some arm columns is one too
        missing = [name for name in names if name not in header[1:]]
        assert not missing, (
            f"a table with the arm column(s) {[column for column in header[1:] if column in names]} has none for "
            f"{missing}; every table with an arm's column is read as a routing table, so a draft that keeps only "
            f"some arms is one; expected one column per arm, every cell waiting for the run")
        extra = [column for column in header[1:] if column not in names]
        assert not extra, (f"the routing table has columns {extra} that are no arm of experiments/routing.toml "
                           f"{names}; expected one column per arm and no other")
        waiting_cells(header, body, fakea.ROUTING_ROWS, fakea.AWAITING,
                      lambda row, column: "thesis changed" in row and column == base)


def test_the_judge_table_has_sync_and_batch_and_leaves_the_batch_turnaround_unmeasured():
    text = record()
    matches = fakea.tables_with(text, {"sync", "batch"})
    assert matches, "no table with sync and batch columns; expected the judge table"
    for header, body in matches:
        waiting_cells(header, body, fakea.JUDGE_ROWS, fakea.AWAITING_RUN,
                      lambda row, column: "turnaround" in row and column == "batch")
        turnaround = fakea.row(body, "turnaround")
        assert turnaround[header.index("batch")].lower() == "n/a", (
            f"the turnaround row's batch cell reads {turnaround[header.index('batch')]!r}; expected n/a: a batch is "
            f"collected when it is complete, this run does not wait for one, so its turnaround stays unmeasured")


def test_every_tr_command_the_adr_names_parses():
    text = record()
    mentions = fakea.tr_mentions(text)
    assert mentions, "no backticked `tr ...` command in the ADR; expected the readings to name the commands"
    rejected = {m: fakea.parsed(m)[1] for m in mentions if fakea.parsed(m)[0] is None}
    assert not rejected, f"the shipped `tr` parser rejects {rejected}; expected every command the ADR names to parse"
    runs = [m for m in mentions if m.startswith("tr exp run") and "experiments/routing.toml" in m]
    assert runs, (f"commands named: {mentions}; expected `tr exp run experiments/routing.toml` among them, the run "
                  f"itself on the config's own path")
    views = [m for m in mentions if m.startswith("tr usage")]
    assert views, f"commands named: {mentions}; expected a `tr usage --by <view>` among them, where the $ and latency rows come from"


def test_every_column_claim_holds_against_the_view_it_names():
    text = record()
    readings = fakea.paragraph(text, "**Readings.**") or ""
    claims = fakea.column_claims(text)
    assert claims, (
        f"no sentence of the ADR says which column of a `tr usage --by <view>` a row is read from; expected the $ "
        f"per ticker-day and latency rows tied to a view and its column (readings: {readings[:160]!r})")
    wrong = []
    for view, column, present, sentence in claims:
        if view not in fakea.usage_views():
            wrong.append(f"`--by {view}` is no view (views: {', '.join(fakea.usage_views())}): {sentence!r}")
        elif (column in fakea.usage_columns(view)) != present:
            has = fakea.usage_columns(view)
            wrong.append(f"`tr usage --by {view}` {'has no' if present else 'has a'} `{column}` column (it prints "
                         f"{has}): {sentence!r}")
    assert not wrong, "column claims that do not hold: " + "; ".join(wrong) + "; expected each claim read off the view"
    assert "TODO(w8l2.2)" not in fakea.adr_paths()[0].read_text(), "the TODO(w8l2.2) comment is still in the file"
