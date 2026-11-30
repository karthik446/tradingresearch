"""w8l1.2 the cap off the pre-flight: experiments/routing.toml's max_usd_per_arm is read against the shipped
pre-flight run on the lab's invented ticker-days, the way `tr exp run` runs it before its first call. Three readings:
the plan at the learner's cap, which must not refuse (no arm's floor over the cap); the plan with no cap, whose
largest floor the cap must not exceed by more than a quarter (a cap read off the pre-flight, not copied from a design
note); and the refusal at the probe cap of $0.01, whose per-arm lines must each name a floor the cap clears. No call
is made: the pre-flight prices requests, it sends none.
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

SLACK = 1.25  # a cap up to a quarter above the largest floor is read off the pre-flight; more is a design note's
FLOOR_LINE = re.compile(r"arm (\S+): conservative pre-flight \$([\d.]+)")


def loaded() -> experiment.Config:
    try:
        return fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:  # experiment.load names the file by its absolute path; the check by its repo path
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/routing.toml")
    pytest.fail(f"experiment.load refused {message}")  # after the except, so the refusal is the one E line


def floors(config: experiment.Config) -> dict[str, float]:
    try:
        worst = fakea.capped(60, fakea.worst, config)
    except SystemExit as refusal:
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/routing.toml")
        worst = None
    assert worst is not None, f"the pre-flight could not stage the arms: {message}"
    return {name: w.floor for name, w in worst.items()}


def test_the_plan_at_your_cap_does_not_refuse():
    config = loaded()
    cap = config.max_usd_per_arm
    over = {name: floor for name, floor in floors(config).items() if floor > cap}
    lines = "; ".join(f"arm `{name}`: floor ${floor:.6f}" for name, floor in over.items())
    assert not over, (
        f"max_usd_per_arm ${cap:.2f} is under the pre-flight floor of {len(over)} arm(s) ({lines}): `tr exp run` "
        f"would exit 2 before its first call; expected a cap no arm's floor is over")


def test_the_cap_is_read_off_the_pre_flight_not_a_design_note():
    config = loaded()
    cap = config.max_usd_per_arm
    name, floor = max(floors(config).items(), key=lambda item: item[1])
    assert cap <= SLACK * floor, (
        f"max_usd_per_arm ${cap:.2f} is more than a quarter above the largest pre-flight floor (arm `{name}`, "
        f"${floor:.6f}); expected a cap read off the refusal at the probe cap, close above the largest floor, not a "
        f"number carried over from a design note or another experiment")


def test_the_refusal_at_the_probe_cap_names_every_arm_with_a_floor_your_cap_clears():
    config = loaded()
    cap = config.max_usd_per_arm
    try:
        message = fakea.capped(60, fakea.refusal, config)
    except SystemExit as refusal:
        message = f"could not stage: {refusal}"
    assert message and not message.startswith("could not stage"), (
        f"the pre-flight at the probe cap ${fakea.PROBE_CAP:.2f} {message or 'refused nothing'}; expected every arm "
        f"over it, each with its floor")
    named = {name: float(floor) for name, floor in FLOOR_LINE.findall(message)}
    unnamed = [arm.name for arm in config.arms if arm.name not in named]
    assert not unnamed, f"the refusal at ${fakea.PROBE_CAP:.2f} names no floor for {unnamed}; expected one per arm"
    under = {name: floor for name, floor in named.items() if floor > cap}
    assert not under, (
        f"max_usd_per_arm ${cap:.2f} is under the floor the refusal names for {under}; expected the cap at or above "
        f"every floor the refusal prints")
    assert "TODO(w8l1.2)" not in fakea.CONFIG.read_text(), "the TODO(w8l1.2) marker is still in the file"
