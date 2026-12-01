"""w8l3.2 the rule by hand, as typed fields: a ```toml `[result]` table in docs/adr/ADR-011-*.md (labs/w8/tools/fields.py
reads it) and a `**Result...**` paragraph between the pre-registration and `**Decision.**`. Each value is read against
the lab's replay through the shipped comparison and the shipped gate (labs/w8/tools/derive.py): the routed pair's lower
bound, the margin your `[preregistration]` registered, the outcome of the registered rule, the items, the discordant
counts of both pairs, the same-model pair's bound and its outcome under the same rule, whether the pass is weak, and
what a pass is. The paragraph's words are written for the reader and are not graded; the call and the evidence are the
fields. The same table must fail against a second replay. No call is made.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import derive  # noqa: E402
import fakea  # noqa: E402
import fields  # noqa: E402

from tradingresearch import experiment  # noqa: E402

SCHEMA = {
    "routed_lower_bound": fields.FLOAT,
    "margin": fields.FLOAT,
    "outcome": ("passes", "fails"),
    "items": fields.INT,
    "routed_discordant": fields.INT,
    "cached_discordant": fields.INT,
    "cached_lower_bound": fields.FLOAT,
    "noise_floor": ("passes", "fails"),
    "weak_pass": fields.BOOL,
    "a_pass_is": ("recommendation", "proof"),
}


def record() -> str:
    text = fakea.adr_text()
    if text is None:
        pytest.fail("no docs/adr/ADR-011-*.md; expected the model-routing ADR, named ADR-011-<slug>.md")
    return text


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


def check_order(text: str) -> None:
    """The **Result...** label after the pre-registration and before **Decision.**, as the shipped test reads labels."""
    must("**Result" in text, "no **Result...** paragraph; the rule applied by hand goes after the routing table, before **Decision.**")
    must("**Decision." in text, "no **Decision.** label; the Result stands before it")
    must(text.index("**Result") < text.index("**Decision."), "the **Result...** paragraph stands after **Decision.**; the "
         "decision is read off the result, so the result comes first")
    must("**Pre-registration" in text and text.index("**Pre-registration") < text.index("**Result"),
         "the **Result...** paragraph stands before the pre-registration; the rule is registered first, then applied")


def tables(text: str) -> dict:
    """Every ```toml block of the record, each read on its own and the tables gathered; the [result] table checked
    against its schema."""
    found, why = fields.read(text)
    must(why is None, f"{why}; the Result's fields go in a ```toml block holding a [result] table")
    problems = fields.check("result", found.get("result"), SCHEMA)
    must(not problems, "; ".join(problems))
    return found


def registered(found: dict) -> tuple[float, float]:
    """The margin and the planned discordant share your [preregistration] wrote (lab w8l2.1)."""
    prereg = found.get("preregistration")
    values = [prereg.get(key) if isinstance(prereg, dict) else None for key in ("margin", "psi_planned")]
    must(all(isinstance(v, int | float) and not isinstance(v, bool) for v in values),
         "the [preregistration] table has no `margin` and `psi_planned` numbers (lab w8l2.1): the rule applied here is "
         "the rule registered there, with its margin and the discordant share the items were sized for")
    return float(values[0]), float(values[1])


def near(value: float, truth: float) -> bool:
    return abs(value - truth) <= derive.WITHIN + derive.EPS


def check_the_rule(found: dict, run: fakea.Replay) -> None:
    """The routed pair's lower bound, the registered margin, and the outcome the registered rule gives."""
    r, (margin, plan) = found["result"], registered(found)
    want = derive.result(run, margin, plan)
    routed, base, cached = run.names["routed"], run.names["baseline"], run.names["cached"]
    must(near(r["routed_lower_bound"], want["routed_lower_bound"]),
         f"[result] `routed_lower_bound` is not the lower end of the interval of `{routed}` against `{base}`: it is the "
         f"first number of that compare block's `CI [lower, upper]`, with its sign, to 0.0005; not its `diff`, not its "
         f"upper end, not the `{cached}` pair's (a block `diff -0.010  CI [-0.090, +0.070]` gives -0.090)")
    must(abs(r["margin"] - margin) <= derive.EPS,
         f"[result] `margin` is {r['margin']:g}, but your [preregistration] registered {margin:g}: the rule is applied "
         "with the margin written before the run; a margin changed after the run makes it a different test")
    must(r["outcome"] == want["outcome"],
         f"[result] `outcome` is {r['outcome']!r}, which the registered rule does not give for this bound: NoWorseThan "
         "with bound=\"ci_lower\" passes when the routed pair's lower bound is at or above minus the margin and fails "
         "when it is below (at a margin of 0.10, a bound of -0.08 passes and -0.12 fails)")


def check_counts_and_the_noise_floor(found: dict, run: fakea.Replay) -> None:
    """The items, the discordant count of each pair (counted by hand), and the same-model pair under the same rule."""
    r, (margin, plan) = found["result"], registered(found)
    want = derive.result(run, margin, plan)
    base, cached = run.names["baseline"], run.names["cached"]
    must(r["items"] == want["items"],
         f"[result] `items` is {r['items']}, not the items per arm of the replay: the ticker-days each arm scored (the "
         "item count of a compare block); not the calls of both steps, not two arms' items together, not the clusters")
    for key, role in (("routed_discordant", "routed"), ("cached_discordant", "cached")):
        name = run.names[role]
        must(r[key] == want[key],
             f"[result] `{key}` is {r[key]}, not the number of items whose `{fakea.GRADER}` differs between `{name}` and "
             f"`{base}`: in observe's per-item columns, count the rows where the two columns disagree (1 against 0, or "
             f"0 against 1); not the rows where `{name}` is 0, not the other pair's count (rows 1 1, 1 0, 0 1, 0 0 hold "
             "2 discordant items)")
    must(near(r["cached_lower_bound"], want["cached_lower_bound"]),
         f"[result] `cached_lower_bound` is not the lower end of the interval of `{cached}` against `{base}`: the "
         "same-model pair is the noise floor, read under the same rule, so it is the first number of its compare "
         "block's `CI [lower, upper]`, with its sign, to 0.0005; not its upper end, not its `diff` (a block "
         "`CI [-0.200, +0.050]` gives -0.200)")
    must(r["noise_floor"] == want["noise_floor"],
         f"[result] `noise_floor` is {r['noise_floor']!r}, which the registered rule does not give for the `{cached}` "
         "pair: the same rule (the lower bound at or above minus the margin) applied to the same-model pair; a second "
         "sample of the baseline that fails it says the run's noise alone can sink an arm")


def check_what_the_pass_is(found: dict, run: fakea.Replay) -> None:
    """Whether the pass is weak, and what a pass is: a recommendation."""
    r, (margin, plan) = found["result"], registered(found)
    want = derive.result(run, margin, plan)
    must(r["weak_pass"] == want["weak_pass"],
         f"[result] `weak_pass` is {str(r['weak_pass']).lower()}, which this evidence does not give: a pass is weak when "
         "the routed pair's discordant share (its discordant items over the items) is above the `psi_planned` your "
         "pre-registration sized the items for, or when the same-model pair fails the same rule; a clean pass has "
         "neither, and a fail is never a weak pass (9 discordant of 40 is 0.225, above a plan of 0.14: weak)")
    must(r["a_pass_is"] == "recommendation",
         f"[result] `a_pass_is` is {r['a_pass_is']!r}: a pass under one registered rule on one run of this size "
         "recommends the arm and proves nothing; another sample of the same arms can land on the other side of the "
         "margin, which is what the same-model pair measures")


@pytest.mark.lab
def test_the_result_stands_between_the_pre_registration_and_the_decision():
    check_order(record())


@pytest.mark.lab
def test_the_result_table_has_every_key_and_type():
    found = tables(record())
    registered(found)


@pytest.mark.lab
def test_the_registered_rule_applied_to_the_routed_pair():
    check_the_rule(tables(record()), replay(config()))


@pytest.mark.lab
def test_the_discordant_counts_and_the_noise_floor():
    check_counts_and_the_noise_floor(tables(record()), replay(config()))


@pytest.mark.lab
def test_a_weak_pass_is_named_and_a_pass_is_a_recommendation():
    check_what_the_pass_is(tables(record()), replay(config()))


@pytest.mark.lab
def test_the_table_is_this_run_s_not_any_run_s():
    """A second replay (labs/w8/data/replay-hidden.json): the same table must not pass against another run. Whether the
    pass is weak is held to this only where the two replays give different `weak_pass` at your registered margin and
    planned share (at some margins both runs fail, or both pass weakly, or both cleanly)."""
    found, cfg = tables(record()), config()
    visible, hidden = replay(cfg), replay(cfg, hidden=True)
    checks = [check_the_rule, check_counts_and_the_noise_floor]
    margin, plan = registered(found)
    if derive.result(visible, margin, plan)["weak_pass"] != derive.result(hidden, margin, plan)["weak_pass"]:
        checks.append(check_what_the_pass_is)
    for check in checks:
        try:
            check(found, hidden)
        except AssertionError:
            continue
        pytest.fail(f"the [result] table also passes {check.__name__} against a second replay of another shape: its "
                    "values are read off this run's compare blocks and per-item scores, not written as constants")
