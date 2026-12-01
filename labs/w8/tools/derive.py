"""The values ADR-011's typed fields must hold, derived from a replay through the shipped code, never from a constant.

A check reads the learner's table with `fields.read` / `fields.check`, then compares each value with what this module
derives from the replay it is given (`fakea.replay(config)` or the hidden one). Every number comes from the shipped
comparison (`experiment.compare`, McNemar's discordant counts, the cluster-bootstrap interval) and every outcome from
the shipped gate (`gigai_core.gate` with the registered `NoWorseThan` rule), so a table copied from one replay fails
against the other.

    result(run, margin, psi_planned)    the [result] table of w8l3.2
    readings(run)                       the [readings] table of w8l3.3 (`tr usage` and the served models)
    decision(run, margin, psi_planned)  the [decision] table of w8l3.3, derived from the evidence `result` reads

Functions for a later table are added below; the ones here keep their signatures (w8l3.3 builds on `result`).
"""

from __future__ import annotations

import math

from gigai_core import NoWorseThan, gate

import fakea

WITHIN = 0.0005  # a bound or a cost read off a printed block (three or four decimals) is right within this
EPS = 1e-9


def lower_bound(run: fakea.Replay, role: str) -> float:
    """The lower end of the compare block's interval: `role`'s difference against the baseline, sign included."""
    return run.metric(role).ci.lower


def discordant(run: fakea.Replay, role: str) -> int:
    """Items whose `all_claims_valid` differs between `role` and the baseline: McNemar's b + c, the count a learner
    makes by hand from observe's per-item columns."""
    found = run.metric(role).mcnemar
    return found.b + found.c


def items(run: fakea.Replay) -> int:
    """The items per arm the comparison pairs (the `n=` of a compare block)."""
    return run.metric("routed").items


def passes(run: fakea.Replay, role: str, margin: float) -> bool:
    """The registered rule, `NoWorseThan(all_claims_valid, margin, bound="ci_lower")`, applied to `role` against the
    baseline by the shipped gate: the lower bound at or above minus the margin."""
    rule = NoWorseThan(metric=fakea.GRADER, margin=margin, bound="ci_lower")
    found = gate(run.result(role).run, run.result("baseline").run, [rule])
    return found.verdicts[0].passed


def result(run: fakea.Replay, margin: float, psi_planned: float) -> dict[str, object]:
    """The [result] table w8l3.2 grades, from `run` and the pre-registration's `margin` and `psi_planned`.

    A pass is weak when the routed pair's discordant share (discordant items over items) is above the share the items
    were sized for, or when the same-model pair fails the same rule; a fail is never a weak pass."""
    n, routed = items(run), discordant(run, "routed")
    outcome = "passes" if passes(run, "routed", margin) else "fails"
    noise_floor = "passes" if passes(run, "cached", margin) else "fails"
    weak = outcome == "passes" and (routed / n > psi_planned + EPS or noise_floor == "fails")
    return {
        "routed_lower_bound": lower_bound(run, "routed"),
        "margin": margin,
        "outcome": outcome,
        "items": n,
        "routed_discordant": routed,
        "cached_discordant": discordant(run, "cached"),
        "cached_lower_bound": lower_bound(run, "cached"),
        "noise_floor": noise_floor,
        "weak_pass": weak,
        "a_pass_is": "recommendation",
    }


SIZING = 6.19  # items per arm = 6.19 x psi / margin^2: the one-sided sizing the lesson teaches (concepts.md, the sizing)


def readings(run: fakea.Replay) -> dict[str, object]:
    """The [readings] table w8l3.3 grades, through the shipped usage code: the routed arm's saving per ticker-day
    against the baseline (`tr usage --by arm`, the same items on both arms, so the per-arm and the per-ticker-day
    percent agree), the routed arm's step with the larger cost and that cost (`tr usage --by step --run` on its two
    runs), the cached arm's analyze run's cache tokens, and the routed analyze calls the fallback model served."""
    base, routed = run.arm_usage("baseline").cost_usd, run.arm_usage("routed").cost_usd
    costs = {step: run.step_usage("routed", step).cost_usd for step in fakea.STEPS}
    heaviest = max(costs, key=costs.get)
    cached = run.step_usage("cached", "analyze")
    calls, of = run.fallbacks("routed")
    return {
        "saving_pct": 100 * (1 - routed / base),
        "heaviest_step": heaviest,
        "heaviest_step_cost_usd": costs[heaviest],
        "cache_write_tokens": cached.cache_write or 0,
        "cache_read_tokens": cached.cache_read or 0,
        "fallback_calls": calls,
        "fallback_of": of,
    }


def second_run_items(run: fakea.Replay, margin: float) -> int:
    """The items per arm a second run needs: 6.19 x psi / margin^2, rounded up, with psi the larger of the two
    discordant shares this run measured (the routed pair's and the same-model pair's): sized for the noise measured,
    not for the share planned before it."""
    n = items(run)
    psi = max(discordant(run, "routed"), discordant(run, "cached")) / n
    return math.ceil(SIZING * psi / margin**2 - EPS)


def decision(run: fakea.Replay, margin: float, psi_planned: float) -> dict[str, object]:
    """The [decision] table w8l3.3 grades, from the evidence `result` derives (never from the learner's [result]): a
    routed pair that fails the registered rule holds; a pass that is not weak adopts; a weak pass runs again.
    `second_run_items` here is the smallest size the check accepts (up to three times it is a plan); 0 unless the call
    is a second run. The lab changes no code, so `tr daily` is unchanged whatever the call."""
    found = result(run, margin, psi_planned)
    if found["outcome"] == "fails":
        status = "hold"
    else:
        status = "second_run" if found["weak_pass"] else "adopt"
    return {
        "status": status,
        "second_run_items": second_run_items(run, margin) if status == "second_run" else 0,
        "tr_daily": "unchanged",
    }
