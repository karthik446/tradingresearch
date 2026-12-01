"""w8l1.1 three arms, one change each: experiments/routing.toml loads through experiment.load with three or more
pipeline arms on the lab's ten invented tickers, the first a plain baseline (no route, no cache), every other arm the
baseline with exactly one of `route` or `cache` changed; among them a routed arm whose analyze step runs on another
model while its thesis step stays on the baseline model, and a cached arm that adds only a cache TTL; one prompt and
thesis prompt on all; all_claims_valid among the graders; every model the arms name priced by the shipped Anthropic
table; a header comment above the arms that names each arm and, beside each arm but the baseline, the one thing it
changes. Two readings: the loaded Config, and the raw file (the header comment).
"""

import re
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402
from tradingresearch.providers import anthropic  # noqa: E402

TTLS = tuple(anthropic.CACHE_WRITE)
# a TTL written bare or in words; one after `not`, `than`, `instead of` ... (`not the 5-minute default`) is a contrast
TTL_WORDS = {"5m": re.compile(r"(?<![\"`\w-])5m(?![\"`\w])|\b(?:5|five)[- ]minutes?\b"),
             "1h": re.compile(r"(?<![\"`\w-])1h(?![\"`\w])|\b(?:1|one)[- ]hours?\b|\b(?:60|sixty)[- ]minutes?\b")}
CONTRAST = re.compile(r"\b(?:not|no|never|than|vs|versus|against|unlike|instead\s+of|rather\s+than)\b"
                      r"(?:\W+\w+){0,2}\W*\Z")


def loaded() -> experiment.Config:
    try:
        return fakea.capped(20, fakea.load)
    except SystemExit as refusal:  # one sentence for every refusal: the loader's, a TOML the parser rejects, a bare arm
        message = str(refusal)
    pytest.fail(f"experiment.load refused {message}")  # after the except, so the refusal is the one E line


def arms() -> tuple[experiment.Arm, list[experiment.Arm]]:
    """The baseline and the arms after it."""
    config = loaded()
    names = [arm.name for arm in config.arms]
    assert len(config.arms) >= 3, f"arms {names}; expected three or more: a baseline, a routed arm, a cached arm"
    assert len(set(names)) == len(names), f"arms {names}; expected a distinct name on each"
    base, *rest = config.arms
    assert base.route == experiment.Route() and base.cache is None, (
        f"the first arm `{base.name}` has route {base.route} and cache {base.cache!r}; expected the baseline first: "
        f"no route table and no cache, both steps on the config's model")
    return base, rest


def changes(base: experiment.Arm, arm: experiment.Arm) -> list[str]:
    """The fields in which `arm` differs from the baseline, its name aside."""
    return [field for field in ("prompt", "model", "provider", "mode", "drop", "retrieval", "kind", "guards", "inject",
                                "thesis_prompt", "route", "cache") if getattr(arm, field) != getattr(base, field)]


def test_the_config_loads_with_a_plain_baseline_first():
    base, rest = arms()
    kinds = {arm.name: arm.kind for arm in (base, *rest)}
    assert set(kinds.values()) == {"pipeline"}, (
        f"kinds {kinds}; every arm is a pipeline arm (analyze, then a thesis in memory): only a pipeline arm routes "
        f"its steps")
    prompts = {arm.name: (arm.prompt, arm.thesis_prompt) for arm in (base, *rest)}
    assert len(set(prompts.values())) == 1, (
        f"(prompt, thesis prompt) per arm {prompts}; expected one pair on every arm: the arms differ in nothing but "
        f"the route or the cache")


def test_every_other_arm_changes_one_thing_against_the_baseline():
    base, rest = arms()
    changed = {arm.name: changes(base, arm) for arm in rest}
    wrong = {name: fields for name, fields in changed.items() if fields not in (["route"], ["cache"])}
    assert not wrong, (
        f"arms differing from `{base.name}` in {wrong}; expected each arm after the baseline to differ in exactly one "
        f"of `route` or `cache` (and its name), so a difference in its numbers has one cause")


def rates(model: str) -> dict[str, float] | None:
    """The model's row of the shipped Anthropic table (USD per million tokens), or None when it has none (another
    vendor's id, an unknown model: the prices test fails on those, not this one)."""
    try:
        return anthropic.PRICES.get(anthropic.wire_model(model))
    except anthropic.WrongProvider:
        return None


def rate(model: str, kind: str) -> float:
    return rates(model)[kind]


def wire(model: str) -> str:
    """The id the API is sent (`claude-haiku-5-5` for `anthropic/claude-haiku-5.5`): two spellings, one model."""
    try:
        return anthropic.wire_model(model)
    except anthropic.WrongProvider:
        return model


def test_a_routed_arm_moves_the_analyze_step_and_keeps_the_thesis():
    base, rest = arms()
    routed = [arm for arm in rest if changes(base, arm) == ["route"]]
    assert routed, f"no arm with a `route` table among {[arm.name for arm in rest]}; expected a routed arm"
    steps = {arm.name: (arm.analyze_model, arm.thesis_model) for arm in routed}
    moved = [arm for arm in routed if arm.analyze_model != base.model and arm.thesis_model == base.model]
    assert moved, (
        f"(analyze model, thesis model) per routed arm {steps}; expected one whose analyze step runs on a model other "
        f"than {base.model} while its thesis step stays on {base.model}: the cheaper model writes the analysis, the "
        f"baseline model still writes the thesis")
    priced = [arm for arm in moved if rates(arm.analyze_model) and rates(base.model)]
    cheaper = [arm for arm in priced
               if all(rate(arm.analyze_model, kind) < rate(base.model, kind) for kind in ("input", "output"))]
    assert cheaper or not priced, "; ".join(
        f"routed arm `{arm.name}` sends the analyze step to {arm.analyze_model} at ${rate(arm.analyze_model, 'input'):g}/M "
        f"in and ${rate(arm.analyze_model, 'output'):g}/M out, not under the baseline's ${rate(base.model, 'input'):g}/M "
        f"in and ${rate(base.model, 'output'):g}/M out" for arm in priced) + (
        "; expected a cheaper model on the analyze step: the question is whether the cheap model can write the "
        "analysis, and an arm routed to a dearer one measures the opposite experiment")
    circular = [arm for arm in moved if arm.route.fallback and wire(arm.route.fallback) == wire(arm.analyze_model)]
    assert not circular, (
        f"routed arm(s) {[arm.name for arm in circular]} fall back to the model the analyze step already runs on; a "
        f"fallback is the model that takes over when that one's retries are spent, so the same model under another "
        f"spelling (`claude-haiku-5-5` for `claude-haiku-5.5`) is no fallback; "
        f"expected the baseline model (or no `fallback` key)")


def test_a_cached_arm_adds_only_a_cache_ttl():
    base, rest = arms()
    cached = [arm for arm in rest if arm.cache]
    assert cached, f"no arm with `cache` set among {[arm.name for arm in rest]}; expected a cached arm"
    assert [arm for arm in cached if replace(arm, name=base.name, cache=None) == base], (
        f"cached arms {[arm.name for arm in cached]} each differ from `{base.name}` in more than the cache; expected "
        f"one that is the baseline with a cache TTL ({' or '.join(TTLS)}) and nothing else")


def test_the_items_the_graders_and_the_prices():
    config = loaded()
    tickers = sorted(set(config.tickers))
    assert len(tickers) >= 10 and set(tickers) <= set(fakea.TICKERS), (
        f"tickers {config.tickers}; expected ten or more of the lab's invented tickers {fakea.TICKERS}")
    assert config.sessions and set(config.sessions) <= set(fakea.SESSIONS), (
        f"sessions {[str(s) for s in config.sessions]}; expected one or more of the lab's "
        f"{[str(s) for s in fakea.SESSIONS]}, the days labs/w8/data holds headlines for")
    assert "all_claims_valid" in config.graders, (
        f"graders {config.graders}; expected all_claims_valid among them, the metric the pre-registration reads")
    models = experiment.models(config)
    unpriced = ""
    try:
        anthropic.prices(models)
    except (KeyError, anthropic.WrongProvider) as exc:
        unpriced = str(exc)
    assert not unpriced, (
        f"anthropic.prices({models}): {unpriced}; expected every model an arm names (its model, its route's analyze, "
        f"thesis and fallback) in the shipped Anthropic price table")


def test_the_header_names_each_arm_beside_its_one_change():
    base, rest = arms()
    text = fakea.CONFIG.read_text()
    header = [line for line in text.split("[[arms]]", 1)[0].splitlines() if line.startswith("#")]
    names = [arm.name for arm in (base, *rest)]
    missing = [name for name in names if not any(name in line for line in header)]
    assert not missing, (
        f"the header comment lines above the first [[arms]] name no arm {missing}; expected each arm named, the "
        f"baseline as what the others are read against")
    unsaid, stale = [], []
    for arm in rest:
        others = [re.compile(rf"(?<![\w/.-]){re.escape(other)}(?![\w/-])") for other in names if other != arm.name]
        block = []
        for i, line in enumerate(header):
            if arm.name not in line:
                continue
            # the line before (unless it is another arm's entry), the line itself and the lines that follow, until
            # another arm's name starts the next entry
            block += [header[i - 1]] if i and not any(other.search(header[i - 1]) for other in others) else []
            block.append(line)
            for later in header[i + 1:]:
                if any(other.search(later) for other in others):
                    break
                block.append(later)
        beside = " ".join(block).lower()
        for name in sorted(names, key=len, reverse=True):  # an arm's name is no word for its change (`cached`)
            beside = re.sub(rf"(?<![\w/.-]){re.escape(name.lower())}(?![\w/-])", " ", beside)
        quoted = [ttl for ttl in TTLS if f'"{ttl}"' in beside or f"`{ttl}`" in beside]
        worded = [ttl for ttl, form in TTL_WORDS.items() if ttl in TTLS
                  for m in form.finditer(beside) if not CONTRAST.search(beside[:m.start()])]
        said = {"route": ("analyze", arm.route.analyze or ""), "cache": ("cache", arm.cache or "")}
        words = said.get((changes(base, arm) or ["route"])[0])
        if not (any(word and word.lower() in beside for word in words) or (arm.cache and arm.cache in worded)):
            unsaid.append(arm.name)
        if arm.cache and ((quoted and arm.cache not in quoted) or any(ttl != arm.cache for ttl in worded)):
            stale.append(f"`{arm.name}` has cache = {arm.cache!r}, the header says {sorted(set(quoted + worded))}")
    assert not unsaid, (
        f"the header names {unsaid} with no word for its one change on that line, the one before it or the lines "
        f"after it up to the next arm's (the arm's own name is not that word); expected the analyze model (or "
        f"`analyze`) beside a routed arm, the TTL (or `cache`) beside a cached arm")
    assert not stale, (
        f"the header's TTL is not the arm's: {'; '.join(stale)}; expected the header to say the TTL the arm has, "
        f"quoted, bare (`5m`) or in words (`5-minute`), or none (a reader trusts the header, and a TTL edited in "
        f"quotes but left in words still says the old one)")
    assert "TODO(w8l1.1)" not in text, "the TODO(w8l1.1) marker is still in the file"
