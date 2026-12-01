"""w8l3.1 the table filled from the run: every cell of docs/adr/ADR-011-*.md's routing table holds the number the
lab's replay printed for that arm and that row, read through the shipped code (`tr exp run` for the shares and the
drift, `tr usage --by arm` and `--by step` for the cost and the latencies), each arm's two run ids named under the
table and not in a cell. The same table against a second replay must fail: a table that held for any run holds
nothing. No call is made.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
RUN_ID = re.compile(r"\brun_[0-9a-f]{16}\b")
SHARE_ROWS = (fakea.GRADER, "thesis changed")


def record() -> str:
    text = fakea.adr_text()
    if text is None:
        pytest.fail("no docs/adr/ADR-011-*.md; expected the model-routing ADR, named ADR-011-<slug>.md")
    return text


def config() -> experiment.Config:
    try:
        return fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/routing.toml")
    pytest.fail(f"experiment.load refused {message}; the routing table's columns are the config's arms")


def replay(cfg: experiment.Config, hidden: bool = False) -> fakea.Replay:
    try:
        return fakea.replay(cfg, hidden)
    except SystemExit as refusal:
        pytest.fail(str(refusal))


def routing_table(text: str, cfg: experiment.Config) -> tuple[list[str], list[list[str]]]:
    names = {arm.name.lower() for arm in cfg.arms}
    found = fakea.table(text, names)
    assert found is not None, f"no table with a column per arm {sorted(names)}; the routing table of w8l2.2"
    return found


def cell(header: list[str], body: list[list[str]], row: str, column: str) -> str:
    cells = fakea.row(body, row)
    assert cells is not None, f"no {row} row in the routing table; the rows of w8l2.2 stay, their cells change"
    assert len(cells) == len(header), f"the {row} row has {len(cells)} cells under {len(header)} columns"
    return cells[header.index(column)]


def value(text: str) -> tuple[float, int] | None:
    """The first number in a cell and the decimals it is written to, a percent read as a share: `12.5%` -> (0.125, 3)."""
    found = NUMBER.search(text.replace("$", "").replace(",", ""))
    if found is None:
        return None
    number, decimals = float(found.group()), len(found.group().partition(".")[2])
    if text[found.end():].lstrip().startswith("%"):
        return number / 100, decimals + 2
    return number, decimals


def close(text: str, truth: float, least: int) -> bool:
    """`text` starts with `truth` written to at least `least` decimals, read to the digits it writes."""
    found = value(text)
    return found is not None and found[1] >= least and abs(found[0] - truth) <= 0.5 * 10 ** -found[1] + 1e-9


def must(ok: bool, message: str) -> None:
    """A plain AssertionError: pytest's rewritten `assert` would print the replay's number beside the message."""
    if not ok:
        raise AssertionError(message)


def check_shares(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """The all_claims_valid row is each arm's share, its interval (if written) the pair's; thesis changed is the drift."""
    header, body = routing_table(text, cfg)
    for role, name in run.names.items():
        found = cell(header, body, fakea.GRADER, name)
        must(close(found, run.mean(role), 3),
             f"{name}'s {fakea.GRADER} cell {found!r} is not that arm's share as the arm line of `tr exp run` prints it")
        if "[" in found:
            ci = run.metric(role).ci if role != "baseline" else None
            bounds = [b[0] for b in map(value, re.split(r",|;|\bto\b", found.partition("[")[2])) if b is not None]
            truth = (ci.lower, ci.upper) if ci else ()
            must(len(bounds) == 2 and all(abs(a - b) <= 0.0005 for a, b in zip(bounds, truth, strict=False)),
                 f"{name}'s interval {found!r} is not the compare block's CI of that arm against the baseline")
        found = cell(header, body, "thesis changed", name)
        if role == "baseline":
            must(found.lower() == "n/a" or close(found, 0.0, 0),
                 f"the baseline's thesis-changed cell {found!r}: nothing drifts against itself, n/a")
        else:
            must(close(found, run.drift(role).attack_success, 3),
                 f"{name}'s thesis-changed cell {found!r} is not the drift line's changed share for that arm")


def check_cost_and_latency(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """$ per ticker-day is the arm's cost over its items; p50 and p95 are the analyze step's, in the row's unit."""
    header, body = routing_table(text, cfg)
    for role, name in run.names.items():
        found = cell(header, body, "$ per ticker-day", name)
        must(close(found, run.arm_usage(role).usd_per_item, 3),
             f"{name}'s $ per ticker-day cell {found!r} is not the arm's `tr usage --by arm` cost over its items")
        step = run.step_usage(role, "analyze")
        for row, ms in (("p50", step.p50_ms), ("p95", step.p95_ms)):
            label = fakea.bare(fakea.row(body, row)[0]) if fakea.row(body, row) else ""
            found = cell(header, body, row, name)
            in_ms, in_s = close(found, ms, 0), close(found, ms / 1000, 1)
            must((in_ms and "(s)" not in label) or (in_s and "(ms)" not in label),
                 f"{name}'s {row} cell {found!r} is not the analyze step's {row} of `tr usage --by step` in the row's unit")


def check_run_ids(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """No cell waits; each arm's analysis and thesis run ids stand in a sentence after the arm's name, not in a cell."""
    header, body = routing_table(text, cfg)
    for cells in body:
        for found in cells[1:]:
            must(fakea.AWAITING not in found.lower(), f"{cells[0]}: a cell still waits for a run that has happened")
            must(not RUN_ID.search(found), f"{cells[0]}: a run id in a cell; the cell is the number, the id names its run")
    names = {name: re.compile(rf"(?<![\w/.-]){re.escape(name)}(?![\w/.-])", re.IGNORECASE) for name in run.names.values()}
    for role, name in run.names.items():
        for step in fakea.STEPS:
            run_id = run.run_id(role, step)
            at = text.find(run_id)
            must(at >= 0, f"{name}'s {step} run id is not in the record; a measured number needs the run it came from")
            sentence = max(text.rfind(stop, 0, at) for stop in (". ", ".\n", "\n\n"))
            owners = [n for n, pattern in names.items() if pattern.search(text, sentence + 1, at)]
            last = max(owners, key=lambda n: names[n].search(text, sentence + 1, at).start(), default=None)
            must(last == name, f"{name}'s {step} run id {run_id} follows {last or 'no arm name'}, not {name}")


def waits(cell: str) -> bool:
    """A judge cell still waiting or n/a, with backticks, bold or italics around it (`fakea.bare` keeps the underscores)."""
    return cell.lower().strip("`*_ ") in (fakea.AWAITING_RUN, "n/a")


def check_judge_table(text: str) -> None:
    """The judge table is not this run's: `tr grade --judge` has not run, so every judge table's cells wait or are n/a."""
    tables = fakea.tables_with(text, {"sync", "batch"})
    must(bool(tables), "no table with a `sync` and a `batch` column; the judge table of w8l2.2 stays in the record")
    for _, body in tables:
        for row in fakea.JUDGE_ROWS:
            cells = fakea.row(body, row)
            must(cells is not None, f"the judge table has no `{row}` row; it stays as w8l2.2 left it")
            for found in cells[1:]:
                must(waits(found),
                     f"the judge table's `{row}` cell {found!r}: the replay ran no `tr grade --judge`, so a number "
                     f"there is from no run, in this table or in any other with a `sync` and a `batch` column; "
                     f"the cell stays `{fakea.AWAITING_RUN}` (or n/a)")


@pytest.mark.lab
def test_the_shares_and_the_drift_are_the_run_s():
    check_shares(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_cost_and_the_latencies_are_the_usage_views_numbers():
    check_cost_and_latency(record(), config(), replay(config()))


@pytest.mark.lab
def test_no_cell_waits_and_each_arm_names_its_two_runs():
    check_run_ids(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_judge_table_still_waits():
    check_judge_table(record())


@pytest.mark.lab
def test_the_table_is_this_run_s_not_any_run_s():
    """A second replay (labs/w8/data/replay-hidden.json): the same cells must not pass against another run."""
    text, cfg = record(), config()
    for check in (check_shares, check_cost_and_latency, check_run_ids):
        with pytest.raises(AssertionError):
            check(text, cfg, replay(cfg, hidden=True))
