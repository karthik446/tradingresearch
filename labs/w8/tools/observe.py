"""Observe for the week-8 labs: what the shipped pre-flight makes of your routing config, and what the shipped tests
and parser make of your ADR ($0, no network, no call).

    python labs/w8/tools/observe.py plan  # w8l1: experiments/routing.toml loaded, each arm beside the baseline,
                                          #       the pre-flight at the probe cap, your cap against every floor
    python labs/w8/tools/observe.py adr   # w8l2: docs/adr/ADR-011-*.md read the way tests/test_week8.py reads it,
                                          #       every `tr ...` it names run through the shipped parser
    python labs/w8/tools/observe.py replay  # w8l3: the lab's invented run (labs/w8/data/replay.json) through the
                                            #       shipped compare, drift and usage code, on your config's arms

`plan` loads experiments/routing.toml with experiment.load (a refusal is printed as `tr exp run` would print it) and
lists each arm's step models, fallback and cache beside the first arm's, with the keys in which it differs from the
baseline. Then it stages every arm on the lab's invented ticker-days (labs/w8/data, copied to each ticker and session
of your config) and runs experiment.plan twice: with no cap, for every arm's floor and bound; and at the probe cap of
$0.01, for the refusal `tr exp run` prints before its first call. Last, your `max_usd_per_arm` against those floors:
under one, over all, or more than a quarter above the largest. The pre-flight prices requests and sends none.

`adr` reads the first docs/adr/ADR-011-*.md: the labels the record needs, the options listed, the pre-registration
paragraph's numbers beside the config's (the metric, the margin, the item count, the cap, the discordant rate it is
sized for against 6.19ψ/m² and 7.85ψ/m²), each table's columns and rows against the shapes the shipped tests want,
then every backticked `tr ...` through the shipped parser, with the columns a `tr usage --by` view prints beside the
columns the sentence claims.

`replay` loads your config, maps its arms to the replay's roles (the first arm is the baseline; the arm with a cache
on the baseline's model is the cached one; the arm whose analyze step goes to another model is the routed one) and
prints what `tr exp run` prints after a run over the replay: the arm lines, the compare blocks (the shipped paired
comparison: means, difference, the seeded cluster-bootstrap interval, McNemar, MDE) and the drift lines; then the
per-item `all_claims_valid` scores of every arm, for counting by hand; then `tr usage --by step --run <id>` for each
run (the shipped usage code over the replay's calls) and `tr usage --by arm`; last, which model served each arm's
analyze calls, read from the calls' resolved model. No model was called: every number is invented to have the shape
of a run.

TR_LAB_DATA overrides labs/w8/data. Exits 0 in every mode: it shows what your files say, the exercise's check decides.
The offline guard (tools/offline.py) is installed before anything else is imported; a guarded call something tried
is named in a `note:` line at the end.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402

offline.install()  # before fakea and the shipped code are imported
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

ONE_SIDED, TWO_SIDED = 6.19, 7.85  # items per ψ/m²: the sizing constants of chapter week 8 section 8
SLACK = 1.25


def load() -> experiment.Config | None:
    try:
        return fakea.load()
    except SystemExit as refusal:
        print(f"experiment.load refused {refusal}")
        print("(`tr exp run` prints the same and exits 2 before its first call)")
        return None


def differences(base: experiment.Arm, arm: experiment.Arm) -> list[str]:
    return [f for f in experiment.Arm.__dataclass_fields__ if f != "name" and getattr(arm, f) != getattr(base, f)]


def plan_mode() -> None:
    config = load()
    if config is None:
        return
    base = config.arms[0]
    print(f"experiments/routing.toml: {len(config.arms)} arms, {len(config.tickers)} tickers x {len(config.sessions)} "
          f"sessions = {len(config.tickers) * len(config.sessions)} items per arm, graders {list(config.graders)}, "
          f"max_usd_per_arm ${config.max_usd_per_arm:.2f}")
    print(f"{'arm':<12}{'kind':<10}{'analyze model':<30}{'thesis model':<30}{'fallback':<30}{'cache':<7}differs from "
          f"`{base.name}` in")
    for arm in config.arms:
        diff = differences(base, arm)
        print(f"{arm.name:<12}{arm.kind:<10}{arm.analyze_model:<30}{arm.thesis_model or '-':<30}"
              f"{arm.route.fallback or '-':<30}{arm.cache or '-':<7}{', '.join(diff) if diff else '(the baseline)'}")
    print()
    print("the pre-flight (experiment.stage, then experiment.plan) on the lab's invented ticker-days, no cap in the way:")
    try:
        worst = fakea.capped(60, fakea.worst, config)
    except SystemExit as refusal:
        print(f"  could not stage the arms: {refusal}")
        return
    for name, w in worst.items():
        print(f"  arm {name:<10} floor ${w.floor:.6f}   bound ${w.bound:.6f}   smallest whole cent over the floor "
              f"${experiment.cents_up(w.floor):.2f}")
    print()
    print(f"the pre-flight at the probe cap of ${fakea.PROBE_CAP:.2f}, what `tr exp run` prints before its first call:")
    message = fakea.refusal(config)
    print("  " + "\n  ".join(message.splitlines()) if message else "  no refusal: every arm's floor fits under it")
    print()
    cap = config.max_usd_per_arm
    largest = max(worst.values(), key=lambda w: w.floor).floor
    under = [name for name, w in worst.items() if w.floor > cap]
    if under:
        print(f"your cap ${cap:.2f} is under the floor of {under}: `tr exp run` exits 2 before its first call")
    elif cap > SLACK * largest:
        print(f"your cap ${cap:.2f} clears every floor, and is more than a quarter above the largest (${largest:.6f}): "
              f"a ceiling that stops nothing, read off something other than this pre-flight")
    else:
        print(f"your cap ${cap:.2f} clears every floor and sits within a quarter of the largest (${largest:.6f}): the "
              f"run would start; the cap is a ceiling it stays under, not a forecast of what it spends")


def adr_mode() -> None:
    paths = fakea.adr_paths()
    if not paths:
        print("no docs/adr/ADR-011-*.md yet")
        return
    text = fakea.adr_text()
    print(f"{fakea.repo_path(paths[0])}: {len(text.splitlines())} lines; first line {text.splitlines()[0]!r}")
    for label in fakea.LABELS:
        print(f"  {label:<26}{'present' if label in text else 'MISSING'}")
    options = fakea.paragraph(text, "**Options considered.**")
    listed = [line for line in (text.split("**Options considered.**", 1)[1].split("\n**", 1)[0] if options else "")
              .splitlines() if line.strip()[:2] in ("- ", "* ") or line.strip()[:1].isdigit()]
    print(f"  options listed: {len(listed)} (the record needs two or more)")
    config = load()
    prereg = fakea.paragraph(text, "**Pre-registration")
    print()
    if prereg is None:
        print("no **Pre-registration** paragraph")
    else:
        print(f"the pre-registration paragraph ({len(prereg)} chars), its numbers beside the config's:")
        found = fakea.numbers(prereg)
        margin = fakea.MARGIN.search(prereg)
        m = float(margin.group(1)) if margin else None
        psi = fakea.PSI.search(prereg)
        print(f"  all_claims_valid named: {'all_claims_valid' in prereg}; NoWorseThan named: {'NoWorseThan' in prereg}; "
              f"margin: {m if margin else 'not found'}")
        if config is not None:
            items = len(config.tickers) * len(config.sessions)
            print(f"  items per arm: config {items}, named {items in found}; cap: config ${config.max_usd_per_arm:.2f}, "
                  f"named {config.max_usd_per_arm in found}")
            if m:
                print(f"  sizing at margin {m:g} on {items} items: covers ψ <= {items * m * m / ONE_SIDED:.4f} one-sided "
                      f"(6.19ψ/m²), ψ <= {items * m * m / TWO_SIDED:.4f} two-sided (7.85ψ/m²)")
        if psi:
            value = float(psi.group(1)) / (100 if psi.group(2) else 1)
            print(f"  the paragraph says it is sized for ψ <= {value:g}")
        else:
            print("  no ψ in the paragraph in a form the check reads (`ψ ≤ <number>`, `psi <= <number>`, "
                  "`ψ up to <number>%`, `ψ no higher than <number>`, `discordant rate of up to <number>`)")
    print()
    for what, columns, rows in (("routing", {arm.name.lower() for arm in config.arms} if config else set(), fakea.ROUTING_ROWS),
                                ("judge", {"sync", "batch"}, fakea.JUDGE_ROWS)):
        matches = fakea.tables_with(text, columns) if columns else []
        if not matches:
            print(f"no {what} table with the columns {sorted(columns)}")
            continue
        header, body = matches[0]
        read = fakea.tables_with(text, columns, any_of=what == "routing")  # a routing check reads a partial table too
        print(f"the {what} table: columns {header}, {len(body)} rows"
              + (f" (and {len(read) - 1} more table(s) with {'one or more of ' if what == 'routing' else ''}these "
                 f"columns: the check reads every one)" if len(read) > 1 else ""))
        for name in rows:
            cells = fakea.row(body, name)
            print(f"  row {name:<32}{'MISSING' if cells is None else ' | '.join(cells[1:])}")
    print()
    mentions = fakea.tr_mentions(text)
    print(f"{len(mentions)} backticked `tr ...` mention(s), through the shipped parser:")
    for mention in mentions:
        namespace, error = fakea.parsed(mention)
        print(f"  `{mention}`: {'parses' if namespace else error}")
        by = getattr(namespace, "by", None) if namespace and mention.startswith("tr usage") else None
        if by:
            print(f"      `tr usage --by {by}` prints the columns {fakea.usage_columns(by)}")
    claims = fakea.column_claims(text)
    if claims:
        print("column claims, each against the view it names:")
    for view, column, present, _ in claims:
        columns = fakea.usage_columns(view) if view in fakea.usage_views() else None
        if columns is None:
            verdict = f"no such view (views: {', '.join(fakea.usage_views())})"
        else:
            verdict = ("holds" if (column in columns) == present else
                       f"does not hold: the view {'lacks' if present else 'has'} `{column}`")
        print(f"  --by {view}: {'has' if present else 'lacks'} `{column}`: {verdict}")


def replay_mode() -> None:
    try:
        config = fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:
        print(f"experiment.load refused: {refusal}")
        return
    try:
        replay = fakea.replay(config)
    except SystemExit as refusal:
        print(refusal)
        return
    print("roles: " + ", ".join(f"{role} = {name}" for role, name in replay.names.items()))
    print()
    print("`tr exp run experiments/routing.toml`, after the run, over the replay:")
    print(replay.exp_run_text())
    names = [replay.names[role] for role in fakea.ROLES]
    print(f"per-item {fakea.GRADER} ({', '.join(names)}), and whether the arm's thesis changed against the baseline's:")
    rows = [replay.rows(role) for role in fakea.ROLES]
    for item_id in rows[0]:
        scores = "  ".join(f"{r[item_id]['valid']}" for r in rows)
        changed = "  ".join("changed" if r[item_id]["changed"] else "same   " for r in rows[1:])
        print(f"  {item_id:<18} {scores}    {changed}")
    print()
    for role in fakea.ROLES:
        for step in fakea.STEPS:
            run_id = replay.run_id(role, step)
            print(f"`tr usage --by step --run {run_id}` ({replay.names[role]}, {step} run):")
            print(usage_table(replay.usage_text("step", run_id)))
    print("`tr usage --by arm`:")
    print(usage_table(replay.usage_text("arm")))
    for role in fakea.ROLES:
        served: dict[str, int] = {}
        for call in replay.calls(role, "analyze"):
            served[call.provider_route] = served.get(call.provider_route, 0) + 1
        print(f"{replay.names[role]} analyze calls served by: " + ", ".join(f"{m} x{n}" for m, n in served.items()))


def usage_table(text: str) -> str:
    """The table of a `tr usage` print, without its provider and key footer lines."""
    return "".join(line + "\n" for line in text.splitlines() if not line.startswith(("TR_PROVIDER", "OPENROUTER_API_KEY")))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    modes = {"plan": plan_mode, "adr": adr_mode, "replay": replay_mode}
    if mode not in modes:
        print(f"usage: python labs/w8/tools/observe.py {'|'.join(modes)}")
        return 2
    modes[mode]()
    if offline.HITS:
        print(f"note: your code tried {', '.join(dict.fromkeys(offline.HITS))}: blocked, the week-8 labs open no "
              f"connection and start no process")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
