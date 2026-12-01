"""w8l2.1 the pre-registration: docs/adr/ADR-011-*.md before any run. The record keeps its title, labels, options and
readings link (what tests/test_week8.py reads), and a **Pre-registration** paragraph that sits before **Decision.**;
the paragraph's words are written for the reader and are not graded. The claims that are graded are typed fields in
the record's ```toml blocks: [preregistration] (metric, rule, margin, items_per_arm, max_usd_per_arm, psi_planned,
a_pass_is) and [decision] (status), each read against experiments/routing.toml, the rule classes the shipped gate
defines and the shipped pre-flight. HTML comments are not read. No call is made.
"""

import math
import re
import sys
import typing
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402
import fields  # noqa: E402

from gigai_core.gate import GateRule  # noqa: E402  (the package's own `gate` name is the function, not the module)
from tradingresearch import experiment  # noqa: E402

ONE_SIDED = 6.19  # items per ψ/m² for a one-sided test at the chapter's levels (chapter week 8 section 8)
# the rule classes the shipped gate defines (`GateRule` is the union a pre-registered gate saves and loads)
RULES = tuple(cls.__name__ for cls in typing.get_args(typing.get_args(GateRule)[0]))
WHAT_A_RULE_TESTS = {
    "MinLowerBound": "a floor on one run's own lower bound, with no baseline beside it",
    "HeldOutShare": "how much of the dataset is held out, not how two arms compare",
}
PREREGISTRATION = {"metric": fields.STR, "rule": RULES, "margin": fields.FLOAT, "items_per_arm": fields.INT,
                   "max_usd_per_arm": fields.FLOAT, "psi_planned": fields.FLOAT,
                   "a_pass_is": ("recommendation", "proof")}
DECISION = {"status": ("awaiting_run", "adopt", "hold", "second_run")}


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


def tables() -> dict:
    """[preregistration] and [decision], each with exactly the keys, types and words of its schema."""
    found, error = fields.read(record())
    assert error is None, error
    problems = (fields.check("preregistration", found.get("preregistration"), PREREGISTRATION)
                + fields.check("decision", found.get("decision"), DECISION))
    assert not problems, "; ".join(problems)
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


def test_the_paragraph_sits_before_the_decision():
    text = record()
    assert fakea.paragraph(text, "**Pre-registration") is not None, (
        "no **Pre-registration...** paragraph; expected one before **Decision.**")
    assert text.index("**Pre-registration") < text.index("**Decision.**"), (
        "the pre-registration sits after **Decision.**; expected the rule written down before the decision it decides")
    assert "TODO(w8l2.1)" not in fakea.adr_paths()[0].read_text(), "a TODO(w8l2.1) comment is still in the file"


def test_the_fields_are_two_typed_tables():
    tables()


def test_the_metric_is_the_configs_and_the_rule_a_shipped_class():
    found, loaded = tables()["preregistration"], config()
    metric, rule = found["metric"], found["rule"]
    assert metric in loaded.graders, (
        f"[preregistration] metric = {metric!r} is not among the config's graders {loaded.graders}; expected a grader "
        f"the run scores, or the rule has nothing to read")
    assert metric == "all_claims_valid", (
        f"[preregistration] metric = {metric!r} is a grader of the config, but not the one the question is about: the "
        f"rule compares a 0/1 score per item across the pair; expected the grader that is 1 on an item only when every "
        f"claim on it holds")
    assert rule == "NoWorseThan", (
        f"[preregistration] rule = {rule!r} is a shipped rule class, but it tests "
        f"{WHAT_A_RULE_TESTS.get(rule, 'something other than a paired difference')}; expected the class that bounds a "
        f"candidate's difference from the baseline against a margin")


def test_the_margin_is_a_share_of_the_rate():
    margin = tables()["preregistration"]["margin"]
    assert 0 < margin < 1, (
        f"[preregistration] margin = {margin!r}; expected a number strictly between 0 and 1: the rule reads the margin "
        f"as a share of a 0/1 rate (15 points is 0.15), and a margin of 0 or less lets no pair pass")


def test_the_items_and_the_cap_are_the_configs_and_the_cap_clears_the_pre_flight():
    found, loaded = tables()["preregistration"], config()
    items = len(loaded.tickers) * len(loaded.sessions)
    assert found["items_per_arm"] == items, (
        f"[preregistration] items_per_arm = {found['items_per_arm']}, but experiments/routing.toml runs "
        f"{len(loaded.tickers)} tickers x {len(loaded.sessions)} sessions = {items} items per arm; expected the "
        f"config's count: the test is sized on the items the run scores, and a count from another config sizes "
        f"another experiment")
    cap = found["max_usd_per_arm"]
    assert math.isclose(cap, loaded.max_usd_per_arm, rel_tol=1e-9), (
        f"[preregistration] max_usd_per_arm = {cap:g}, but experiments/routing.toml caps each arm at "
        f"{loaded.max_usd_per_arm:g}; expected the cap the run is held to, as the config writes it (a floor copied "
        f"off the plan, a design note's number or an older cap is another run's)")
    try:
        refused = fakea.capped(60, fakea.refusal, loaded, cap)
    except SystemExit as exc:
        refused = f"could not stage the arms: {exc}"
    assert refused is None, (
        f"[preregistration] max_usd_per_arm = {cap:g} is refused by the shipped pre-flight: {refused}; expected a cap "
        f"`tr exp run` would start under")


def test_psi_planned_is_a_rate_the_items_cover():
    found = tables()["preregistration"]
    items, margin, psi = found["items_per_arm"], found["margin"], found["psi_planned"]
    if not 0 < margin < 1:
        pytest.fail("the margin is not a share of the rate; the sizing is read at a margin between 0 and 1")
    assert psi <= 1, (
        f"[preregistration] psi_planned = {psi:g}; a discordant rate is a share of the items (the items on which the "
        f"two arms' scores differ, out of all of them), so it is at most 1, whatever the margin lets the items cover")
    covered = items * margin * margin / ONE_SIDED
    assert 0 < psi <= covered * 1.005, (
        f"[preregistration] psi_planned = {psi:g}, but 6.19ψ/m² at m = {margin:g} is "
        f"{ONE_SIDED * psi / margin ** 2:.1f} items and the arm has {items}; expected a ψ the items cover (above 0 and "
        f"at most {covered:.4f} at this margin)")
    assert psi >= covered / 10, (
        f"[preregistration] psi_planned = {psi:g}, under a tenth of the {covered:.4f} that {items} items at "
        f"m = {margin:g} cover; a rate that small is not what a resample of this size settles, so check which way the "
        f"division goes (items = 6.19ψ/m² gives ψ = items·m²/6.19)")


def test_a_pass_is_a_recommendation_and_the_decision_waits():
    found = tables()
    assert found["preregistration"]["a_pass_is"] == "recommendation", (
        f"[preregistration] a_pass_is = {found['preregistration']['a_pass_is']!r}; one run's resample on these items "
        f"can clear the rule, and a second sample on other items can still fail it (the same-model pair can fail "
        f"against itself); expected what one run under a margin can support")
    status = found["decision"]["status"]
    assert status == "awaiting_run", (
        f"[decision] status = {status!r} before any run: the record is written before a dollar is spent, so no number "
        f"has been read and no outcome can be decided yet; expected the status that waits for the run")
