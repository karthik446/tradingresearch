"""What lab w9l3's records are checked against, computed by the shipped code from the replays and the repo, never pinned.

- the decision (w9l3.1): `data/journal.json` (shown) and `journal-hidden.json` (hidden) hold five invented journals of
  the rule change rc_1 each; `decision(letter)` builds one into `adopt.SessionPairs` and decides it with
  `adopt.decide_pairs`, day 60 read by `adopt.day60_reached` on the journal's `today`.
- the architecture and setup (w9l3.2): the commands `cli.build_parser()` registers, the evening's order
  (`daily.Steps`), the package modules whose functions a command's handler calls, whether a handler reaches
  `providers.make_provider` with its opt-in options off, the provider keys and the judge's key.
- the write-up (w9l3.3): `data/scorecards.json` (shown) and `scorecards-hidden.json` (hidden), the week-9 export
  (`report.export_text`) of the invented cards in `cards.json` and `cards-hidden.json`.
"""

from __future__ import annotations

import argparse
import ast
import dataclasses
import functools
import importlib.util
import inspect
import json
import re
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
ROOT = Path(__file__).resolve().parents[3]
PKG = "tradingresearch"
# The evening's last two commands: `tr daily` runs Steps; the report and the playbook are read after it (chapter §2).
AFTER_DAILY = ("report", "learn")


# -- w9l3.1: the decision ---------------------------------------------------------------------------------------------


def journals(hidden: bool = False) -> dict:
    return json.loads((DATA / ("journal-hidden.json" if hidden else "journal.json")).read_text())["journals"]


def pairs(journal: dict):
    from tradingresearch import adopt

    rows = journal["sessions"]
    return adopt.SessionPairs(tuple(date.fromisoformat(r["session"]) for r in rows),
                              tuple(r["champion_r"] for r in rows), tuple(r["challenger_r"] for r in rows),
                              tuple(r["champion_p1"] for r in rows), tuple(r["challenger_p1"] for r in rows),
                              waiting=None)


def decision(letter: str, hidden: bool = False) -> dict:
    """The fields of the record for one journal, as the shipped rule gives them."""
    from tradingresearch import adopt

    journal = journals(hidden)[letter]
    today = date.fromisoformat(journal["today"])
    closed = adopt.day60_reached(today)
    d = adopt.decide_pairs(pairs(journal), closed)
    return {"status": d.status, "pairs": d.n_pairs, "n_planned": adopt.N_PLANNED,
            "delta_lower": d.delta_ci.ci.lower if d.delta_ci else None,
            "guard_lower": d.p1_guard_ci.ci.lower if d.p1_guard_ci else None,
            "day60_closed": closed, "written": d.status != "pending", "reason": d.reason}


# -- w9l3.2: the architecture and the setup ---------------------------------------------------------------------------


def subparsers(parser: argparse.ArgumentParser) -> dict[str, argparse.ArgumentParser]:
    action = next((a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None)
    return dict(action.choices) if action else {}


def commands() -> dict[str, argparse.ArgumentParser]:
    from tradingresearch import cli

    return subparsers(cli.build_parser())


def evening() -> list[str]:
    """The boxes in order: the `tr daily` steps that are commands, then the report and the playbook."""
    from tradingresearch import daily

    known = commands()
    return [f.name for f in dataclasses.fields(daily.Steps) if f.name in known] + list(AFTER_DAILY)


def leaf(words: list[str]) -> tuple[argparse.ArgumentParser | None, str]:
    """The parser of `tr <command> [<subcommand>]`, or (None, why not)."""
    known = commands()
    if not words or words[0] not in known:
        return None, f"`{' '.join(words[:1])}` is not a command `tr --help` lists"
    parser, rest = known[words[0]], words[1:]
    subs = subparsers(parser)
    if subs and not rest:
        return None, f"`tr {words[0]}` takes a subcommand ({', '.join(subs)})"
    if rest:
        if rest[0] not in subs:
            return None, f"`{rest[0]}` is not a subcommand of `tr {words[0]}`"
        parser, rest = subs[rest[0]], rest[1:]
    if rest:
        return None, f"`{' '.join(rest)}` follows the command; only a subcommand may"
    return parser, ""


def handler(parser: argparse.ArgumentParser):
    func = parser.get_default("func")
    if func is None:
        func = next(sub.get_default("func") for sub in subparsers(parser).values())
    return func


def accepts(parser: argparse.ArgumentParser, flag: str) -> bool:
    return any(flag in a.option_strings for a in parser._actions)


def _origin(name: str) -> Path:
    return Path(importlib.util.find_spec(name).origin).resolve()


def _called(func) -> set[str]:
    """The package modules whose functions a handler calls, the helpers of its own file followed; another command's
    file (commands/) is not one."""
    own = inspect.getmodule(func)
    defs = {n.name: n for n in ast.parse(inspect.getsource(own)).body if isinstance(n, ast.FunctionDef)}
    found, seen, todo = set(), set(), [func.__name__]
    while todo:
        name = todo.pop()
        if name in seen or name not in defs:
            continue
        seen.add(name)
        for call in (n for n in ast.walk(defs[name]) if isinstance(n, ast.Call)):
            f, target = call.func, None
            if isinstance(f, ast.Name):
                target = vars(own).get(f.id)
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                owner = vars(own).get(f.value.id)
                target = getattr(owner, f.attr, None) if inspect.ismodule(owner) else None
            if not inspect.isfunction(target):
                continue
            if target.__module__ == own.__name__:
                todo.append(target.__name__)
            elif target.__module__.startswith(PKG + ".") and not target.__module__.startswith(f"{PKG}.commands."):
                found.add(target.__module__)
    return found


@functools.cache
def _shared() -> frozenset[str]:
    """The plumbing: modules called by the handlers of more than half of the evening's commands (the journal)."""
    known = commands()
    calls = [_called(handler(known[name])) for name in evening()]
    return frozenset(m for m in set().union(*calls) if 2 * sum(m in c for c in calls) > len(calls))


def reach(command_parser: argparse.ArgumentParser) -> set[str]:
    """Repo-relative paths of the modules doing a command's work: the package modules whose functions its handler
    calls (its own file's helpers followed), less a command's file and the plumbing of `_shared`."""
    found = _called(handler(command_parser)) - _shared()
    return {_origin(n).relative_to(ROOT.resolve()).as_posix() for n in found}


def opt_in(parser: argparse.ArgumentParser) -> frozenset[str]:
    """The options a command line leaves off unless it types them: not required, default False or None."""
    return frozenset(a.dest for a in parser._actions
                     if a.option_strings and not a.required and a.default in (False, None))


def _truth(test: ast.expr, args: str, off: frozenset[str]) -> bool | None:
    """An `if` test on the handler's `args` with every option in `off` left off; None when it depends on more."""
    if isinstance(test, ast.Attribute) and isinstance(test.value, ast.Name) and test.value.id == args:
        return False if test.attr in off else None
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        value = _truth(test.operand, args, off)
        return None if value is None else not value
    if isinstance(test, ast.BoolOp):
        values = [_truth(v, args, off) for v in test.values]
        decides = isinstance(test.op, ast.Or)  # `or` is True at its first True part, `and` False at its first False
        if decides in values:
            return decides
        return (not decides) if all(v is (not decides) for v in values) else None
    return None


def _live(body: list[ast.stmt], args: str, off: frozenset[str]) -> list[ast.stmt]:
    """The statements of a handler's body that run with the options in `off` left off: an `if` on them keeps only the
    branch taken, and the statements after it go when that branch ends in a return or a raise."""
    kept = []
    for stmt in body:
        value = _truth(stmt.test, args, off) if isinstance(stmt, ast.If) else None
        if value is None:
            kept.append(stmt)
            continue
        branch = stmt.body if value else stmt.orelse
        kept += _live(branch, args, off)
        if branch and isinstance(branch[-1], (ast.Return, ast.Raise)):
            break
    return kept


def builds_provider(func, off: frozenset[str] = frozenset()) -> bool:
    """Whether a handler's code reaches `providers.make_provider`: its calls followed through the package's functions,
    the handler's own branches on the options in `off` (see `opt_in`) taken as a command line without them takes them."""
    from tradingresearch import providers

    seen, todo = set(), [func]
    while todo:
        fn = todo.pop()
        if fn in seen or not inspect.isfunction(fn) or not fn.__module__.startswith(PKG):
            continue
        seen.add(fn)
        if fn is providers.make_provider:
            return True
        module = inspect.getmodule(fn)
        tree = ast.parse(inspect.getsource(module))
        node = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn.__name__), None)
        if node is None:
            continue
        body = node.body
        if fn is func and off and node.args.args:
            body = _live(body, node.args.args[0].arg, off)
        for call in (n for stmt in body for n in ast.walk(stmt) if isinstance(n, ast.Call)):
            f = call.func
            if isinstance(f, ast.Name):
                todo.append(vars(module).get(f.id))
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name):
                owner = vars(module).get(f.value.id)
                if inspect.ismodule(owner):
                    todo.append(getattr(owner, f.attr, None))
    return False


def provider_keys() -> dict[str, str]:
    from tradingresearch import providers

    return dict(providers.KEYS)


def judge_key() -> str | None:
    """The key of the one provider that can serve the P1 judge's model; None if more than one can."""
    from tradingresearch import evals, providers
    from tradingresearch.providers import anthropic

    try:
        anthropic.wire_model(evals.JUDGE_MODEL)
    except anthropic.WrongProvider:
        able = [name for name in providers.KEYS if name != "anthropic"]
        return providers.KEYS[able[0]] if len(able) == 1 else None
    return None


ORDERS = re.compile(r"/v\d+/orders\b|submit_order")


def places_orders() -> bool:
    """Whether any package file names a broker's order endpoint."""
    return any(ORDERS.search(p.read_text()) for p in (ROOT / "src" / PKG).rglob("*.py"))


# -- w9l3.3: the write-up ---------------------------------------------------------------------------------------------


def export(hidden: bool = False) -> dict:
    return json.loads((DATA / ("scorecards-hidden.json" if hidden else "scorecards.json")).read_text())


def rows(doc: dict) -> dict[tuple[str, str], dict]:
    """One row per card, keyed (arm, horizon), with the fields the write-up's table takes."""
    out = {}
    for e in doc["arms"]:
        ci = e["mean_r_net"]["ci95"]
        out[(e["arm"], e["horizon"])] = {
            "n": e["n"], "win_rate": e["win_rate"]["p"], "win_ci_lower": e["win_rate"]["ci95"][0],
            "win_ci_upper": e["win_rate"]["ci95"][1], "mean_r": e["mean_r_net"]["value"],
            "mean_ci": None if ci is None else (ci[0], ci[1]), "open_trades": e["states"]["open"]}
    return out


def claim(doc: dict) -> str:
    """edge_detected if a card's mean interval lies above zero; insufficient if no card has one; else no_edge_detected."""
    cis = [e["mean_r_net"]["ci95"] for e in doc["arms"] if e["mean_r_net"]["ci95"] is not None]
    if not cis:
        return "insufficient"
    return "edge_detected" if any(lo > 0 for lo, _ in cis) else "no_edge_detected"


def mde_r(doc: dict) -> float | None:
    """The MDE of the card with the most graded trades (the replays make that card unique)."""
    top = max(doc["arms"], key=lambda e: e["n"])
    return top["mde"]["mde_r"] if top["mde"] else None
