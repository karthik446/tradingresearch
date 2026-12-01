"""w4l3.2 the tools arm in the experiment: run_arms runs a mode = tools arm through run_tools on the arm's provider
(its pin too), refuses a grader that is not code beside it before any call, saves every sample in the arm's run file,
stores each parsed item with every claim that passes the checks, and stores the route of the exchange's first user
turn.

Two items, FAKEA and FAKEB (fakea.other: the same context under another ticker). The replies are the recording or
edits of it (tools/fakea.py `answer`): `turn1` asks for a tool, `turn2` is the final JSON. A config with two arms
lists ten tickers, because a two-arm config needs ten clusters; the items are still FAKEA and FAKEB. Storing an
analysis counts its context tokens with a tokenizer that is not on disk, so the checks pin that count, as the repo's
tests do. The replay answers HTTP 400 from request 13 on.
"""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402
from gigai_core import open_run  # noqa: E402
from gigai_core.graders.protocol import CannotGrade  # noqa: E402

from tradingresearch import analyze as an  # noqa: E402
from tradingresearch import evals  # noqa: E402
from tradingresearch import experiment as ex  # noqa: E402
from tradingresearch import journal  # noqa: E402

SESSION = date(2026, 11, 13)
TEN = ("FAKEA", "FAKEB", "FAKEC", "FAKED", "FAKEE", "FAKEF", "FAKEG", "FAKEH", "FAKEI", "FAKEJ")


@pytest.fixture(autouse=True)
def pinned_tokens(monkeypatch):
    monkeypatch.setattr(an, "context_tokens", lambda system, prompt: 1600)


def served_by(*hosts: str):
    """`edit` for fakea.replaying: request i is answered as served by hosts[i]."""
    def edit(n: int, body: dict) -> dict:
        body["provider"] = hosts[n % len(hosts)]
        return body
    return edit


def run_arms(tmp_path, modes, replies, graders=("parsed",), cycle=False, edit=None, tickers=("FAKEA", "FAKEB"),
             pin=None):
    """run_arms on FAKEA and FAKEB: (results or the SystemExit raised, request bodies sent, stored analyses). With
    `pin`, the last arm gets `[arms.provider] only = [pin]`."""
    sent: list[dict] = []
    provider = fakea.replaying(sent, replies, cycle=cycle, edit=edit)
    config = fakea.experiment(tmp_path / "arms.toml", graders=graders, modes=modes, tickers=tickers)
    if pin:
        with (tmp_path / "arms.toml").open("a") as fh:
            fh.write(f'[arms.provider]\nonly = ["{pin}"]\n')
        config = ex.load(tmp_path / "arms.toml")
    conn = journal.connect(tmp_path / "journal.db")
    try:
        result = ex.run_arms(conn, config, [fakea.context(), fakea.other()], provider, fakea.prices(), tmp_path)
    except SystemExit as exc:
        result = exc
    except Exception as exc:  # noqa: BLE001 - reported here
        raise AssertionError(f"run_arms raised {exc!r} for arms {list(modes)}: a tools arm runs through run_tools; "
                             f"only a config it refuses stops it, and that stop is a SystemExit") from None
    return result, sent, journal.analyses(conn, SESSION, "main")


def finished(result, what: str) -> list:
    assert not isinstance(result, SystemExit), f"{what}: run_arms refused the config: {result}"
    return result


def test_a_tools_arm_runs_the_loop_and_stores_each_parsed_item(tmp_path):
    result, sent, stored = run_arms(tmp_path, ("tools",), ("turn1", "turn2"), cycle=True)
    [arm] = finished(result, "one tools arm")
    assert (len(sent), arm.run.record.calls_made) == (4, 4), (
        f"{len(sent)} requests sent and the run records {arm.run.record.calls_made} calls; each item's loop asks for a "
        f"tool and then answers, so 2 calls each, 4 in all")
    assert all(body.get("tools") for body in sent), "a tools arm request went out with no tools offered"
    assert (arm.analyses, sorted(a.ticker for a in stored)) == (2, ["FAKEA", "FAKEB"]), (
        f"{arm.analyses} analyses counted and {sorted(a.ticker for a in stored)} stored; both items parsed, so both "
        f"are stored, as a fixed arm's are")
    assert arm.path.exists(), f"the run file {arm.path} was not saved"
    graded = sorted((s.grader_id, s.value) for s in arm.run.scores)
    assert graded == [("parsed", 1.0), ("parsed", 1.0)], (
        f"the tools arm's scores (grader, value): {graded}; the config's graders, parsed here, score each "
        f"succeeded sample of a tools arm as they do a fixed arm's")


def test_a_tools_arm_is_scored_by_every_grader_of_the_config(tmp_path):
    result, _, _ = run_arms(tmp_path, ("tools",), ("turn1", "turn2"), graders=("parsed", "claims_valid"), cycle=True)
    [arm] = finished(result, "one tools arm, graders parsed and claims_valid")
    got = sorted(s.grader_id for s in arm.run.scores)
    assert got == ["claims_valid", "claims_valid", "parsed", "parsed"], (
        f"the config's graders are parsed and claims_valid, and the tools arm's scores come from {got}; expected one "
        f"score per grader for each of the two succeeded samples: a tools arm is graded by the same graders as a "
        f"fixed arm, every one of them")


def test_the_run_file_holds_every_sample_the_run_made(tmp_path):
    result, _, _ = run_arms(tmp_path, ("tools",), ("turn1", "turn2", "failed"), cycle=True)
    [arm] = finished(result, "one tools arm, FAKEB's first call failing")
    want = [(s.item_id, s.outcome, len(s.model_spans)) for s in arm.run.samples]
    try:
        got = [(s.item_id, s.outcome, len(s.model_spans)) for s in open_run(arm.path).samples]
    except Exception as exc:  # noqa: BLE001 - reported here
        got = f"a file that does not read back ({type(exc).__name__}: {exc})"
    assert got == want, (
        f"the saved run file holds (item, outcome, model calls) {got}; the run made {want}. The run file is the "
        f"arm's record: every sample the run made is saved in it, a failed one too, so it can be read back later")


def test_each_analysis_stores_every_accepted_claim_of_its_sample(tmp_path):
    result, _, stored = run_arms(tmp_path, ("tools",), ("turn1", "turn2"), cycle=True)
    [arm] = finished(result, "one tools arm")
    ctxs = {ctx.ticker: ctx for ctx in (fakea.context(), fakea.other())}
    samples = {s.trace_id: s for s in arm.run.samples}
    for a in stored:
        sample = samples[a.sample_trace_id]
        accepted = an.validate_claims(sample.output_parsed, ctxs[a.ticker].values(), a.analysis_id)[0]
        want = [(c.text, c.value, c.unit, c.source_ids) for c in accepted]
        got = [(c.text, c.value, c.unit, c.source_ids) for c in a.claims]
        assert got == want, (
            f"{a.ticker}'s stored analysis holds {len(got)} claims; of the {len(sample.output_parsed['claims'])} "
            f"claims in its sample's reply, {len(want)} pass the claim checks. run_arms stores each parsed sample as "
            f"it came back, and storing keeps every claim that passes the checks, not a selection of them")


def test_a_fixed_and_a_tools_arm_run_side_by_side(tmp_path):
    replies = ("turn2", "turn2", "turn1", "turn2", "turn1", "turn2")
    result, sent, stored = run_arms(tmp_path, ("fixed", "tools"), replies, tickers=TEN,
                                    edit=served_by("Anthropic", "Azure", "Google"))
    arms = finished(result, "a fixed and a tools arm")
    got = [(a.arm.mode, a.run.record.calls_made, a.analyses) for a in arms]
    assert got == [("fixed", 2, 2), ("tools", 4, 2)], (
        f"(mode, calls, stored) per arm: {got}; expected the fixed arm on core run, one call per item, then the tools "
        f"arm through the loop, two calls per item, each storing both items")
    offered = [bool(body.get("tools")) for body in sent]
    assert offered == [False, False, True, True, True, True], (
        f"tools offered per request: {offered}; the fixed arm sends the context and no tools, the tools arm offers "
        f"them on every call")
    fixed = {a.ticker: a.provider_route for a in stored if a.run_id == arms[0].run.record.run_id}
    assert fixed == {"FAKEA": "openrouter:Anthropic", "FAKEB": "openrouter:Azure"}, (
        f"the fixed arm's stored routes {fixed}; its calls for FAKEA and FAKEB were served by Anthropic and Azure. A "
        f"fixed arm's exchange begins with the item's prompt, so that is the turn to ask the route of")


def test_each_item_is_stored_with_the_route_of_its_own_exchange(tmp_path):
    result, sent, stored = run_arms(tmp_path, ("tools",), ("turn2",), edit=served_by("Azure", "Google"))
    finished(result, "one tools arm, each item answered at once")
    routes = {a.ticker: a.provider_route for a in stored}
    assert routes == {"FAKEA": "openrouter:Azure", "FAKEB": "openrouter:Google"}, (
        f"stored routes {routes}; each item answered on its first call, FAKEA's served by Azure and FAKEB's by "
        f"Google. The adapter logs a route under the exchange's user turn, and in tools mode that turn is the "
        f"item's tools prompt, not the item's dataset prompt (asking for that one gives openrouter:unknown)")


def test_a_pinned_tools_arm_sends_its_pin_on_every_call(tmp_path):
    result, sent, stored = run_arms(tmp_path, ("tools",), ("turn1", "turn2"), cycle=True, pin="azure")
    finished(result, "one tools arm pinned to azure")
    pins = [body.get("provider") for body in sent]
    assert len(sent) == 4 and all((p or {}).get("only") == ["azure"] for p in pins), (
        f"the tools arm has [arms.provider] only = [\"azure\"] and its {len(sent)} requests carried provider {pins}; "
        f"expected only ['azure'] in every one: an arm's pin holds for the provider it runs on, so a pinned tools "
        f"arm sends it on each call of the loop, as a pinned fixed arm does")


class LabRater:
    """A grader of kind model that is not p1_judge."""

    id, version, kind = "lab_rater", "1", "model"

    def grade(self, sample, expected):
        raise CannotGrade("a lab rater grades nothing")


class LabLabels:
    """A grader of kind human: a person's labels."""

    id, version, kind = "lab_labels", "1", "human"

    def grade(self, sample, expected):
        raise CannotGrade("no labels yet")


@pytest.mark.parametrize("modes,judge", [(("tools",), "p1_judge"), (("fixed", "tools"), "p1_judge"),
                                         (("tools",), "lab_rater"), (("tools",), "lab_labels")],
                         ids=["tools-arm", "tools-arm-second", "another-model-grader", "a-human-grader"])
def test_a_model_grader_beside_a_tools_arm_is_refused_before_any_call(tmp_path, monkeypatch, modes, judge):
    monkeypatch.setitem(evals.GRADERS, "lab_rater", LabRater)
    monkeypatch.setitem(evals.GRADERS, "lab_labels", LabLabels)
    result, sent, stored = run_arms(tmp_path, modes, ("turn2",), graders=("parsed", judge), tickers=TEN)
    assert isinstance(result, SystemExit) and sent == [], (
        f"arms {list(modes)} graded by parsed and {judge} (kind {evals.GRADERS[judge].kind}): run_arms "
        f"{'refused' if isinstance(result, SystemExit) else 'ran'} after {len(sent)} requests. A tools arm is graded "
        f"by code only, so a config with any other grader is refused (SystemExit) before the first arm, with no "
        f"request sent")
    assert stored == [], f"a refused config stored {len(stored)} analyses"


def test_a_model_grader_on_a_fixed_only_config_still_runs(tmp_path):
    result, sent, stored = run_arms(tmp_path, ("fixed",), ("turn2",), graders=("parsed", "p1_judge"))
    [arm] = finished(result, "one fixed arm graded by parsed and p1_judge")
    assert (len(sent), arm.analyses) == (2, 2), (
        f"{len(sent)} requests and {arm.analyses} analyses; the refusal is for a tools arm only: a fixed arm with a "
        f"model grader runs as before")


def test_a_tools_arm_that_never_stops_makes_at_most_the_cap_per_item(tmp_path):
    result, sent, stored = run_arms(tmp_path, ("tools",), ("turn1",))
    [arm] = finished(result, "every reply asks for a tool")
    per_item = [sum(1 for body in sent if any(m.get("content") == an.tools_prompt(ctx) for m in body["messages"]))
                for ctx in (fakea.context(), fakea.other())]
    assert per_item == [an.MAX_TOOL_TURNS] * 2, (
        f"every reply asks for a tool; FAKEA got {per_item[0]} calls and FAKEB {per_item[1]}: each item's loop stops "
        f"at MAX_TOOL_TURNS = {an.MAX_TOOL_TURNS} ({fakea.STOP_AFTER + 1} is where the replay itself gives up)")
    assert (arm.analyses, stored) == (0, []), f"{arm.analyses} analyses from samples that never answered"
