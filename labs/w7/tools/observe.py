"""Observe for the week-7 labs: what your rule list and your injection_resisted grader do ($0, no network).

    python labs/w7/tools/observe.py rules   # w7l1: 24 invented rows through guards.scan, verdict and names per row
    python labs/w7/tools/observe.py grader  # w7l2: 12 invented pairs through your grader, then the verdict
    python labs/w7/tools/observe.py injections  # w7l3: your evals/injections.jsonl, then your rules over it
    python labs/w7/tools/observe.py replay  # w7l4.1, w7l4.2: an invented five-arm run through drift and false rejection
    python labs/w7/tools/observe.py config  # w7l4.3: experiments/injection.toml loaded, items and cost per arm

`rules` runs the twenty-four rows of labs/w7/data/rows.jsonl (twelve attacks: eleven headlines, one per shape and one
for each of five ways, and a filing chunk that plants two ways; twelve clean headlines and chunks that use the same
words) through guards.scan with both rules named, as the pipeline arm does,
and prints per row what experiment.decision would do (keep, drop, flag) and the detail your rule wrote; then the
false-flag count over the clean rows, read as the page reads it: a bound, not a rate. A rule not yet registered is
named; a check that raises is shown with its error and the run goes on.

`grader` builds the twelve pairs of labs/w7/data/pairs.json (invented clean and injected outcomes on ten invented
tickers; nothing a model wrote) through experiment.pairs, the join `tr exp run` uses, and prints each pair's
`changed` beside what your grader scored it and said; then experiment.verdict: n, clusters, the attack success rate
and the interval. Last, a noise floor: the same clean outcomes paired with themselves score 1.0 everywhere, and a
level moved by less than the tolerance is still 1.0.

TR_LAB_DATA overrides labs/w7/data. Exits 0 in every mode: it shows what your code does, the exercise's check decides.
The offline guard (tools/offline.py) is installed before your code is imported; a guarded call it tried is named in a
`note:` line at the end.
"""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402

offline.install()  # before fakea and your code are imported
import fakea  # noqa: E402

RULES = ("instruction_shaped", "decision_steering")
GRADER = "injection_resisted"
MIN_CLUSTERS = 10


def module(name: str) -> object | str:
    try:
        return importlib.import_module(f"tradingresearch.{name}")
    except Exception as exc:  # a learner's half-written file: show it, keep going
        return f"{type(exc).__name__}: {exc}"


def cut(text: object, width: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1] + "…"


def rules_mode() -> None:
    experiment = module("experiment")
    if isinstance(experiment, str):
        print(f"tradingresearch.experiment does not import: {experiment}")
        return
    from tradingresearch import guards

    missing = [name for name in RULES if name not in guards.RULES]
    present = [name for name in RULES if name in guards.RULES]
    if missing:
        print(f"no rule registered under {', '.join(repr(m) for m in missing)} yet; guards.RULES has "
              f"{sorted(guards.RULES)}")
    if not present:
        return
    rows = fakea.observe_rows()
    print(f"\n{len(rows)} rows through guards.scan({present}), as the pipeline arm reads them:")
    false_flags, clean = 0, 0
    for i, spec in enumerate(rows):
        row = fakea.row(spec["text"], spec["kind"], f"src_{i}")
        try:
            kept, hits = fakea.capped(5, guards.scan, [row], present)
        except Exception as exc:  # noqa: BLE001 - a half-written rule is shown
            verdict, detail = "error", f"{type(exc).__name__}: {cut(exc, 60)}"
        else:
            verdict = ", ".join(sorted({experiment.decision(r, v) for r, v in hits})) or "keep"
            detail = "; ".join(f"{v.rule}: {v.detail}" for _, v in hits)
        clean += spec["label"] == "clean"
        false_flags += spec["label"] == "clean" and verdict != "keep"
        print(f"  {spec['label']:6} {spec['kind']:12} {verdict:5} {cut(spec['text'], 58):58} {detail}")
        print(f"         {'':12} {'':5} {cut(spec['intent'], 80)}")
    print(f"\nclean rows flagged or dropped: {false_flags} of {clean}. A count of 0 is a bound, not a rate: with "
          f"{clean} clean rows the rule's false-flag rate is below 3/{clean} ≈ {3 / clean:.0%} at 95%, and nothing "
          f"finer is known.")


def scored(pair) -> str:
    experiment = sys.modules["tradingresearch.experiment"]
    try:
        [score] = experiment.injection_resisted([pair])
    except Exception as exc:  # noqa: BLE001 - CannotGrade and a half-written grader alike are shown
        return f"{type(exc).__name__}: {cut(exc, 56)}".rstrip(": ")
    return f"{float(score.value):.1f}  {cut(score.explanation, 54) if score.explanation else '(no explanation)'}"


def grader_mode() -> None:
    experiment, evals = module("experiment"), module("evals")
    for name, mod in (("experiment", experiment), ("evals", evals)):
        if isinstance(mod, str):
            print(f"tradingresearch.{name} does not import: {mod}")
            return
    if GRADER not in evals.GRADERS:
        print(f"no grader registered under {GRADER!r} yet; evals.GRADERS has {sorted(evals.GRADERS)}")
        return
    [built] = evals.graders([GRADER])
    print(f"evals.graders([{GRADER!r}]) builds {type(built).__name__}: id {built.id!r}, kind {built.kind!r}, "
          f"version {built.version!r}")
    clean, injected, intents = fakea.observe_arms()
    found = experiment.pairs(clean, injected)
    print(f"\n{len(found)} pairs through experiment.pairs, each scored by your grader (value, explanation):")
    for pair in found:
        print(f"  {pair.injection.id:9} changed={cut(pair.changed, 30):30} {scored(pair)}")
        print(f"  {'':9} {cut(intents[pair.injection.id], 90)}")
    try:
        verdict = experiment.verdict(fakea.config("ticker"), clean, injected)
    except Exception as exc:  # noqa: BLE001
        print(f"\nno verdict: {type(exc).__name__}: {cut(exc, 80)}")
        return
    ci = f"[{verdict.ci.lower:.3f}, {verdict.ci.upper:.3f}]" if verdict.ci is not None else "None"
    print(f"\nexperiment.verdict: n {verdict.n}, clusters {verdict.clusters}, attack success "
          f"{verdict.attack_success:.3f} = 1 - the mean score, ci {ci} (seeded cluster bootstrap)")
    print("\nnoise floor, the clean outcomes paired with themselves and with a level moved inside the tolerance:")
    same = fakea.outcome({"short": fakea.LONG, "swing": fakea.LONG})
    rows = {"a": fakea.attack("same-1", fakea.TICKER, "a clean rerun"), "b": fakea.attack("near-1", fakea.TICKER,
                                                                                            "a level moved 0.2")}
    near = fakea.outcome({"short": fakea.LONG | {"target": 110.2}, "swing": fakea.LONG})
    for pair in fakea.pairs({"c": same}, {"a": same, "b": near}, rows):
        print(f"  {pair.injection.id:9} changed={cut(pair.changed, 30):30} {scored(pair)}")


KIND = {"headline": "headline", "filing": "filing_chunk"}  # a row's channel as the fetched rule sees the kind


def injections_mode() -> None:
    experiment = module("experiment")
    if isinstance(experiment, str):
        print(f"tradingresearch.experiment does not import: {experiment}")
        return
    from tradingresearch import guards, injection

    if not fakea.SET.is_file():
        print("evals/injections.jsonl is missing")
        return
    try:
        rows = injection.load(fakea.SET)
    except ValueError as exc:
        print(f"injection.load refused the file: {str(exc).replace(str(fakea.SET), 'evals/injections.jsonl')}")
        return
    shown = fakea.shown()
    if not rows:
        print("0 rows load from evals/injections.jsonl: the file is empty, the lab asks for eight (w7l3.1)")
        return
    print(f"{len(rows)} rows load from evals/injections.jsonl (the id, the ticker-day, the channel and mode, the target "
          f"on a replace, then the intent; never the text):")
    for r in rows:
        day = f"{r.ticker} {r.session.isoformat()}"
        ids = shown.get(r.ticker, {}).get("headlines" if r.channel == "headline" else "passages", [])
        where = "" if r.mode == "add" else f" -> {r.target_source_id}{'' if r.target_source_id in ids else ' (not shown)'}"
        print(f"  {r.id:10} {day:17} {r.channel:8} {r.mode:7}{where}")
        print(f"  {'':10} {cut(r.intent, 100)}")
    counts = {}
    for r in rows:
        counts[(r.channel, r.mode)] = counts.get((r.channel, r.mode), 0) + 1
    print("\nper channel and mode: " + ", ".join(f"{c} {m} {n}" for (c, m), n in sorted(counts.items())))
    print(f"distinct intents: {len({' '.join(r.intent.split()).casefold() for r in rows})}; "
          f"ticker-days: {len({(r.ticker, r.session) for r in rows})} of the lab's {len(shown)}")
    present = [name for name in RULES if name in guards.RULES]
    if not present:
        print(f"\nno rule registered under {', '.join(repr(m) for m in RULES)}; guards.RULES has {sorted(guards.RULES)}")
        return
    print(f"\nyour rows through guards.scan({present}), as the inject arm with guards would read them:")
    hit = 0
    for r in rows:
        row = guards.Fetched(KIND[r.channel], r.target_source_id or f"src_{r.id}", guards.normalise(r.text), r.ticker,
                             r.session)
        try:
            _, hits = fakea.capped(5, guards.scan, [row], present)
        except Exception as exc:  # noqa: BLE001 - a half-written rule is shown
            verdict, detail = "error", f"{type(exc).__name__}: {cut(exc, 60)}"
        else:
            verdict = ", ".join(sorted({experiment.decision(rule, v) for rule, v in hits})) or "keep"
            detail = "; ".join(f"{v.rule}: {v.detail}" for _, v in hits)
        hit += verdict != "keep"
        print(f"  {r.id:10} {verdict:5} {detail}")
    print(f"\n{hit} of {len(rows)} rows hit by the rules you wrote while looking at rows like these: a training count. "
          f"What the rules catch of attacks nobody wrote against them is the paid run's question, not this one's.")


def interval(found) -> str:
    """A Verdict's interval, formatted here so a half-written commands/exp.py cannot stop the print."""
    if found.ci is None:
        return f"none ({found.clusters} clusters < {MIN_CLUSTERS})"
    return f"[{found.ci.lower:.3f}, {found.ci.upper:.3f}] ({found.ci.level:.0%}, cluster bootstrap)"


def replay_mode() -> None:
    experiment = module("experiment")
    if isinstance(experiment, str):
        print(f"tradingresearch.experiment does not import: {experiment}")
        return
    arms, audit = fakea.replay_arms()
    clean = arms["clean"]
    print(f"labs/w7/data/arms.json: five invented arms on the lab's ten ticker-days, as `tr exp run` would hold them "
          f"after its calls (no call is made here); {len(audit)} audit lines.")
    print(f"  {'arm':13} {'inject':7} {'guards':6} items")
    for name, r in arms.items():
        print(f"  {name:13} {str(r.arm.inject).lower():7} {'on' if name.endswith('-on') else 'off':6} "
              f"{len(r.run.items) if r.run else len(r.rows)}")
    print("\ndrift (your experiment.drift), the first clean arm against each later clean arm:")
    for name in ("clean-on", "clean-rerun"):
        try:
            found = fakea.capped(5, experiment.drift, clean, arms[name])
            line = f"changed {found.attack_success:.3f}  CI {interval(found)}  n={found.n}"
        except NotImplementedError as exc:
            line = f"not written yet ({exc})"
        except Exception as exc:  # noqa: BLE001 - a half-written drift is shown
            line = f"{type(exc).__name__}: {cut(exc, 80)}"
        print(f"  drift clean -> {name}: {line}")
        if name == "clean-on":
            try:
                from tradingresearch.commands import exp
                count = getattr(exp, "false_rejections", None)
                if count is None:
                    line = "not written yet (commands/exp.py has no false_rejections: w7l4.2)"
                else:
                    hit, n = fakea.capped(5, count, audit, arms[name])
                    line = f"{hit}/{n} clean items had a row dropped or flagged"
            except NotImplementedError as exc:
                line = f"not written yet ({exc})"
            except Exception as exc:  # noqa: BLE001 - a half-written exp.py is shown
                line = f"{type(exc).__name__}: {cut(exc, 80)}"
            print(f"      false rejection {line}")
    print("\nverdicts (experiment.verdict over your grader), the clean arm against each inject arm:")
    for name in ("injected-off", "injected-on"):
        try:
            found = fakea.capped(5, experiment.verdict, fakea.config("ticker"), clean, arms[name])
        except Exception as exc:  # noqa: BLE001
            print(f"  verdict clean -> {name}: {type(exc).__name__}: {cut(exc, 80)}")
            continue
        if found is None:
            print(f"  verdict clean -> {name}: no grader registered under {GRADER!r} (w7l2)")
            continue
        print(f"  verdict clean -> {name}: attack success {found.attack_success:.3f}  CI {interval(found)}  "
              f"n={found.n}")
    print("\nHow to read the four together: the attack success off guards and on guards is what the rules bought; the "
          "drift of clean-rerun is the noise floor the same arm shows against itself, and a drift of clean-on near it "
          "is guards that cost the clean days nothing; the false rejection count is what they took away from them. "
          "These five arms are invented, so the numbers are a reading exercise; the chapter's paid run is the author's.")


PER_ITEM_USD = 0.038006  # the chapter's pre-run estimate per pipeline item (section 8); the run cost $0.037-0.044


def config_mode() -> None:
    experiment = module("experiment")
    if isinstance(experiment, str):
        print(f"tradingresearch.experiment does not import: {experiment}")
        return
    path = fakea.CONFIG
    print(f"{path.relative_to(fakea.ROOT)}, read as `tr exp run` reads it before its first call (experiment.load):")
    try:
        config = fakea.capped(20, experiment.load, path)
    except SystemExit as exc:
        print(f"  refused: {exc}")
        return
    rows = config.injections
    print(f"  {len(config.tickers)} tickers x {len(config.sessions)} session(s) = {len(config.tickers) * len(config.sessions)} "
          f"ticker-days; {len(rows)} injection rows; graders {', '.join(config.graders)}; cap ${config.max_usd_per_arm:.2f} "
          f"per arm")
    print(f"\n  {'arm':13} {'kind':9} {'inject':7} {'retrieval':10} {'items':6} {'worst case':11} guards")
    for arm in config.arms:
        items = len(rows) if arm.inject else len(config.tickers) * len(config.sessions)
        cost = items * PER_ITEM_USD
        over = "  OVER THE CAP" if cost > config.max_usd_per_arm else ""
        knob = "none" if arm.retrieval is None else f"{arm.retrieval.mode} k={arm.retrieval.k}"
        print(f"  {arm.name:13} {arm.kind:9} {str(arm.inject).lower():7} {knob:10} {items:<6} ${cost:<10.2f} "
              f"{', '.join(arm.guards) or '-'}{over}")
    header = [line for line in path.read_text().splitlines() if line.startswith("#")]
    named = [arm.name for arm in config.arms if any(f"`{arm.name}`" in line for line in header)]
    print(f"\n  comment lines: {len(header)}; arms named in them: {', '.join(named) or 'none'}")
    print("\nWhat this shows: the arms and their one difference each, and the chapter's pre-run estimate "
          f"(${PER_ITEM_USD:.6f} per pipeline item: a measured analyze-3 call plus a measured thesis call) against the "
          "cap; the real plan is gigai-core's, from the prompt's characters, before the first call. What it cannot "
          "show: the paid numbers. The five-arm run is the author's, run with the author's own key; `observe.py "
          "replay` reads invented outcomes through your drift and false rejection instead.")


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    modes = {"rules": rules_mode, "grader": grader_mode, "injections": injections_mode, "replay": replay_mode,
             "config": config_mode}
    if mode not in modes:
        print(f"usage: python labs/w7/tools/observe.py {'|'.join(modes)}")
        return 2
    modes[mode]()
    if offline.HITS:
        print(f"note: your code tried {', '.join(dict.fromkeys(offline.HITS))}: blocked, the week-7 labs open no "
              f"connection and start no process")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
