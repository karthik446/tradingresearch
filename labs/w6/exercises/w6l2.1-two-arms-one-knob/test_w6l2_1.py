"""w6l2.1 two arms, one knob: experiments/retrieval.toml loads (experiment.load) with two arms that differ in one
thing. Both ask prompt analyze-3 of the config's model, mode fixed, nothing dropped; the arm `none` has no retrieval
knob, the arm `hybrid` retrieves the top 5 hybrid passages from the pinned index (the digest the stub's comment
gives). Replayed at $0 through the real adapter (tools/fakea.py `replay`), the hybrid arm's request is the recorded
analyze-3 request byte for byte, and the none arm's is the same request without the passages.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import analyze as an, experiment, masking  # noqa: E402

INDEX = "sha256:71917448df40d8bedb619d7937e674591cb3124fcf38a3a12b66758136e761eb"


@pytest.fixture(scope="module")
def config():
    try:
        return experiment.load(fakea.CONFIG)
    except SystemExit as exc:
        raise AssertionError(f"experiment.load refused {fakea.CONFIG}: {exc}") from None


def arms(config) -> tuple:
    """(the arm without retrieval, the arm with the hybrid knob)."""
    assert len(config.arms) == 2, f"{fakea.CONFIG} has {len(config.arms)} arms {[a.name for a in config.arms]}; expected 2"
    none = [a for a in config.arms if a.retrieval is None]
    hybrid = [a for a in config.arms if a.retrieval is not None]
    assert len(none) == 1 and len(hybrid) == 1, (
        f"arms {[(a.name, a.retrieval) for a in config.arms]}; expected one arm without a retrieval knob and one with")
    assert (none[0].name, hybrid[0].name) == ("none", "hybrid"), (
        f"the arm without a knob is named {none[0].name!r} and the arm with it {hybrid[0].name!r}; expected 'none' "
        f"and 'hybrid': the chapter, observe and ADR-009 read the arms by these names")
    return none[0], hybrid[0]


def test_two_arms_that_differ_in_the_knob_only(config):
    none, hybrid = arms(config)
    for arm in (none, hybrid):
        assert (arm.prompt, arm.model, arm.mode, tuple(arm.drop)) == ("analyze-3", none.model, "fixed", ()), (
            f"arm {arm.name!r}: prompt {arm.prompt!r}, model {arm.model!r}, mode {arm.mode!r}, drop {list(arm.drop)}; "
            f"expected analyze-3, the same model as the other arm ({none.model!r}), mode fixed and nothing dropped: "
            f"the two arms differ in the passages only")
    assert (hybrid.retrieval.mode, hybrid.retrieval.k) == ("hybrid", 5), (
        f"arm {hybrid.name!r} retrieves {hybrid.retrieval.mode!r} k {hybrid.retrieval.k}; expected hybrid k 5")
    assert hybrid.retrieval.index == INDEX, (
        f"arm {hybrid.name!r} pins index {hybrid.retrieval.index!r}; expected the digest the author's build printed, "
        f"{INDEX}: the paid run reads one pinned index, not whatever is in the data dir")


def test_the_hybrid_arm_sends_the_recorded_request(config, tmp_path):
    _, hybrid = arms(config)
    sent: list[dict] = []
    fakea.replay(config, hybrid, tmp_path / "hybrid", sent, graders=["parsed"])
    assert len(sent) == 1, f"the hybrid arm sent {len(sent)} requests on one item; expected 1"
    recorded = fakea.load("analyze3.request")
    body = sent[0]
    assert body["model"] == recorded["model"], (
        f"the hybrid arm asked {body['model']!r}; the recorded request asked {recorded['model']!r}")
    user = fakea.user_turn(body)
    assert masking.PASSAGES in user, (
        f"the hybrid arm's user turn has no {masking.PASSAGES!r} block; expected the retrieved passages before the "
        f"prompt's closing line, as the recorded request has them")
    assert body == recorded, (
        f"the hybrid arm's request differs from the recorded one in "
        f"{[k for k in set(body) | set(recorded) if body.get(k) != recorded.get(k)]}; expected the same request byte "
        f"for byte: same model, same prompt version, same passages in the same place")


def test_the_none_arm_sends_the_same_request_without_passages(config, tmp_path):
    none, _ = arms(config)
    sent: list[dict] = []
    fakea.replay(config, none, tmp_path / "none", sent, graders=["parsed"])
    assert len(sent) == 1, f"the none arm sent {len(sent)} requests on one item; expected 1"
    recorded = fakea.load("analyze3.request")
    body = sent[0]
    user = fakea.user_turn(body)
    assert masking.PASSAGES not in user, f"the none arm's user turn holds a {masking.PASSAGES!r} block; expected none"
    assert fakea.system_turn(body) == fakea.system_turn(recorded), "the none arm's system turn is not the recorded one"
    assert {k: v for k, v in body.items() if k != "messages"} == {k: v for k, v in recorded.items() if k != "messages"}, (
        f"the none arm's request differs from the recorded one outside the messages in "
        f"{[k for k in set(body) | set(recorded) if k != 'messages' and body.get(k) != recorded.get(k)]}")
    prompt = an.item_for(fakea.context()).prompt
    assert user == prompt, (
        f"the none arm's user turn ({len(user)} chars) is not the FAKEA analyze-3 prompt without passages "
        f"({len(prompt)} chars)")
