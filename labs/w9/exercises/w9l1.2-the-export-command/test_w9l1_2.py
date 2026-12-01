"""w9l1.2 tr report --export PATH: the command prints the report unchanged, writes your report.export_text of the
cards it just printed to PATH and says so in one more line; an existing PATH is refused with exit status 2 and the
file untouched unless --force; `tr report --help` names both flags and equals tests/fixtures/help/report.txt.

Each case runs `tr report` in-process against an empty scratch journal (TR_DATA_DIR under pytest's tmp_path), with
report.card and report.arms_shown serving the lab's invented cards (labs/w9/tools/cards.py), so the command counts,
prints and exports them as it would a journal's. Your w9l1.1 export is the yardstick for the file's bytes.
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import cards as data  # noqa: E402

from tradingresearch import report, sessions  # noqa: E402
from tradingresearch.cli import main  # noqa: E402

HELP = Path(__file__).resolve().parents[4] / "tests" / "fixtures" / "help" / "report.txt"


@pytest.fixture
def scratch(tmp_path, monkeypatch):
    """An empty data dir and no env file: the real journal, empty, for everything the stand-in does not serve."""
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_ENV_FILE", str(tmp_path / "none.env"))
    return tmp_path


def serve(monkeypatch, name: str) -> list[report.Card]:
    """Serve dataset `name`'s cards to `tr report`; returns them in report order."""
    for attr, fn in data.stand_in(data.load(name)[1]).items():
        monkeypatch.setattr(report, attr, fn)
    return data.load(name)[1]


def tr(capsys, *argv: str) -> tuple[int, str, str]:
    """Run `tr report ARGV`: (exit status, stdout, stderr)."""
    capsys.readouterr()
    try:
        main(["report", *argv])
        code = 0
    except SystemExit as stop:
        code = stop.code if isinstance(stop.code, int) else 1
    out, err = capsys.readouterr()
    if code == 2 and "unrecognized arguments" in err:
        shown = " ".join(Path(a).name if "/" in a else a for a in argv)
        raise AssertionError(f"`tr report {shown}` was rejected with argparse's `unrecognized arguments`; expected "
                             f"--export to take a path (and --force to be a switch)")
    return code, out, err


def test_export_prints_the_report_and_one_line_more(scratch, monkeypatch, capsys):
    card_list = serve(monkeypatch, "cards")
    out = scratch / "scorecards.json"
    _, printed, _ = tr(capsys, "--include-pre-live")
    code, shown, err = tr(capsys, "--include-pre-live", "--export", str(out))
    assert code == 0 and out.exists(), (f"`tr report --include-pre-live --export {out.name}` exited {code} and wrote "
                                        f"{'a' if out.exists() else 'no'} file (stderr {err.strip()!r:.120}); "
                                        f"expected the export written to PATH")
    lines = shown.splitlines()
    assert "\n".join(lines[:-1]) + "\n" == printed, (
        f"with --export the report's lines differ from without it (last report line {lines[-2]!r:.80}); expected "
        f"the report unchanged and one line added after it")
    graded = sum(1 for c in card_list if c.trades)
    assert lines[-1] == f"exported {graded} graded scorecards (aggregates only) to {out}", (
        f"the added line is {lines[-1]!r:.160}; expected it to count the printed cards that have a graded trade "
        f"({graded} of the {len(card_list)} printed here) and name the path, in the page's words")
    assert out.read_text() == report.export_text(card_list, None), (
        f"{out.name} is not report.export_text of the printed cards with pre-live included (it starts "
        f"{out.read_text()[:60]!r}); expected your w9l1.1 text of exactly the cards the report printed, stream_from "
        f"null")


FILTERS = (  # dataset, the report's filter flags, the cards those flags print
    ("cards-hidden", ["--horizon", "short"], lambda c: c.horizon == "short"),
    ("cards-hidden", ["--arm", "challenger", "--horizon", "day"],
     lambda c: (c.arm, c.horizon) == ("challenger", "day")),
    ("cards", ["--arm", "champion"], lambda c: c.arm == "champion"),
)


def test_the_file_follows_the_report_filters(scratch, monkeypatch, capsys):
    for name, argv, keep in FILTERS:
        card_list = serve(monkeypatch, name)
        out = scratch / f"{name}-{'-'.join(a.strip('-') for a in argv)}.json"
        code, shown, err = tr(capsys, *argv, "--export", str(out))
        printed = [c for c in card_list if keep(c)]
        want = report.export_text(printed, sessions.FIRST_SESSION)
        text = out.read_text() if out.exists() else ""
        if code != 0 or text != want:
            doc = json.loads(text) if text.startswith("{") else {}
            got = [f"{e.get('arm')} {e.get('horizon')}" for e in doc.get("arms", [])]
            raise AssertionError(
                f"`tr report {' '.join(argv)} --export` exited {code} and wrote entries {got} with stream_from "
                f"{doc.get('stream_from')!r}; expected the export of the printed cards only "
                f"({[f'{c.arm} {c.horizon}' for c in printed if c.trades]}), stream_from the first live session as "
                f"the report counts from it")
        graded = sum(1 for c in printed if c.trades)
        assert shown.splitlines()[-1].startswith(f"exported {graded} graded"), (
            f"`tr report {' '.join(argv)} --export` ends {shown.splitlines()[-1]!r:.120}; expected the count of "
            f"the printed cards with a graded trade, {graded}")


@pytest.mark.parametrize("earlier", ("an earlier export\n", ""), ids=("a-file", "an-empty-file"))
def test_an_existing_file_is_refused_before_anything_is_printed(scratch, monkeypatch, capsys, earlier):
    serve(monkeypatch, "cards")
    out = scratch / "scorecards.json"
    out.write_text(earlier)
    code, shown, err = tr(capsys, "--export", str(out))
    kept = out.read_text() == earlier
    assert (code, shown, err, kept) == (2, "", f"refused: {out} exists; --force overwrites it\n", True), (
        f"over an existing {'' if earlier else 'empty '}{out.name}: exit {code}, stdout {shown[:60]!r}, stderr "
        f"{err[:100]!r}, file {'untouched' if kept else 'changed'}; expected exit status 2, nothing on stdout, one "
        f"refusal line on stderr naming the path and --force, and the file as it was")
    made = sorted(p.relative_to(scratch).as_posix() for p in (scratch / "data").rglob("*") if p.is_file())
    assert not made, (f"the refused run created {', '.join(made)} under TR_DATA_DIR; expected the disk left as it "
                      f"was: a refused run opens no journal")


def test_a_relative_path_is_written_where_tr_runs(scratch, monkeypatch, capsys):
    serve(monkeypatch, "cards")
    here = scratch / "elsewhere"  # neither the data folder nor its parent
    here.mkdir()
    monkeypatch.chdir(here)
    code, shown, err = tr(capsys, "--export", "scorecards.json")
    out, last = here / "scorecards.json", (shown.splitlines() or [""])[-1]
    assert code == 0 and out.exists() and last.endswith(" to scorecards.json"), (
        f"`tr report --export scorecards.json` run in a folder that is not the data folder or its parent: exit "
        f"{code}, {'a' if out.exists() else 'no'} scorecards.json in that folder, last line {last!r:.120}; expected "
        f"the file in the folder tr runs in, named as given, as any command-line path")


def test_a_failed_write_fails_and_names_the_path(scratch, monkeypatch, capsys):
    serve(monkeypatch, "cards")
    out = scratch / "missing" / "scorecards.json"
    capsys.readouterr()
    code, raised = 0, ""
    try:
        main(["report", "--export", str(out)])
    except SystemExit as stop:  # a non-integer code is printed on stderr with exit status 1, as Python does
        code = stop.code if isinstance(stop.code, int) else int(stop.code is not None)
        raised = "" if stop.code is None or isinstance(stop.code, int) else str(stop.code)
    except Exception as exc:  # not caught: Python prints it on stderr and exits 1
        code, raised = 1, f"{type(exc).__name__}: {exc}"
    shown, err = capsys.readouterr()
    err += raised
    said = [line for line in shown.splitlines() if line.startswith("exported")]
    assert not said and code != 0 and str(out) in err, (
        f"`tr report --export missing/{out.name}` (no folder `missing`): exit {code}, "
        f"{'the line ' + repr(said[0])[:100] if said else 'no exported line'}, stderr {err.strip()[-160:]!r}; "
        f"expected no exported line, a non-zero exit and an error on stderr naming the path as given")


def test_force_overwrites_and_a_rerun_is_byte_identical(scratch, monkeypatch, capsys):
    card_list = serve(monkeypatch, "cards")
    out = scratch / "scorecards.json"
    out.write_text("an earlier export\n")
    code, shown, err = tr(capsys, "--export", str(out), "--force")
    first = out.read_text()
    assert code == 0 and first == report.export_text(card_list, sessions.FIRST_SESSION), (
        f"`tr report --export {out.name} --force` over an existing file: exit {code}, file starts {first[:40]!r}, "
        f"stderr {err.strip()!r:.100}; expected the file replaced by the export")
    tr(capsys, "--export", str(out), "--force")
    assert out.read_text() == first, ("a second `--export --force` on the same journal wrote other bytes; expected "
                                      "the same file, nothing in it that changes between runs")


def test_an_empty_journal_exports_an_empty_arms_list(scratch, capsys):
    out = scratch / "scorecards.json"
    code, shown, err = tr(capsys, "--export", str(out))
    want = report.export_text([], sessions.FIRST_SESSION)
    assert code == 0 and out.exists() and out.read_text() == want, (
        f"`tr report --export` on an empty journal: exit {code}, "
        f"{'file ' + repr(out.read_text()[:60]) if out.exists() else 'no file'}; expected the file written anyway, "
        f"its arms an empty list, so a reader sees there is nothing yet rather than nothing at all")
    assert shown.splitlines()[-1] == f'exported to {out}: no graded trades yet, "arms": []', (
        f"the last line is {shown.splitlines()[-1]!r:.120}; expected the page's line for an export with no graded "
        f"card, not a count of zero")


def test_the_help_names_both_flags_and_equals_the_fixture(monkeypatch, capsys):
    monkeypatch.setenv("COLUMNS", "80")  # the shipped help test's width
    monkeypatch.setenv("NO_COLOR", "1")
    with pytest.raises(SystemExit):
        main(["report", "--help"])
    shown = capsys.readouterr().out
    for flag in ("--export PATH", "--force"):
        assert flag in shown, f"`tr report --help` does not show {flag!r}; expected both new flags with a help line"
    fixture = HELP.read_text()
    assert shown == fixture, (
        f"`tr report --help` at 80 columns differs from tests/fixtures/help/report.txt (the fixture "
        f"{'names' if '--export PATH' in fixture else 'does not name'} --export PATH); expected the fixture to be "
        f"the help as printed: the shipped help test compares the two")
