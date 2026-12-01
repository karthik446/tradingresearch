"""Lab w9l3.2: the README's reference architecture and reader setup, their claims in typed tables checked against the code.

README.md gains a Reference architecture, a Reader setup, Licences and a Disclaimer. The prose is for a reader and is not
graded. The claims sit in two ```toml tables: [architecture] (the evening's boxes, each a `tr` command and the module
doing its work, and parts with their ADR) and [setup] (the provider keys, the judge's key, commands that cost nothing,
whether anything places orders). Each is compared with the shipped code (labs/w9/tools/derive.py): the parser `tr`
builds, the modules a command's handler calls, providers.KEYS, the judge's model and whether a command's handler reaches
providers.make_provider.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path, PurePosixPath

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "tools"))
import derive  # noqa: E402
import fields  # noqa: E402

ROOT = HERE.parents[4]
README = ROOT / "README.md"
ARCHITECTURE = {"box": fields.LIST, "part": fields.LIST}
BOX = {"command": fields.STR, "module": fields.STR}
PART = {"module": fields.STR, "adr": fields.STR}
SETUP = {"provider_keys": fields.TABLE, "judge_key": fields.STR, "free": fields.LIST, "places_orders": fields.BOOL}
MIN_FREE = 3
PACKAGE = "src/tradingresearch/"
SHOWN = 8


def must(ok: bool, message: str) -> None:
    """A plain AssertionError: pytest's rewritten `assert` would print the expected value beside the message."""
    if not ok:
        raise AssertionError(message)


def tables() -> dict:
    must(README.exists(), "no README.md at the repo root")
    found, why = fields.read(README.read_text())
    must(why is None, f"README.md: {why}; the [architecture] and [setup] tables go in ```toml blocks")
    return found


def items(table: dict, key: str, schema: dict) -> list[dict]:
    for n, item in enumerate(table[key], 1):
        problems = fields.check(f"architecture.{key} {n}", item, schema)
        must(not problems, "; ".join(problems) + f" ([[architecture.{key}]] number {n}, counting from 1)")
    return table[key]


def repo_path(path: str) -> str | None:
    """`path` as a repo-relative path, `./` and doubled slashes folded; None when absolute or holding `..`."""
    pure = PurePosixPath(path)
    return None if pure.is_absolute() or ".." in pure.parts else pure.as_posix()


def exact_file(path: str) -> bool:
    """`path` is a file with each name spelled as its folder lists it: `is_file()` alone matches any case on macOS,
    and a wrong-case path breaks on Linux and in the README's links."""
    here = ROOT
    for name in PurePosixPath(path).parts:
        if not here.is_dir() or name not in os.listdir(here):
            return False
        here = here / name
    return here.is_file()


def shown(modules: set[str]) -> str:
    """The modules a handler calls, short: paths under the package without its prefix, at most SHOWN of them."""
    names = sorted(m.removeprefix(PACKAGE) for m in modules)
    return ", ".join(names[:SHOWN]) + (", ..." if len(names) > SHOWN else "")


def typed(command: str) -> list[str]:
    """A command's words, a leading `uv run` dropped: the chapter types `uv run tr screen`, the same command."""
    parts = command.split()
    return parts[2:] if parts[:2] == ["uv", "run"] else parts


def words(command: str) -> list[str]:
    parts = typed(command)
    return parts[1:] if parts[:1] == ["tr"] else [command]


@pytest.mark.lab
def test_the_boxes_are_the_evening_in_order() -> None:
    arch = tables().get("architecture")
    problems = fields.check("architecture", arch, ARCHITECTURE)
    must(not problems, "; ".join(problems))
    boxes = items(arch, "box", BOX)
    names = []
    for box in boxes:
        parser, why = derive.leaf(words(box["command"]))
        must(parser is not None, f"[[architecture.box]] command {box['command']!r}: {why}; a box is a `tr` command "
             "as you would type it, `tr <command>` or `tr <command> <subcommand>`, flags left out")
        names.append(words(box["command"])[0])
    must(names == derive.evening(), f"the boxes run {' -> '.join(names) or 'nowhere'}, which is not the evening: the "
         "steps of `tr daily` that are commands, in the order daily.Steps holds them, then the report and the playbook "
         "update; a box missing, added or swapped breaks the order (a screen -> thesis -> analyze run would write a "
         "thesis before its analysis)")
    for box in boxes:
        module = repo_path(box["module"])
        must(module is not None and (ROOT / module).is_file(), f"[[architecture.box]] {box['command']!r}: module "
             f"{box['module']!r} does not exist; a module is a repo-relative path such as src/tradingresearch/journal.py")
        parser, _ = derive.leaf(words(box["command"]))
        calls = derive.reach(parser)
        must(module in calls, f"[[architecture.box]] {box['command']!r}: {box['module']!r} is not among "
             "the modules whose functions the command's handler calls; the box's module is the one doing its work, "
             "not the command's own file under src/tradingresearch/commands/, the journal most commands open, or a "
             "module the file only imports (a `tr report` box drawn over the alpaca client would be a box the code "
             f"never runs); the handler calls functions of these modules under {PACKAGE}: {shown(calls) or 'none'}")


@pytest.mark.lab
def test_each_part_has_its_module_and_its_adr() -> None:
    arch = tables().get("architecture")
    problems = fields.check("architecture", arch, ARCHITECTURE)
    must(not problems, "; ".join(problems))
    parts = items(arch, "part", PART)
    must(len(parts) >= 1, "[architecture] has no [[architecture.part]]; name at least one part with the ADR that "
         "decided it")
    for part in parts:
        module = repo_path(part["module"])
        must(module is not None and module.startswith(PACKAGE) and exact_file(module),
             f"[[architecture.part]] module {part['module']!r} is not a file of the package; a part is a module under "
             f"{PACKAGE}, written as a repo-relative path with each name spelled as the folder spells it")
        adr = repo_path(part["adr"])
        must(adr is not None and PurePosixPath(adr).parent.as_posix() == "docs/adr" and exact_file(adr),
             f"[[architecture.part]] adr {part['adr']!r} is not a file under docs/adr/; the ADRs are numbered with "
             "gaps and their names are matched as the folder spells them, so check the folder for the one you cite")


def command_of(entry: str) -> str:
    """A free entry's command: the words after `tr`, a trailing --dry-run dropped (a dry run is the same command)."""
    parts = typed(entry)
    return " ".join(parts[:-1] if parts[-1:] == ["--dry-run"] else parts)


def free_problem(entry: str) -> str | None:
    """Why `entry` is not a free entry, or None: a free entry is a command with no option but a trailing --dry-run."""
    parts = typed(entry)
    dry = parts[-1:] == ["--dry-run"]
    if parts[:1] != ["tr"]:
        return "it does not start with `tr`"
    rest = parts[1:len(parts) - dry]
    option = next((w for w in rest if w.startswith("-")), None)
    if option is not None:
        return (f"it holds the option `{option}`, which the check does not accept: a free entry is a command with no "
                "option but `--dry-run`")
    parser, why = derive.leaf(rest)
    if parser is None:
        return why
    if dry:
        return None if derive.accepts(parser, "--dry-run") else "the command has no --dry-run flag"
    if derive.builds_provider(derive.handler(parser), derive.opt_in(parser)):
        return ("it is not free; typed as written, with no option, its handler reaches providers.make_provider, so it "
                "makes paid model calls, and a paid command counts as free only with a --dry-run it accepts")
    return None


@pytest.mark.lab
def test_the_setup_matches_the_code() -> None:
    setup = tables().get("setup")
    problems = fields.check("setup", setup, SETUP)
    must(not problems, "; ".join(problems))
    keys = derive.provider_keys()
    must(setup["provider_keys"] == keys, f"[setup] `provider_keys` is {setup['provider_keys']!r}, which is not the "
         "providers `tr` can use, each with the .env variable holding its key (providers.KEYS): every provider, "
         "its name as TR_PROVIDER takes it, its variable spelled exactly")
    must(setup["judge_key"] == derive.judge_key(), f"[setup] `judge_key` is {setup['judge_key']!r}, which is not the "
         "key the P1 judge's calls need whatever TR_PROVIDER says: its model (evals.JUDGE_MODEL) is served by only one "
         "of the providers")
    free = setup["free"]
    must(all(isinstance(e, str) for e in free), "[setup] `free` holds something other than strings; each entry is a "
         "`tr` command as typed, such as \"tr usage\"")
    distinct = {command_of(e) for e in free}
    must(len(distinct) >= MIN_FREE, f"[setup] `free` names {len(distinct)} distinct commands (a command and its "
         f"--dry-run are one command); a reader with no provider key wants at least {MIN_FREE} that run without one")
    for entry in sorted({" ".join(e.split()) for e in free}):
        why = free_problem(entry)
        must(why is None, f"[setup] `free` lists {entry!r}: {why}")
    must(setup["places_orders"] == derive.places_orders(), f"[setup] `places_orders` is "
         f"{str(setup['places_orders']).lower()}; search the package for a broker's order endpoint or an order call: "
         "the repo reads bars and news, and the journal's trades are paper records it settles itself")
