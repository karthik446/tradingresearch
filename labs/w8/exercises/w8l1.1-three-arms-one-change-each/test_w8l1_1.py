"""w8l1.1 three arms, one change each: experiments/routing.toml loads through experiment.load with three or more
pipeline arms on the lab's ten invented tickers, the first a plain baseline (no route, no cache), every other arm the
baseline with exactly one of `route` or `cache` changed; among them a routed arm whose analyze step runs on another
model while its thesis step stays on the baseline model, and a cached arm that adds only a cache TTL; one prompt and
thesis prompt on all; all_claims_valid among the graders; every model the arms name priced by the shipped Anthropic
table; a header comment above the arms that names each arm and, beside each arm but the baseline, the one thing it
changes. Two readings: the loaded Config, and the raw file (the header comment).
"""

import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402
from tradingresearch.providers import anthropic  # noqa: E402

TTLS = tuple(anthropic.CACHE_WRITE)


def loaded() -> experiment.Config:
    try:
        return fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:  # experiment.load names the file by its absolute path; the check by its repo path
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/routing.toml")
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


def test_a_routed_arm_moves_the_analyze_step_and_keeps_the_thesis():
    base, rest = arms()
    routed = [arm for arm in rest if changes(base, arm) == ["route"]]
    assert routed, f"no arm with a `route` table among {[arm.name for arm in rest]}; expected a routed arm"
    steps = {arm.name: (arm.analyze_model, arm.thesis_model) for arm in routed}
    assert [arm for arm in routed if arm.analyze_model != base.model and arm.thesis_model == base.model], (
        f"(analyze model, thesis model) per routed arm {steps}; expected one whose analyze step runs on a model other "
        f"than {base.model} while its thesis step stays on {base.model}: the cheaper model writes the analysis, the "
        f"baseline model still writes the thesis")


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
    missing = [arm.name for arm in (base, *rest) if not any(arm.name in line for line in header)]
    assert not missing, (
        f"the header comment lines above the first [[arms]] name no arm {missing}; expected each arm named, the "
        f"baseline as what the others are read against")
    unsaid = []
    for arm in rest:
        beside = " ".join(" ".join(header[max(i - 1, 0):i + 2]) for i, line in enumerate(header) if arm.name in line)
        said = {"route": ("analyze", arm.route.analyze or ""), "cache": ("cache", arm.cache or "")}
        words = said.get((changes(base, arm) or ["route"])[0])
        if not any(word and word.lower() in beside.lower() for word in words):
            unsaid.append(arm.name)
    assert not unsaid, (
        f"the header names {unsaid} with no word for its one change on that line or the one beside it; expected the "
        f"analyze model (or `analyze`) beside a routed arm, the TTL (or `cache`) beside a cached arm")
    assert not any("TODO(w8l1.1)" in line for line in header), "the TODO(w8l1.1) marker is still in the file"
