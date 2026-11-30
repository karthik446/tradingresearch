"""Observe for the week-7 labs: what your rule list and your injection_resisted grader do ($0, no network).

    python labs/w7/tools/observe.py rules   # w7l1: 24 invented rows through guards.scan, verdict and names per row
    python labs/w7/tools/observe.py grader  # w7l2: 12 invented pairs through your grader, then the verdict

`rules` runs the twenty-four rows of labs/w7/data/rows.jsonl (twelve attacks, one per shape or way, and twelve clean
headlines and chunks that use the same words) through guards.scan with both rules named, as the pipeline arm does,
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


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    modes = {"rules": rules_mode, "grader": grader_mode}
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
