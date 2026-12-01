"""Observe for the week-9 labs: what your export makes of the lab's invented scorecards, what `tr report
--export` does with them, what your release check says about an invented repo, and what the shipped code and your
records say for lab w9l3's replays ($0, no network, no call).

    python labs/w9/tools/observe.py export   # w9l1: the invented cards through your report.export, then
                                             #       `tr report --include-pre-live --export` in a scratch data dir
    python labs/w9/tools/observe.py release  # w9l2.1-2: your ci/release_check.py on the invented shown repo, then
                                             #          one break per check
    python labs/w9/tools/observe.py release --fresh-clone  # w9l2.3: your check_fresh_clone with every step printed,
                                                           #        not run
    python labs/w9/tools/observe.py learn    # w9l3.1: `tr learn --status` and `--decide rc_1` on each invented journal
    python labs/w9/tools/observe.py readme   # w9l3.2: your README's [architecture] and [setup] entries, as the code
                                             #         reads them, and your release check's README lines
    python labs/w9/tools/observe.py writeup  # w9l3.3: the export's numbers per card, then your [writeup] table

`export` loads labs/w9/data/cards.json (the shown dataset; its `since` is the stream's first session) and, card by
card, prints the lines `tr report` prints for it (the shipped render_card) and under them the numbers your
report.export publishes for it, key by key, floats shown to 4 places (the file holds them unrounded). A card with
no graded trade is listed as left out, with its printed line. Then every string in the document (only arms and
horizons belong there), the first lines of your report.export_text and whether a second call gives the same bytes.

Then it runs `tr report --include-pre-live --export <scratch>/scorecards.json` in-process, against an empty scratch
journal (TR_DATA_DIR and TR_ENV_FILE in a temporary directory) with report.card and report.arms_shown serving the same
invented cards: the last line the command printed, a second run without --force (its exit status and stderr; the
file must be untouched) and a third with --force (the file's bytes against the first run's). The scratch directory
is deleted afterwards.

`release` builds the shown repo of labs/w9/data/repo.json with git in a scratch folder (tools/repos.py) and calls
each check of your CHECKS on it, one `ok|FAIL <check>: <detail>` line each. Then it breaks one thing per check, in a
fresh copy each time, and prints that check's line: a LICENSE that starts `Apache License`, README.md without
`CC BY-NC 4.0`, without the disclaimer, a .gitignore without `.idea/`, a committed data-dev/x, a committed
secret-shaped string (never printed; it is built from pieces in repos.py) and APCA_API_KEY_ID moved out of the
reader setup.

`release --fresh-clone` replaces your module's `run` with a stand-in that prints each step (command, folder, and
for the uv steps what the environment holds) and runs nothing. It calls your check_fresh_clone twice, once with
every step passing and once with `uv sync` exiting 2, and says whether the temp folder is gone after each; then it
calls your main with --fresh-clone and shows whether it prints a fresh_clone line.

`learn` reads labs/w9/data/journal.json (five invented journals of the rule change rc_1, the shown set) and, per
journal, prints the day it is read on and whether day 60 has closed, then the lines `tr learn --status` and `tr learn
--decide rc_1` print for it (the shipped pair_lines, adopt.decide_pairs, adopt.mde_lines; the head line is shortened,
and its `[pending]` is the stored label, not a decision). Nothing is written anywhere.

`readme` reads the ```toml blocks of README.md with fields.read, then prints daily.Steps' field order, whether each
box's command parses in the shipped `tr` and whether its module exists and is called by the command's handler, whether
each part's files exist, whether each free entry's handler reaches providers.make_provider when the line leaves its
optional flags off (and whether the command has --dry-run), and the README lines of your ci/release_check.py
(licences, disclaimer, setup).

`writeup` prints labs/w9/data/scorecards.json (the week-9 export of the invented cards in cards.json) card by card,
floats to 4 places, then the [writeup] table of docs/writeup.md as fields.read gives it.

Exits 0 in every mode: it shows what your code does, the exercise's check decides. A function still raising
NotImplementedError, or a ci/release_check.py not written yet, is shown as not written yet. The offline guard
(tools/offline.py) is installed before anything else is imported; a guarded call something tried is named in a
`note:` line at the end.
"""

from __future__ import annotations

import contextlib
import dataclasses
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402

offline.install()  # before the shipped code is imported
import cards as data  # noqa: E402
import repos  # noqa: E402

from tradingresearch import report  # noqa: E402
from tradingresearch.cli import main as tr_main  # noqa: E402


def rounded(value):
    """`value` with every float rounded to 4 places, for reading; the export itself is not rounded."""
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, dict):
        return {k: rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [rounded(v) for v in value]
    return value


def strings(value, found: list[str]) -> list[str]:
    """Every string value anywhere in `value` (keys are the schema's words and are not listed)."""
    if isinstance(value, dict):
        for item in value.values():
            strings(item, found)
    elif isinstance(value, (list, tuple)):
        for item in value:
            strings(item, found)
    elif isinstance(value, str) and value not in found:
        found.append(value)
    return found


def export_part() -> None:
    since, card_list = data.load("cards")
    print(f"== report.export over labs/w9/data/cards.json ({len(card_list)} cards, since {since}) ==")
    if not hasattr(report, "export"):  # the week-9-start file, before the w9l1.1 stub is copied in
        print("report.export: not written yet (no export in src/tradingresearch/report.py; w9l1.1 adds it)")
        return
    try:
        doc = report.export(card_list, since)
    except NotImplementedError as e:
        print(f"report.export: not written yet ({e})")
        return
    entries = {(e.get("arm"), e.get("horizon")): e for e in doc.get("arms", []) if isinstance(e, dict)}
    for c in card_list:
        lines = report.render_card(c)
        if not c.trades:
            print(f"\n{c.arm} {c.horizon}: left out ({lines[-1].strip()})")
            continue
        print(f"\n{c.arm} {c.horizon}: {len(c.trades)} graded trades; the card prints:")
        for line in lines:
            print(f"    | {line}")
        e = entries.get((c.arm, c.horizon))
        if e is None:
            print("  your export: no entry for this card")
            continue
        print("  your export:")
        for key in sorted(e):
            if key not in ("arm", "horizon"):
                print(f"    {key}: {json.dumps(rounded(e[key]), default=str)}")
    extra = [k for k in entries if k not in {(c.arm, c.horizon) for c in card_list if c.trades}]
    if extra:
        print(f"\nentries for cards with no graded trade: {', '.join(f'{a} {h}' for a, h in extra)}")
    print(f"\ntop level: schema {doc.get('schema')!r}, stream_from {doc.get('stream_from')!r}")
    print(f"strings in the entries: {strings(doc.get('arms', []), [])}")
    try:
        text = report.export_text(card_list, since)
    except NotImplementedError as e:
        print(f"report.export_text: not written yet ({e})")
        return
    except (TypeError, ValueError) as e:
        print(f"report.export_text raised {type(e).__name__}: {e}")
        return
    head = text.splitlines()[:6]
    print(f"report.export_text: {len(text)} characters, {text.count(chr(10))} lines, ends {text[-3:]!r}; first lines:")
    for line in head:
        print(f"    | {line}")
    print(f"a second call gives the same bytes: {'yes' if report.export_text(card_list, since) == text else 'NO'}")


def run(argv: list[str], scratch: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            tr_main(["report", *argv])
        except SystemExit as stop:
            code = stop.code if isinstance(stop.code, int) else 1
    return code, out.getvalue().replace(scratch, "<scratch>"), err.getvalue().replace(scratch, "<scratch>")


def command_part() -> None:
    print("\n== tr report --include-pre-live --export <scratch>/scorecards.json (the same invented cards) ==")
    saved = {name: getattr(report, name) for name in ("card", "arms_shown")}
    env = {k: os.environ.get(k) for k in ("TR_DATA_DIR", "TR_ENV_FILE")}
    with tempfile.TemporaryDirectory() as scratch:
        os.environ["TR_DATA_DIR"] = str(Path(scratch) / "data")
        os.environ["TR_ENV_FILE"] = str(Path(scratch) / "none.env")
        for name, fn in data.stand_in(data.load("cards")[1]).items():
            setattr(report, name, fn)
        path = Path(scratch) / "scorecards.json"
        argv = ["--include-pre-live", "--export", str(path)]
        try:
            code, out, err = run(argv, scratch)
            if code == 2 and "unrecognized arguments" in err:
                print("tr report rejects --export (exit 2, unrecognized arguments): not written yet (w9l1.2)")
                return
            last = out.splitlines()[-1] if out.strip() else "(nothing printed)"
            print(f"first run: exit {code}; last line: {last}")
            if err.strip():
                print(f"  stderr: {err.strip()}")
            first = path.read_bytes() if path.exists() else None
            print(f"  file: {'%d bytes' % len(first) if first is not None else 'not written'}")
            if first is None:
                return
            code, out, err = run(argv, scratch)
            print(f"second run, no --force: exit {code}, stdout {len(out.splitlines())} lines, stderr {err.strip()!r}; "
                  f"file {'untouched' if path.read_bytes() == first else 'CHANGED'}")
            path.write_text("an earlier export\n")
            code, out, err = run([*argv, "--force"], scratch)
            same = path.read_bytes() == first
            print(f"third run, --force over an older file: exit {code}; file byte-identical to the first run: "
                  f"{'yes' if same else 'NO'}")
        except NotImplementedError as e:
            print(f"tr report --export reached report.export_text: not written yet ({e})")
        finally:
            for name, fn in saved.items():
                setattr(report, name, fn)
            for k, v in env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def export_mode(extra: list[str]) -> None:
    export_part()
    command_part()


ROOT = Path(__file__).resolve().parents[3]
UNSET = ("TR_PROVIDER", "TR_ENV_FILE", "VIRTUAL_ENV")
LATER = {"secrets": "w9l2.2", "readme_setup": "w9l2.2"}
BREAKS = [  # (check, what is broken, repos.build keyword arguments); one fresh copy of the shown repo each
    ("license", "LICENSE starts `Apache License`", {"files": {"LICENSE": "Apache License\nVersion 2.0\n"}}),
    ("readme_licences", "README.md says CC BY 4.0, not CC BY-NC 4.0", {"edits": ("no_cc",)}),
    ("disclaimer", "README.md without its `Not financial advice` sentence", {"edits": ("no_disclaimer",)}),
    ("gitignore", ".gitignore without its `.idea/` line", {"edits": ("no_idea",)}),
    ("tracked_data", "data-dev/x committed", {"files": {"data-dev/x": "scratch\n"}}),
    ("secrets", "a secret-shaped sk_or_key string committed on line 2 of src/fakeco/settings.py",
     {"files": {"src/fakeco/settings.py": f'"""Settings."""\nKEY = "{repos.secret("sk_or_key", 3)}"\n'}}),
    ("readme_setup", "APCA_API_KEY_ID moved from the reader setup to a later section",
     {"edits": ("apca_in_a_later_section",)}),
]


def release_module():
    path = ROOT / "ci" / "release_check.py"
    if not path.exists():
        print("ci/release_check.py: not written yet (w9l2.1 starts it)")
        return None
    sys.path.insert(0, str(path.parent))
    try:
        return importlib.import_module("release_check")
    except Exception as e:  # a syntax or import error in the file being written
        print(f"ci/release_check.py does not import: {type(e).__name__}: {e}")
        return None


def verdict(name: str, check, root: Path, hide: str) -> str:
    """The line main prints for one check, or why there is none."""
    try:
        ok, detail = check(root)
    except NotImplementedError as e:
        return f"{name}: not written yet ({e})"
    except (Exception, SystemExit) as e:
        return f"{name}: raised {type(e).__name__}: {e}".replace(hide, "<scratch>")
    return f"{'ok' if ok else 'FAIL'} {name}: {detail}".replace(hide, "<scratch>")


def checks_part(rc, scratch: Path) -> None:
    checks = getattr(rc, "CHECKS", {})
    print("== your CHECKS on the shown repo (labs/w9/data/repo.json, committed with git in a scratch folder) ==")
    repo = repos.build(scratch / "shown", "shown")
    for name, check in checks.items():
        print(verdict(name, check, repo.root, str(scratch)))
    print("\n== one break per check, each in a fresh copy of the shown repo ==")
    for i, (name, what, kwargs) in enumerate(BREAKS):
        check = checks.get(name)
        if check is None:
            print(f"{what}\n  {name}: not in CHECKS yet ({LATER.get(name, 'w9l2.1')})")
            continue
        repo = repos.build(scratch / f"break-{i}", "shown", **kwargs)
        print(f"{what}\n  {verdict(name, check, repo.root, str(scratch))}")


class Steps:
    """Stands in for release_check.run: prints each step and runs nothing; a step starting `fail` exits 2."""

    def __init__(self, root: Path, fail: list[str] | None = None):
        self.root, self.fail, self.temp, self.n = str(root), fail, None, 0

    def show(self, text: str) -> str:
        text = text.replace(self.root, "<repo>")
        return text.replace(self.temp, "<temp>") if self.temp else text

    def __call__(self, cmd, cwd=None, env=None):
        cmd = [str(c) for c in cmd]
        if self.temp is None and cmd[:2] == ["git", "clone"]:
            dest = Path(cmd[-1])
            self.temp = str(dest if dest.exists() else dest.parent)
        self.n += 1
        print(self.show(f"  step {self.n}: {' '.join(cmd)}   (in {cwd})"))
        if cmd[:1] == ["uv"] and env is not None:
            still = [k for k in UNSET if k in env]
            unset = f"{', '.join(still)} still set" if still else f"{', '.join(UNSET)} unset"
            print(self.show(f"          TR_DATA_DIR={env.get('TR_DATA_DIR', '(not set)')}; {unset}"))
        if self.fail and cmd[:len(self.fail)] == self.fail:
            print("          exits 2: error: the lockfile at uv.lock needs to be updated")
            return subprocess.CompletedProcess(cmd, 2, "Resolved 40 packages\n",
                                               "error: the lockfile at uv.lock needs to be updated\n")
        return subprocess.CompletedProcess(cmd, 0, "", "")


def fresh_part(rc, scratch: Path) -> None:
    print("== your check_fresh_clone on the shown repo: every step printed, none run ==")
    check = getattr(rc, "check_fresh_clone", None)
    if check is None:
        print("check_fresh_clone: not written yet (w9l2.3)")
        return
    repo = repos.build(scratch / "shown", "shown")
    saved_run, saved_env = getattr(rc, "run", None), {k: os.environ.get(k) for k in UNSET}
    os.environ.update({k: "set-by-observe" for k in UNSET})  # so you can see the steps run without them
    try:
        for title, fail in (("every step passing", None), ("`uv sync --frozen` exiting 2", ["uv", "sync"])):
            print(f"\n-- {title}; TR_PROVIDER, TR_ENV_FILE and VIRTUAL_ENV are set in this process --")
            steps = Steps(repo.root, fail)
            rc.run = steps
            line = verdict("fresh_clone", check, repo.root, str(scratch))
            print(steps.show(line))
            if line.startswith("fresh_clone: not written yet"):
                return
            if steps.temp:
                print(f"  temp folder after the run: {'STILL THERE' if Path(steps.temp).exists() else 'gone'}")
        print("\n-- your main with --fresh-clone, every step passing (the step lines hidden) --")
        steps = Steps(repo.root)
        rc.run = steps
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                code = rc.main(["--fresh-clone"], root=repo.root)
        except SystemExit as stop:
            print(f"main rejects --fresh-clone (exit {stop.code}): not written yet (w9l2.3)")
            return
        except NotImplementedError as e:
            print(f"main reached a check that is not written yet ({e})")
            return
        found = [ln for ln in out.getvalue().splitlines() if ln.startswith(("ok fresh_clone", "FAIL fresh_clone"))]
        shown = steps.show(found[0]) if found else "none (w9l2.3 registers the check under --fresh-clone)"
        print(f"  {steps.n} steps went through run; fresh_clone line: {shown}; exit {code}")
    finally:
        if saved_run is not None:
            rc.run = saved_run
        for k, v in saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def release_mode(extra: list[str]) -> None:
    rc = release_module()
    if rc is None:
        return
    with tempfile.TemporaryDirectory(prefix="w9-observe-") as tmp, repos.isolated(Path(tmp) / "home"):
        (fresh_part if "--fresh-clone" in extra else checks_part)(rc, Path(tmp))


def learn_mode(extra: list[str]) -> None:
    import derive
    from tradingresearch import adopt
    from tradingresearch.commands import learn

    print(f"rule: {adopt.RULE}")
    for letter, journal in derive.journals().items():
        pairs = derive.pairs(journal)
        today = date.fromisoformat(journal["today"])
        closed = adopt.day60_reached(today)
        d = adopt.decide_pairs(pairs, closed)
        print(f"\n== journal {letter}: read on {today}; day 60 is {adopt.DAY_60} ({'closed' if closed else 'open'}); "
              f"{len(pairs.sessions)} paired sessions in the journal ==")
        print("-- tr learn --status --")
        print(f"{STORED} [pending] short: an invented rule change (lab replay)")
        print(*learn.pair_lines(pairs, d), f"  the rule today: {d.status} ({d.reason})", *adopt.mde_lines(pairs),
              sep="\n")
        print(f"-- tr learn --decide {STORED} --")
        print(f"{STORED}: pending, {d.reason}; nothing written" if d.status == "pending" else
              f"{STORED}: {d.status} ({d.reason}); written to the journal, final")


STORED = "rc_1"


def readme_mode(extra: list[str]) -> None:
    import derive
    import fields

    path = ROOT / "README.md"
    found, why = fields.read(path.read_text()) if path.exists() else ({}, "not there")
    if why:
        print(f"README.md: {why}")
    arch = found.get("architecture") if isinstance(found.get("architecture"), dict) else {}
    setup = found.get("setup") if isinstance(found.get("setup"), dict) else {}
    from tradingresearch import daily

    print(f"daily.Steps, in field order: {', '.join(f.name for f in dataclasses.fields(daily.Steps))}")
    print("== your architecture.box entries ==")
    for box in arch.get("box", []) if isinstance(arch.get("box"), list) else []:
        command, module = str(box.get("command", "")), str(box.get("module", ""))
        words = command.split()
        parser, whynot = derive.leaf(words[1:]) if words[:1] == ["tr"] else (None, "does not start with `tr`")
        reached = sorted(derive.reach(parser)) if parser is not None else []
        calls = ", ".join(reached[:8]) + (", ..." if len(reached) > 8 else "")
        where = "does not exist" if not (ROOT / module).is_file() else (
            "exists" + ("" if parser is None else ", called by the command's handler" if module in reached
                        else f", not among the modules the command's handler calls (it calls: {calls or 'none'})"))
        print(f"  {command!r}: {'parses' if parser else whynot}; module {module!r} {where}")
    print("== your architecture.part entries ==")
    for part in arch.get("part", []) if isinstance(arch.get("part"), list) else []:
        for key in ("module", "adr"):
            value = str(part.get(key, ""))
            print(f"  {key} {value!r}: {'exists' if value and (ROOT / value).is_file() else 'does not exist'}")
    print("== your [setup] free entries ==")
    for entry in setup.get("free", []) if isinstance(setup.get("free"), list) else []:
        words = str(entry).split()
        dry = words[-1:] == ["--dry-run"]
        parser, whynot = derive.leaf(words[1:len(words) - dry]) if words[:1] == ["tr"] else (None, "does not start "
                                                                                               "with `tr`")
        if parser is None:
            print(f"  {entry!r}: {whynot}")
            continue
        func = derive.handler(parser)
        print(f"  {entry!r}: handler {func.__module__}.{func.__name__} "
              f"{'reaches' if derive.builds_provider(func, derive.opt_in(parser)) else 'never reaches'} "
              f"providers.make_provider; "
              f"{'accepts' if derive.accepts(parser, '--dry-run') else 'has no'} --dry-run")
    rc = release_module()
    if rc is not None:
        print("== your ci/release_check.py on this README ==")
        for name in ("check_readme_licences", "check_disclaimer", "check_readme_setup"):
            print(f"  {verdict(name, getattr(rc, name, None), ROOT, str(ROOT))}")


def interval(ci) -> str:
    return "insufficient" if ci is None else f"[{ci[0]:.4f}, {ci[1]:.4f}]"


def writeup_mode(extra: list[str]) -> None:
    import derive
    import fields

    doc = derive.export()
    print(f"== data/scorecards.json: the export of the invented cards, stream from {doc['stream_from']} ==")
    for e in doc["arms"]:
        w, m = e["win_rate"], e["mean_r_net"]
        mde = "none" if e["mde"] is None else f"{e['mde']['mde_r']:.4f} R"
        print(f"{e['arm']} {e['horizon']}: n {e['n']}; win rate {w['p']:.4f} ({w['k']} of {w['n']}), 95% Wilson "
              f"{interval(w['ci95'])}; mean r_net {m['value']:+.4f} R, 95% bootstrap {interval(m['ci95'])} over "
              f"{m['clusters']} sessions; states {json.dumps(e['states'], sort_keys=True)}; MDE {mde}")
    path = ROOT / "docs" / "writeup.md"
    print("== your [writeup] table, as fields.read gives it ==")
    if not path.exists():
        print("docs/writeup.md: not written yet")
        return
    found, why = fields.read(path.read_text())
    print(why or json.dumps(found.get("writeup"), indent=1, sort_keys=True))


MODES = {"export": export_mode, "release": release_mode, "learn": learn_mode, "readme": readme_mode,
         "writeup": writeup_mode}
OPTIONS = {"export": (), "release": ("--fresh-clone",), "learn": (), "readme": (), "writeup": ()}


def main() -> int:
    mode, extra = (sys.argv[1] if len(sys.argv) > 1 else ""), sys.argv[2:]
    if mode not in MODES or any(arg not in OPTIONS[mode] for arg in extra):
        print("usage: python labs/w9/tools/observe.py export | release [--fresh-clone] | learn | readme | writeup")
        return 2
    MODES[mode](extra)
    if offline.HITS:
        print(f"note: your code tried {', '.join(dict.fromkeys(offline.HITS))}: blocked, the week-9 labs open no "
              f"connection and start no process other than a local git command")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
