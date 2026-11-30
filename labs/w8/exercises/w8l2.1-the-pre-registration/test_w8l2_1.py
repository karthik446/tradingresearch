"""w8l2.1 the pre-registration: docs/adr/ADR-011-*.md read the way tests/test_week8.py reads it, before any run. The
record keeps its labels, its options and its readings link; the **Pre-registration** paragraph sits before
**Decision.** and names the metric (one of the config's graders), the rule, a margin in (0, 1), the item count and
the cap of experiments/routing.toml; the cap it names is one the shipped pre-flight does not refuse (the second
reading, against the plan rather than the file); the paragraph says what ψ it is sized for, within 6.19ψ/m² of its
items, and that a pass is a recommendation, not a proof; the decision still waits for the run. HTML comments are not
read; whitespace is collapsed. No call is made.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

ONE_SIDED = 6.19  # items per ψ/m² for a one-sided test at the chapter's levels (chapter week 8 section 8)
WAITING = ("awaiting", "await", "pending", "after the run", "once the run", "when the run", "not yet", "open until",
           "follows the run")
NOT_A_PROOF = ("not a proof", "not proof", "no proof", "does not prove", "doesn't prove", "proves nothing",
               "rather than a proof", "rather than proof", "instead of a proof", "short of a proof", "recommend")
NEGATED = re.compile(r"\b(?:not|no|never|nothing|none|without|rather than|instead of|short of|less than|far from)\b"
                     r"|n't", re.IGNORECASE)
PROOF = re.compile(r"\bprov(?:e|es|en|ing)\b|\bproof\b", re.IGNORECASE)
DECIDED = re.compile(r"\b(?:adopt(?:ed|s)?|switch(?:ed|es)?|ship(?:ped|s)?|chosen|wins|winner)\b", re.IGNORECASE)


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
    pytest.fail(f"experiment.load refused {message}; the pre-registration is read against the config")


def prereg() -> str:
    text = record()
    found = fakea.paragraph(text, "**Pre-registration")
    assert found is not None, "no **Pre-registration...** paragraph; expected one before **Decision.**"
    assert "**Decision.**" in text and text.index("**Pre-registration") < text.index("**Decision.**"), (
        "the pre-registration sits after **Decision.**; expected the rule written down before the decision it decides")
    return found


def test_the_record_keeps_its_labels_its_options_and_its_link():
    text = record()
    assert text.startswith("# ADR-011"), f"the file starts {text[:40]!r}; expected a `# ADR-011` title line"
    missing = [label for label in fakea.LABELS if label not in text]
    assert not missing, f"labels missing: {missing}; expected every one of {fakea.LABELS}"
    options = re.split(r"\n\*\*", text.split("**Options considered.**", 1)[1], maxsplit=1)[0]
    listed = [line for line in options.splitlines() if re.match(r"\s*(?:[-*]|\d+\.)\s+\S", line)]
    assert len(listed) >= 2, f"{len(listed)} option(s) listed; expected two or more, one per bullet or numbered line"
    assert "routing.toml" in text, "the record never names routing.toml; expected the config it decides on"
    assert re.search(r"https?://", text.split("**Readings.**", 1)[1]), "no link after **Readings.**; expected one"


def test_the_paragraph_names_the_metric_the_rule_and_the_margin():
    paragraph, loaded = prereg(), config()
    assert "all_claims_valid" in paragraph, (
        "the pre-registration never names all_claims_valid; expected the metric the rule reads, one of the graders")
    assert "all_claims_valid" in loaded.graders, (
        f"the metric all_claims_valid is not among the config's graders {loaded.graders}; expected it scored")
    assert "NoWorseThan" in paragraph, "the pre-registration never names NoWorseThan; expected the rule by its name"
    margin = fakea.MARGIN.search(paragraph)
    assert margin, "no `margin <number>` (or `margin=<number>`) in the paragraph; expected the margin named"
    assert 0 < float(margin.group(1)) < 1, (
        f"margin {margin.group(1)}; expected a number strictly between 0 and 1, a share of the metric")


def test_the_items_and_the_cap_are_the_configs_and_the_cap_clears_the_pre_flight():
    paragraph, loaded = prereg(), config()
    found = fakea.numbers(paragraph)
    items = len(loaded.tickers) * len(loaded.sessions)
    assert items in found, (
        f"the item count is not in the paragraph's numbers {found}; expected {items} "
        f"({len(loaded.tickers)} tickers x {len(loaded.sessions)} sessions), the config's items per arm")
    assert loaded.max_usd_per_arm in found, (
        f"the cap is not in the paragraph's numbers {found}; expected max_usd_per_arm {loaded.max_usd_per_arm}")
    try:
        refused = fakea.capped(60, fakea.refusal, loaded, loaded.max_usd_per_arm)
    except SystemExit as exc:
        refused = f"could not stage the arms: {exc}"
    assert refused is None, (
        f"the cap the paragraph pre-registers is refused by the pre-flight: {refused}; expected a cap `tr exp run` "
        f"would start under")


def test_the_paragraph_says_what_psi_it_is_sized_for():
    paragraph, loaded = prereg(), config()
    items = len(loaded.tickers) * len(loaded.sessions)
    margin = float(fakea.MARGIN.search(paragraph).group(1)) if fakea.MARGIN.search(paragraph) else None
    assert margin, "no margin in the paragraph; expected one before the sizing can be read"
    psi = fakea.PSI.search(paragraph)
    assert psi, (
        "no ψ bound in the paragraph in a form the check reads: `ψ ≤ <number>`, `psi <= <number>`, `ψ up to <number>%`, "
        "`ψ of up to <number> percent`, `ψ no higher than <number>`, `discordant rate at most <number>`; expected the "
        "discordant-pair rate the test is sized for")
    value = float(psi.group(1)) / (100 if psi.group(2) else 1)
    covered = items * margin * margin / ONE_SIDED
    assert 0 < value <= covered * 1.005, (
        f"the paragraph says ψ ≤ {value:g}, but 6.19ψ/m² at m = {margin:g} is {ONE_SIDED * value / margin ** 2:.1f} "
        f"items and the arm has {items}; expected a ψ the items cover (at most {covered:.4f} at this margin)")
    assert value >= covered / 10, (
        f"the paragraph says ψ ≤ {value:g}, under a tenth of the {covered:.4f} that {items} items at m = {margin:g} "
        f"cover; a rate that small is not what a resample of this size settles, so check which way the division goes "
        f"(items = 6.19ψ/m² gives ψ = items·m²/6.19)")


def test_a_pass_is_a_recommendation_and_the_decision_waits():
    text = record()
    paragraph = prereg()
    about_pass = [s for s in fakea.sentences(paragraph) if re.search(r"\bpass(?:es|ing)?\b", s, re.IGNORECASE)]
    assert about_pass, "no sentence in the paragraph says what a pass is; expected one"
    assert any(any(word in s.lower() for word in NOT_A_PROOF) for s in about_pass), (
        f"the sentence(s) on a pass: {about_pass}; expected one to say a pass is a recommendation, not a proof")
    proves = [s for s in about_pass if PROOF.search(s) and not NEGATED.search(s)]
    assert not proves, (
        f"a sentence on a pass says it proves something, with no `not`/`no`/`rather than` beside it: {proves}; a "
        f"resample of one run is a recommendation; expected the proof denied, not claimed")
    decision = fakea.paragraph(text, "**Decision.**") or ""
    assert any(word in decision.lower() for word in WAITING), (
        f"**Decision.** reads {decision[:120]!r}; expected it to wait for the run (awaiting, pending, after the run)")
    decided = DECIDED.search(decision)
    assert not decided, (
        f"**Decision.** reads {decision[:120]!r}: it waits for the run and names an outcome ({decided.group()!r}) in "
        f"the same breath; expected a decision that is only open until the run is read")
    assert "TODO(w8l2.1)" not in fakea.adr_paths()[0].read_text(), "a TODO(w8l2.1) comment is still in the file"
