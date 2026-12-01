"""w8l3.2 the rule by hand: a `**Result...**` paragraph in docs/adr/ADR-011-*.md, between the routing table and
`**Decision.**`, whose first sentence applies the registered rule by hand (the routed pair's lower bound against the
margin the pre-registration wrote, and the outcome that comparison gives); then the discordant share psi of the
routed pair and of the same-model pair, each tied to its arm, and the same-model pair's lower bound; and, when psi
is above the planned share or the same-model pair fails the same rule, the pass named and not called a proof. The
numbers are read against the lab's replay through the shipped comparison; the same paragraph must fail against a
second replay. No call is made.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

NUMBER = re.compile(r"(?<![\w.-])-?\d+(?:\.\d+)?")
COUNT = re.compile(r"(?<![\w.-])(\d+)\s*(?:of|/|out of|in|over)\s*(\d+)")
PASS = re.compile(r"\b(?:pass(?:es|ed)?|holds|met|clears?|cleared|satisfied)\b", re.IGNORECASE)
FAIL = re.compile(r"(?<!not )\b(?:fails?|failed)\b|\b(?:cannot|can not|does not (?!fail)|not shown|not met|not pass)", re.IGNORECASE)
PROOF = re.compile(r"\b(?:proof|proves?|proved|proven)\b", re.IGNORECASE)
DENIES = re.compile(r"\b(?:not|no|never|cannot)\b|n't\b|\bneither\s+(?:a\s+)?$|\b(?:nothing|none|nobody)\b(?:\W+\w+){0,3}\W*$",
                    re.IGNORECASE)
PROVES_NOTHING = re.compile(r"\s+(?:nothing|little|none)\b", re.IGNORECASE)
NOT_ASIDE = re.compile(r",\s*not\s+[^,]{1,40},", re.IGNORECASE)
PSI_WORDS = re.compile(r"ψ|\bpsi\b|discordan|disagree", re.IGNORECASE)
LOWER = re.compile(r"lower bound|lower end|low end|lower limit|bottom of", re.IGNORECASE)


def record() -> str:
    text = fakea.adr_text()
    if text is None:
        pytest.fail("no docs/adr/ADR-011-*.md; expected the model-routing ADR, named ADR-011-<slug>.md")
    return text.replace("−", "-")


def config() -> experiment.Config:
    try:
        return fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/routing.toml")
    pytest.fail(f"experiment.load refused {message}; the rule is applied to the config's arms")


def replay(cfg: experiment.Config, hidden: bool = False) -> fakea.Replay:
    try:
        return fakea.replay(cfg, hidden)
    except SystemExit as refusal:
        pytest.fail(str(refusal))


def must(ok: bool, message: str) -> None:
    """A plain AssertionError: pytest's rewritten `assert` would print the replay's number beside the message."""
    if not ok:
        raise AssertionError(message)


def result(text: str) -> str:
    """The **Result...** paragraph, whitespace collapsed; it stands after the pre-registration and before **Decision.**"""
    paragraph = fakea.paragraph(text, "**Result")
    if paragraph is not None:
        paragraph = re.sub(r"^[^*\n]{0,80}?\*\*\s*", "", paragraph, count=1)
    must(paragraph is not None, "no **Result...** paragraph; the rule applied by hand goes after the routing table, before **Decision.**")
    must("**Decision." in text, "no **Decision.** label; the Result stands before it")
    must(text.index("**Result") < text.index("**Decision."), "the **Result...** paragraph stands after **Decision.**; the decision is read off the result, so the result comes first")
    must("**Pre-registration" in text and text.index("**Pre-registration") < text.index("**Result"),
         "the **Result...** paragraph stands before the pre-registration; the rule is registered first, then applied")
    return paragraph


def margin(text: str) -> float:
    prereg = fakea.paragraph(text, "**Pre-registration") or ""
    found = fakea.MARGIN.search(prereg)
    must(found is not None, "the pre-registration names no margin; the rule is applied against the margin it registered")
    return float(found.group(1))


def planned_psi(text: str) -> float | None:
    found = fakea.PSI.search(fakea.paragraph(text, "**Pre-registration") or "")
    return float(found.group(1)) / (100 if found.group(2) else 1) if found else None


def numbers(sentence: str) -> list[float]:
    return [float(n) for n in NUMBER.findall(sentence)]


def near(values: list[float], truth: float, within: float = 0.0005) -> bool:
    return any(abs(v - truth) <= within + 1e-9 for v in values)


def names(cfg: experiment.Config) -> dict[str, re.Pattern]:
    """The arm names as words (a model name like claude-sonnet-5.5 does not count as the arm `sonnet`)."""
    return {arm.name: re.compile(rf"(?<![\w/.-]){re.escape(arm.name)}(?![\w/.-])", re.IGNORECASE) for arm in cfg.arms}


def nearest_arm(sentence: str, at: int, patterns: dict[str, re.Pattern], skip: str) -> str | None:
    """The arm name (other than `skip`, the baseline) closest to position `at` in the sentence."""
    hits = [(min(abs(m.start() - at), abs(m.end() - at)), name) for name, pattern in patterns.items() if name != skip
            for m in pattern.finditer(sentence)]
    return min(hits)[1] if hits else None


def share_of(sentence: str, count: int, n: int) -> list[int]:
    """Positions in the sentence where the discordant share `count` of `n` is written, as a count, share or percent."""
    found = [m.start() for m in COUNT.finditer(sentence) if int(m.group(1)) == count and int(m.group(2)) == n]
    for m in NUMBER.finditer(sentence):
        value, decimals = float(m.group()), len(m.group().partition(".")[2])
        tail = sentence[m.end():].lstrip()
        if tail.startswith("%"):
            value, decimals = value / 100, decimals + 2
        if decimals >= 2 and abs(value - count / n) <= 0.5 * 10 ** -decimals + 1e-9:
            found.append(m.start())
    return found


def check_the_rule(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """The opening of **Result** (the first sentence, or the first two when the bound is in the second): the routed
    pair's lower bound, the registered margin, and the outcome they give."""
    sentences = fakea.sentences(result(text))
    m, metric = margin(text), run.metric("routed")
    first = " ".join(sentences[:1 if near(numbers(sentences[0]), metric.ci.lower) else 2])
    found = numbers(first)
    must(near(found, metric.ci.lower), f"the first sentence of **Result** (or the first two) does not quote the lower bound of "
         f"`{run.names['routed']}` against `{run.names['baseline']}` (the CI of the compare block, three decimals); it reads: {first!r}")
    must(near(found, m) or near(found, -m), f"the opening of **Result** does not name your pre-registration's margin ({m:g}); it reads: {first!r}")
    passes = metric.ci.lower >= -m - 1e-9
    stated_pass, stated_fail = bool(PASS.search(first)) and not FAIL.search(first), bool(FAIL.search(first))
    must(stated_pass or stated_fail, f"the opening of **Result** states no outcome (passes, or fails / cannot show); it reads: {first!r}")
    must(stated_pass == passes, "the opening's outcome contradicts the bound it quotes against your margin: the rule passes when "
         f"the lower bound is above -margin and fails when it is below; it reads: {first!r}")


def check_psi_and_the_noise_floor(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """psi for the routed and the same-model pair, each tied to its arm by name, and the same-model pair's lower bound."""
    sentences, patterns, base = fakea.sentences(result(text)), names(cfg), run.names["baseline"]
    for role in ("routed", "cached"):
        name, metric = run.names[role], run.metric(role)
        discordant = metric.mcnemar.b + metric.mcnemar.c
        tied = [s for s in sentences if PSI_WORDS.search(s)
                and any(nearest_arm(s, at, patterns, base) == name for at in share_of(s, discordant, metric.items))]
        must(tied, f"no sentence ties `{name}` to its discordant share (the items whose {fakea.GRADER} differs between "
             f"`{name}` and `{base}`, over the items: a share, a percent or `k of n`, beside the arm's name)")
    cached, lower = run.names["cached"], run.metric("cached").ci.lower
    must(any(patterns[cached].search(s) and LOWER.search(s) and near(numbers(s), lower) for s in sentences),
         f"no sentence names the `{cached}` pair's lower bound (the CI of its compare block against `{base}`, three decimals), "
         "the same-model pair read under the same rule as the noise floor")


def called_proof(sentence: str) -> bool:
    """A proof word no negation governs: not / no / never / cannot / n't earlier in its own clause (a `, not noise,` aside
    before it set apart), `neither` right before it, nothing / none / nobody at most three words before it, or `nothing` /
    `little` / `none` right after it. A negation in another clause, or after the word, denies nothing."""
    for found in PROOF.finditer(sentence):
        starts = [b.end() for b in fakea.CLAUSE_BREAK.finditer(sentence, 0, found.start())]
        before = NOT_ASIDE.sub(" ", sentence[max(starts, default=0):found.start()])
        if not (DENIES.search(before) or PROVES_NOTHING.match(sentence, found.end())):
            return True
    return False


def denied_proof(sentence: str) -> bool:
    return PROOF.search(sentence) is not None and not called_proof(sentence)


def check_not_a_proof(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """A pass with psi above plan, or with the same-model pair failing the same rule, is named and not called a proof."""
    sentences, m = fakea.sentences(result(text)), margin(text)
    for s in sentences:
        must(not called_proof(s), f"a sentence calls the pass a proof: {s!r}; one run at this n with its noise floor is "
             "evidence, not proof (a proof word counts as denied only when not / no / never / cannot stands before it in "
             "its own clause, outside a `, not noise,` aside, nothing / none stands within three words before it, or nothing / "
             "little follows it: "
             "`nothing more is needed` later in the sentence denies nothing)")
    routed, cached, plan = run.metric("routed"), run.metric("cached"), planned_psi(text)
    psi = (routed.mcnemar.b + routed.mcnemar.c) / routed.items
    weak = (plan is not None and psi > plan + 1e-9) or cached.ci.lower < -m - 1e-9
    if routed.ci.lower >= -m - 1e-9 and weak:
        must(any(PASS.search(s) and (denied_proof(s) or re.search(r"\bcannot\b", s, re.IGNORECASE)) for s in sentences),
             "the pass is reported but no sentence names it beside `not a proof` or `cannot`: psi above the planned share, or a same-model "
             "pair that fails the same rule, makes a pass weak evidence, and the record says so in one sentence")


@pytest.mark.lab
def test_the_first_sentence_applies_the_rule_by_hand():
    check_the_rule(record(), config(), replay(config()))


@pytest.mark.lab
def test_psi_for_both_pairs_and_the_noise_floor_s_bound():
    check_psi_and_the_noise_floor(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_pass_is_not_called_a_proof():
    check_not_a_proof(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_paragraph_is_this_run_s_not_any_run_s():
    """A second replay (labs/w8/data/replay-hidden.json): the same bound and shares must not pass against another run."""
    text, cfg = record(), config()
    for check in (check_the_rule, check_psi_and_the_noise_floor):
        with pytest.raises(AssertionError):
            check(text, cfg, replay(cfg, hidden=True))
