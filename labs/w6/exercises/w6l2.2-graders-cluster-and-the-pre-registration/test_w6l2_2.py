"""w6l2.2 graders, cluster and the pre-registration: experiments/retrieval.toml names the four code graders both arms
are read by (parsed, claims_valid, all_claims_valid, citation_accuracy, each once), writes `cluster = "ticker"` among
its top-level keys, and carries its pre-registration as comment lines above the first key: items labelled `Unit:`,
`Primary:`, `Secondary:`, `Decision:` and `Cap:`, each once. The unit is the ticker-day, paired and clustered by
ticker, with a 95% interval; the primary names claims_valid and no other grader, with a non-inferiority rule on the
interval's lower bound and its bound -0.05; the secondary names all_claims_valid and parsed; the decision says the
default stays `none` unless the primary holds AND passage-citing claims occur in at least 25% of hybrid items AND
their citation_accuracy is at least 0.90 (every condition, never one of them); the cap states the per-arm figure
`max_usd_per_arm` sets. Replayed at $0 (tools/fakea.py `replay`), the hybrid arm scores parsed, claims_valid and
all_claims_valid 1.0 on the recorded reply and citation_accuracy leaves no score: the grader raises CannotGrade
`no_claims...` on it.
"""

import re
import sys
import tomllib
from pathlib import Path

import pytest
from gigai_core.graders.protocol import CannotGrade

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import evals, experiment  # noqa: E402

GRADERS = ["all_claims_valid", "citation_accuracy", "claims_valid", "parsed"]
LABELS = ("Unit:", "Primary:", "Secondary:", "Decision:", "Cap:")
LABEL = re.compile(r"(Unit|Primary|Secondary|Decision|Cap)\b[^:]{0,40}:")  # `Secondary, not deciding:` is Secondary:
WORD = re.compile(r"[A-Za-z_][A-Za-z_]*|-?\d+(?:\.\d+)?%?")
JOINER = re.compile(r"(,|;|\b(?:and|or)\b)", re.I)


@pytest.fixture(scope="module")
def config():
    try:
        return experiment.load(fakea.CONFIG)
    except SystemExit as exc:
        raise AssertionError(f"experiment.load refused {fakea.CONFIG}: {exc}") from None


def header_items() -> dict[str, str]:
    """Label -> the item's text (its lines joined), from the comment lines above the config's first key. An item goes
    on over the comment lines under it (`#` then whitespace) until a bare `#`, a blank line or the next item."""
    items: dict[str, list[str]] = {}
    current = None
    for line in fakea.CONFIG.read_text().splitlines():
        if line and not line.startswith("#"):
            break
        stripped = line.lstrip("#").strip()
        text = stripped.removeprefix("- ")
        found = LABEL.match(text)
        label = f"{found.group(1)}:" if found else None
        if label is not None:
            assert label not in items, f"{fakea.CONFIG}: the item {label!r} starts twice above the first key"
            current = label
            items[label] = [text[found.end():].strip()]
        elif current is not None and text and line[1:2].isspace():  # a comment line under the item: it goes on
            items[current].append(text)
        else:
            current = None
    return {label: " ".join(lines) for label, lines in items.items()}


def words(text: str) -> list[str]:
    return [w.lower() for w in WORD.findall(text)]


def clauses(text: str) -> tuple[list[str], list[str]]:
    """The text's clauses and the joiners between them: split at commas, semicolons, `and` and `or`."""
    parts = JOINER.split(text)
    return parts[0::2], [j.strip().lower() for j in parts[1::2]]


def test_the_four_code_graders_once_each(config):
    assert sorted(config.graders) == GRADERS, (
        f"graders = {list(config.graders)}; expected {GRADERS} once each: the three week-5 graders both arms are read "
        f"by, and the citation grader")
    built = evals.graders(list(config.graders))
    kinds = {g.id: g.kind for g in built}
    assert all(k == "code" for k in kinds.values()), f"grader kinds {kinds}; expected every one 'code' ($0)"


def test_clustered_by_ticker(config):
    assert config.cluster == "ticker", (
        f"cluster = {config.cluster!r}; expected 'ticker': the interval is over tickers, the two sessions of a ticker "
        f"are not independent")
    assert "cluster" in tomllib.loads(fakea.CONFIG.read_text()), (
        f"{fakea.CONFIG} has no top-level `cluster` key; expected cluster = \"ticker\" written out among the top-level "
        f"keys: the loader defaults to ticker, and a pre-registration does not lean on a default")


def test_the_pre_registration_items_once_each_above_the_first_key():
    items = header_items()
    missing = [lab for lab in LABELS if lab not in items]
    assert not missing, (
        f"{fakea.CONFIG}: no comment line above the first key starts {missing} (after `# ` or `# - `); found "
        f"{sorted(items)}; expected each of {list(LABELS)} once")
    for label, text in items.items():
        assert len(text) >= 40, (
            f"{fakea.CONFIG}: the {label!r} item is {text!r}; expected a sentence: an item goes on over the comment "
            f"lines under it until a bare `#`, a blank line or the next item")


def test_the_primary_is_claims_valid_with_a_non_inferiority_bound():
    text = header_items().get("Primary:", "")
    named = [w for w in words(text) if w in GRADERS]
    assert named and set(named) == {"claims_valid"}, (
        f"Primary: {text!r} names {named or 'no grader'}; expected claims_valid and no other grader: the primary "
        f"metric is the one the decision turns on")
    assert "non-inferior" in text.lower() or "non_inferior" in text.lower() or "noninferior" in text.lower(), (
        f"Primary: {text!r}; expected the rule to say hybrid must be non-inferior (not better) on claims_valid")
    assert "-0.05" in text, f"Primary: {text!r}; expected the bound -0.05 the interval's lower end must stay above"
    assert re.search(r"\blower\b", text, re.I), (
        f"Primary: {text!r}; expected the LOWER bound of the interval above -0.05: non-inferiority reads the lower "
        f"end of the interval, not the upper")


def test_the_secondary_metrics_are_named():
    text = header_items().get("Secondary:", "")
    named = [w for w in words(text) if w in GRADERS]
    assert "all_claims_valid" in named and "parsed" in named, (
        f"Secondary: {text!r} names {named or 'no grader'}; expected the secondary metrics, reported and not deciding, "
        f"to name all_claims_valid and parsed at least (the chapter also lists the citing share, citation_accuracy "
        f"with its n, tokens, cost and latency)")


def test_the_decision_keeps_none_unless_the_citation_bar_is_cleared():
    text = header_items().get("Decision:", "")
    got = words(text)
    for word in ("none", "unless", "claims_valid", "citation_accuracy", "25%"):
        assert word in got, (
            f"Decision: {text!r} does not say {word!r}; expected: the default stays `none` unless hybrid is "
            f"non-inferior on claims_valid, passage-citing claims occur in at least 25% of hybrid items and their "
            f"citation_accuracy is at least 0.90")
    assert re.search(r"\b0\.90?\b|\b90%", text), f"Decision: {text!r}; expected the citation_accuracy bar 0.90"
    parts, joiners = clauses(text)
    where = [i for i, part in enumerate(parts) if {"claims_valid", "citation_accuracy", "25%"} & set(words(part))]
    between = joiners[min(where):max(where)]
    assert "and" in between and "or" not in between, (
        f"Decision: {text!r} joins its conditions with {between}; expected `and` between them and no `or`: the "
        f"default changes only when all three hold, not when any one of them does")
    [share] = [part for part in parts if "25%" in words(part)]
    assert "hybrid" in words(share) and re.search(r"\bitems?\b|\bticker-?days?\b", share, re.I), (
        f"Decision: the 25% is of {share.strip()!r}; expected the share of hybrid items with a passage-citing claim "
        f"(5 of the 20 hybrid ticker-days), not of claims and not of all items")


def test_the_unit_is_the_ticker_day_paired_and_clustered():
    items = header_items()
    text = items.get("Unit:", "")
    assert re.search(r"\bticker[- ]?days?\b", text, re.I), (
        f"Unit: {text!r}; expected the unit to be the ticker-day, one ticker on one session (20 of them); the 10 "
        f"tickers are the clusters the interval is computed over, not the unit")
    assert re.search(r"\bpair", text.lower()) and "ticker" in words(text), (
        f"Unit: {text!r}; expected the ticker-day, paired by item (a pair per ticker-day) and clustered by ticker")
    assert re.search(r"\b95%|\b0\.95\b", text + " " + items.get("Primary:", "")), (
        f"Unit: {text!r}, Primary: {items.get('Primary:', '')!r}; expected one of them to name the 95% interval the "
        f"bound is read from")


def test_the_cap_item_states_the_per_arm_cap_the_config_sets(config):
    text = header_items().get("Cap:", "")
    amount = f"{config.max_usd_per_arm:.2f}"
    assert re.search(rf"(?<![\d.])\$?\s?{re.escape(amount)}\b", text), (
        f"Cap: {text!r}; expected it to state the cap the config sets, max_usd_per_arm = {amount} (as ${amount} or "
        f"{amount}): the header and the key are read together, and a cap raised in one and not the other is a cap "
        f"changed after the fact")


@pytest.mark.parametrize("which", ["hybrid", "none"])
def test_the_replay_scores_three_graders_and_the_citation_grader_none(config, tmp_path, which):
    arms = [a for a in config.arms if (a.retrieval is not None) == (which == "hybrid")]
    assert len(arms) == 1, f"arms {[(a.name, a.retrieval) for a in config.arms]}; expected one {which} arm"
    sent: list[dict] = []
    run = fakea.replay(config, arms[0], tmp_path / which, sent)
    means = experiment.means(run)
    assert {g: means.get(g) for g in ("parsed", "claims_valid", "all_claims_valid")} == {
        "parsed": (1.0, 1), "claims_valid": (1.0, 1), "all_claims_valid": (1.0, 1)}, (
        f"the {which} arm's means {means}; expected parsed, claims_valid and all_claims_valid 1.0 over 1 item: the "
        f"recorded reply parses and its 12 claims all pass")
    assert "citation_accuracy" not in means, (
        f"the {which} arm's means {means} hold citation_accuracy; expected no score: the recorded reply cites no "
        f"passage, and no score is not 0.0 or 1.0")


def test_the_citation_grader_says_why_the_recorded_reply_has_no_score():
    [grader] = evals.graders(["citation_accuracy"])
    try:
        score = grader.grade(fakea.sample_of(fakea.recorded()), fakea.expected())
    except CannotGrade as exc:
        assert str(exc).startswith("no_claims"), f"CannotGrade({str(exc)!r}); expected `no_claims...`"
        return
    raise AssertionError(f"citation_accuracy scored the recorded reply {score!r}; expected CannotGrade: none of its "
                         f"12 claims cites a passage, so there is nothing to grade and no score")
