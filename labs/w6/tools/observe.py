"""Observe for the week-6 labs: what your citation grader and your retrieval config do ($0, no network).

    python labs/w6/tools/observe.py grader     # w6l1: the numbers each passage writes, then eleven claims graded
    python labs/w6/tools/observe.py retrieval  # w6l2: experiments/retrieval.toml loaded, then replayed at $0

`grader` prints the numbers evals.passage_numbers reads in each of the three recorded passages (tools/fakea.py), then
what evals.CitationAccuracy says of eleven hand-made claims against the retrieval arm's grading view (the three
passages under "passages"): one per way a citation holds or fails, then a reply of three claims, then the recorded
reply (12 claims, none citing a passage) and a reply that did not parse. Last, whether the grader is registered under
`citation_accuracy` and what evals.graders builds from the name.

`retrieval` loads experiments/retrieval.toml with experiment.load and prints its arms with their retrieval knob, its
graders, cluster and pre-registration lines, then runs each arm through the real OpenRouter adapter whose transport
answers every request with the recorded reply (at most fakea.STOP_AFTER requests; a temp journal; the three recorded
passages stand in for what the hybrid knob would retrieve) and prints, per arm, the request sent against the recorded
one and each grader's mean and count. The recorded reply cites no passage, so `citation_accuracy` leaves no score;
the grader's own word on it is printed.

TR_LAB_DATA overrides labs/w6/data. Exits 0 in every mode: it shows what your code does, the exercise's check decides.
The offline guard (tools/offline.py) is installed before your code is imported; a guarded call it tried is named in a
`note:` line at the end.
"""

from __future__ import annotations

import importlib
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import offline  # noqa: E402

offline.install()  # before fakea and your code are imported
import fakea  # noqa: E402

LABEL = re.compile(r"(Unit|Primary|Secondary|Decision|Cap)\b[^:]{0,40}:")  # the test's reading of a label
GRADER = "citation_accuracy"


def module(name: str) -> object | str:
    try:
        return importlib.import_module(f"tradingresearch.{name}")
    except Exception as exc:  # a learner's half-written file: show it, keep going
        return f"{type(exc).__name__}: {exc}"


def cut(text: str, width: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 1] + "…"


def numbers(evals, text: str) -> str:
    try:
        got = evals.passage_numbers(text)
    except Exception as exc:  # noqa: BLE001 - a half-written function is shown
        return f"{type(exc).__name__}: {cut(exc, 70)}"
    return cut(", ".join(f"{n:g}" if isinstance(n, (int, float)) else repr(n) for n in got), 96) if got else "(none)"


def score(grader, parsed, expected: dict, parse_status: str = "ok") -> str:
    try:
        got = grader.grade(fakea.sample_of(parsed, parse_status), expected)
    except Exception as exc:  # noqa: BLE001 - CannotGrade and a half-written grader alike are shown
        return f"{type(exc).__name__}: {cut(exc, 64)}".rstrip(": ")
    return f"{got.value:.3f}  {cut(got.explanation, 60)}"


def grader_mode() -> None:
    evals = module("evals")
    if isinstance(evals, str):
        print(f"does not import: {evals}")
        return
    texts = fakea.passages()
    print("the numbers each recorded passage writes (evals.passage_numbers):")
    for chunk, label in [(fakea.EX991, "statement"), (fakea.TENQ, "10-Q MD&A"), (fakea.RECALL, "recall 8-K")]:
        print(f"  {label:10} {chunk}\n             {numbers(evals, texts[chunk])}")
    if not hasattr(evals, "CitationAccuracy"):
        print("\nevals.CitationAccuracy: not there yet")
        return
    grader = evals.CitationAccuracy()
    ex991, tenq, unseen = fakea.EX991, fakea.TENQ, fakea.UNSEEN
    claims = [
        ("701 <- statement", fakea.cites("p1", ex991, value=701.0)),
        ("703 <- statement (0.5%)", fakea.cites("p2", ex991, value=703.0)),
        ("3210 <- statement ($3,210)", fakea.cites("p3", ex991, value=3210.0)),
        ("-45 <- statement ((45))", fakea.cites("p4", ex991, value=-45.0)),
        ("2980 <- 10-Q, statement", fakea.cites("p5", tenq, ex991, value=2980.0)),
        ("null <- 10-Q", fakea.cites("p6", tenq)),
        ("750 <- statement", fakea.cites("p7", ex991, value=750.0)),
        ("2980 <- statement", fakea.cites("p8", ex991, value=2980.0)),
        ("704.6 <- statement", fakea.cites("p9", ex991, value=704.6)),
        ("701 <- unseen 8-K", fakea.cites("p10", unseen, value=701.0)),
        ("701 <- src_98651de31e6271aa", fakea.cites("p11", "src_98651de31e6271aa", value=701.0)),
    ]
    view = fakea.expected()
    print(f"\none claim at a time, against the retrieval arm's view ({len(view['passages'])} passages):")
    for label, claim in claims:
        print(f"  {label:30} {score(grader, {'claims': [claim]}, view)}")
    three = [claims[0][1], claims[6][1], claims[9][1]]
    replies = [
        ("p1, p7, p10 together", {"claims": three}, "ok"),
        ("the recorded reply (12 claims)", fakea.recorded(), "ok"),
        ("a reply that did not parse", None, "not_json"),
    ]
    print("\nwhole replies:")
    for label, parsed, status in replies:
        print(f"  {label:30} {score(grader, parsed, view, status)}")
    print(f"  {'p1 in the none arm (no passages)':30} {score(grader, {'claims': [claims[0][1]]}, fakea.bare_expected())}")
    if GRADER not in evals.GRADERS:
        print(f"\nevals.GRADERS has no {GRADER!r} yet: {sorted(evals.GRADERS)}")
        return
    [built] = evals.graders([GRADER])
    print(f"\nevals.graders([{GRADER!r}]) builds {type(built).__name__}: id {built.id!r}, kind {built.kind!r}, "
          f"version {built.version!r}")


def header(path: Path) -> list[str]:
    """The pre-registration items above the config's first key, as the test reads them: `<label>: <text>`, an item
    going on over the comment lines under it (`#` then whitespace) until a bare `#`, a blank line or the next item."""
    items: list[list[str]] = []
    current = None
    for line in path.read_text().splitlines():
        if line and not line.startswith("#"):
            break
        text = line.lstrip("#").strip().removeprefix("- ")
        found = LABEL.match(text)
        if found:
            current = [f"{found.group(1)}:", text[found.end():].strip()]
            items.append(current)
        elif current is not None and text and line[1:2].isspace():
            current.append(text)
        else:
            current = None
    return [" ".join(item) for item in items]


def retrieval_mode() -> None:
    ex, evals = module("experiment"), module("evals")
    if isinstance(ex, str) or isinstance(evals, str):
        print(f"does not import: {ex if isinstance(ex, str) else evals}")
        return
    try:
        config = ex.load(fakea.CONFIG)
    except SystemExit as exc:
        print(f"experiment.load refused {fakea.CONFIG}: {exc}")
        return
    print(f"{fakea.CONFIG}: {len(config.arms)} arms, {len(config.tickers)} tickers, cluster {config.cluster!r}")
    for arm in config.arms:
        knob = f"{arm.retrieval.mode} k {arm.retrieval.k} index {cut(arm.retrieval.index, 22)}" if arm.retrieval \
            else "no retrieval"
        print(f"  {arm.name:10} {arm.model:28} {arm.prompt:10} {arm.mode:6} {knob}")
    print(f"graders: {list(config.graders)}")
    print("pre-registration lines above the first key:")
    for line in header(fakea.CONFIG) or ["(none)"]:
        print(f"  {line}")
    missing = [g for g in config.graders if g not in evals.GRADERS]
    if missing:
        print(f"\nnot in evals.GRADERS: {missing}; the replay needs every grader the config names")
        return
    recorded = fakea.load("analyze3.request")
    print(f"\nthe $0 replay of each arm on the FAKEA item, the recorded reply answering; the request it sent against "
          f"the recorded one, then mean (n) of each grader that scored:")
    for arm in config.arms:
        sent: list[dict] = []
        with tempfile.TemporaryDirectory() as tmp:
            try:
                run = fakea.replay(config, arm, Path(tmp), sent)
            except Exception as exc:  # noqa: BLE001 - shown
                print(f"  {arm.name:10} raised {type(exc).__name__}: {cut(exc, 100)} after {len(sent)} requests")
                continue
        if not sent:
            print(f"  {arm.name:10} sent no request")
            continue
        body = sent[0]
        same = "the recorded request, byte for byte" if body == recorded else (
            "the recorded request without its passages" if {k: v for k, v in body.items() if k != "messages"}
            == {k: v for k, v in recorded.items() if k != "messages"} and fakea.system_turn(body)
            == fakea.system_turn(recorded) else "not the recorded request")
        means = ex.means(run)
        shown = ", ".join(f"{g} {m:.3f} ({n})" for g, (m, n) in means.items())
        print(f"  {arm.name:10} {len(sent)} request ({body['model']}): {same}\n             {cut(shown, 120)}")
    if GRADER in config.graders:
        [grader] = evals.graders([GRADER])
        print(f"\n{GRADER} on the recorded reply: "
              f"{score(grader, fakea.recorded(), fakea.expected())}")


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    modes = {"grader": grader_mode, "retrieval": retrieval_mode}
    if mode not in modes:
        print(f"usage: python labs/w6/tools/observe.py {'|'.join(modes)}")
        return 2
    modes[mode]()
    if offline.HITS:
        print(f"note: your code tried {', '.join(dict.fromkeys(offline.HITS))}: blocked, the week-6 labs open no "
              f"connection and start no process")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
