"""w8l3.3 the readings and the decision, as typed fields: two ```toml tables in docs/adr/ADR-011-*.md (labs/w8/tools/
fields.py reads them). `[readings]`: the routed arm's cost saving per ticker-day against the baseline, the routed
arm's step with the larger cost and that cost, the cache tokens the cached arm's analyze run wrote and read, and how
many routed analyze calls the fallback model served, of how many. `[decision]`, rewritten from w8l2.1's: the call the
evidence supports, the second run's size when the call is a second run, and what happens to `tr daily`. Each value is
read against the lab's replay through the shipped usage code, comparison and gate (labs/w8/tools/derive.py); the
decision is recomputed from the replay and your `[preregistration]`, not from your `[result]`. The Decision and
Consequences paragraphs are written for the reader and are not graded. `tr daily`'s models and call sites are read
from the code. The split, the fallback count and the decision must fail against a second replay. No call is made.
"""

import ast
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import derive  # noqa: E402
import fakea  # noqa: E402
import fields  # noqa: E402

from tradingresearch import analyze as an  # noqa: E402
from tradingresearch import experiment  # noqa: E402
from tradingresearch import thesis as th  # noqa: E402

READINGS = {
    "saving_pct": fields.FLOAT,
    "heaviest_step": fakea.STEPS,
    "heaviest_step_cost_usd": fields.FLOAT,
    "cache_write_tokens": fields.INT,
    "cache_read_tokens": fields.INT,
    "fallback_calls": fields.INT,
    "fallback_of": fields.INT,
}
DECISION = {
    "status": ("awaiting_run", "adopt", "hold", "second_run"),
    "second_run_items": fields.INT,
    "tr_daily": ("unchanged", "changed"),
}
STATUS = re.compile(r"\*\*Status:\*\*\s*`?(\w+)")
DAILY = fakea.ROOT / "src/tradingresearch/commands/daily.py"
# `git show week-8-start:src/tradingresearch/analyze.py` and `thesis.py`: the DEFAULT_MODEL each ships with. The check
# cannot run git (the offline guard), so the start state's two values are pinned here, as the page says.
START_MODELS = {"analyze": "anthropic/claude-sonnet-5.5", "thesis": "anthropic/claude-sonnet-5.5"}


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
    pytest.fail(f"experiment.load refused {message}; the readings are tied to the config's arms")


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
    """The labels the shipped test reads: **Result...** before **Decision.**, and a **Status:** line."""
    must("**Result" in text, "no **Result...** paragraph; the readings and the decision follow the rule applied by hand")
    must("**Decision." in text, "no **Decision.** label; the decision is written under it, read off the result")
    must(text.index("**Result") < text.index("**Decision."), "the **Result...** paragraph stands after **Decision.**; the "
         "decision is read off the result, so the result comes first")
    must(STATUS.search(text) is not None, "no `**Status:** <word>` line; expected the ADR's status, `proposed` until the "
         "evidence supports more")


def tables(text: str) -> dict:
    """Every ```toml block of the record, each read on its own and the tables gathered."""
    found, why = fields.read(text)
    must(why is None, f"{why}; the readings and the decision go in ```toml blocks holding a [readings] and a [decision] table")
    return found


def readings(text: str) -> dict:
    found = tables(text)
    problems = fields.check("readings", found.get("readings"), READINGS)
    must(not problems, "; ".join(problems))
    return found


def decided(text: str) -> dict:
    found = readings(text)
    problems = fields.check("decision", found.get("decision"), DECISION)
    must(not problems, "; ".join(problems))
    return found


def registered(found: dict) -> tuple[float, float]:
    """The margin and the planned discordant share your [preregistration] wrote (lab w8l2.1)."""
    prereg = found.get("preregistration")
    values = [prereg.get(key) if isinstance(prereg, dict) else None for key in ("margin", "psi_planned")]
    must(all(isinstance(v, int | float) and not isinstance(v, bool) for v in values),
         "the [preregistration] table has no `margin` and `psi_planned` numbers (lab w8l2.1): the decision follows the "
         "rule registered there, with its margin and the discordant share the items were sized for")
    return float(values[0]), float(values[1])


def check_the_saving(found: dict, run: fakea.Replay) -> None:
    """The routed arm's cost saving per ticker-day against the baseline, a percent, within a point."""
    r, want = found["readings"], derive.readings(run)
    base, routed, cached = run.names["baseline"], run.names["routed"], run.names["cached"]
    must(abs(r["saving_pct"] - want["saving_pct"]) <= 1 + derive.EPS,
         f"[readings] `saving_pct` is {r['saving_pct']:g}, not `{routed}`'s cost saving per ticker-day against `{base}`: "
         f"100 x (1 - routed cost / baseline cost), the two arms' `cost` on `tr usage --by arm` over the same items, within "
         f"a point; not the saving against `{cached}`, not the analyze step's saving alone, not a share of the run's total, "
         "not a dollar difference (arms at $0.0300 and $0.0210 per ticker-day give 30)")


def check_the_split(found: dict, run: fakea.Replay) -> None:
    """The routed arm's step with the larger cost, and that step's cost."""
    r, want, routed = found["readings"], derive.readings(run), run.names["routed"]
    must(r["heaviest_step"] == want["heaviest_step"],
         f"[readings] `heaviest_step` is {r['heaviest_step']!r}, which is not the step with the larger cost of `{routed}`'s "
         f"two runs: compare the `cost` of the arm's analyze run and of its thesis run on `tr usage --by step --run <run>`; "
         "the cheaper model cuts one step's cost, and the step it does not touch can hold the larger share (runs at $0.20 "
         "and $0.55 make the second the heaviest)")
    must(abs(r["heaviest_step_cost_usd"] - want["heaviest_step_cost_usd"]) <= derive.WITHIN + derive.EPS,
         f"[readings] `heaviest_step_cost_usd` is not the cost of `{routed}`'s {r['heaviest_step']} run on `tr usage --by "
         "step --run`, to 0.0005: that run's own `cost` column; not both steps' sum, not another arm's run of the same step, "
         "not a per-ticker-day figure (a run of 40 items at $0.0150 each costs $0.6000)")


def check_the_cache(found: dict, run: fakea.Replay) -> None:
    """The cache tokens the cached arm's analyze run wrote once and read, exact."""
    r, want, cached = found["readings"], derive.readings(run), run.names["cached"]
    write, read = r["cache_write_tokens"], r["cache_read_tokens"]
    must((write, read) != (want["cache_read_tokens"], want["cache_write_tokens"]) or write == read,
         "[readings] `cache_write_tokens` and `cache_read_tokens` are swapped: the write is the prefix stored once, on the "
         "first call; the read is that prefix served from the cache on every call after it")
    must(write == want["cache_write_tokens"],
         f"[readings] `cache_write_tokens` is {write}, not the `cache write` column of `{cached}`'s analyze run on `tr usage "
         "--by step --run`: the prefix stored once; not `tokens in`, not the baseline's or the thesis run's, not the write "
         "multiplied by the calls (a 1,000-token prefix written once is 1000)")
    must(read == want["cache_read_tokens"],
         f"[readings] `cache_read_tokens` is {read}, not the `cache read` column of `{cached}`'s analyze run on `tr usage "
         "--by step --run`: the cached tokens served on the calls after the first; not the read plus the write, not `tokens "
         "in`, not the baseline's or the thesis run's (a 1,000-token prefix read on 9 later calls is 9000)")


def check_the_fallback(found: dict, run: fakea.Replay) -> None:
    """How many routed analyze calls the fallback model served, of the arm's analyze calls, from the served models."""
    r, want, routed = found["readings"], derive.readings(run), run.names["routed"]
    must(r["fallback_of"] == want["fallback_of"],
         f"[readings] `fallback_of` is {r['fallback_of']}, not the number of `{routed}`'s analyze calls: N is the calls of "
         "the arm's analyze run, one per item; not both steps' calls, not two arms' calls")
    must(r["fallback_calls"] == want["fallback_calls"],
         f"[readings] `fallback_calls` is {r['fallback_calls']}, not the number of `{routed}`'s analyze calls the fallback "
         "model served: count the calls whose served model is not the routed model (observe prints the count per served "
         "model); not 0 where the run shows fallbacks, not another arm's count, not the thesis step's (it runs on one "
         "model) (served models haiku, haiku, sonnet, haiku give 1 of 4)")


def check_the_decision(text: str, found: dict, run: fakea.Replay) -> None:
    """The call the evidence supports, recomputed from the replay and the pre-registration; the second run's size;
    `tr daily` unchanged; **Status:** proposed unless the call adopts."""
    d, (margin, plan) = found["decision"], registered(found)
    want = derive.decision(run, margin, plan)
    must(d["status"] == want["status"],
         f"[decision] `status` is {d['status']!r}, which this evidence does not give: the call follows the registered rule "
         "and the Result's evidence, recomputed from the replay with your [preregistration] margin and psi_planned. A "
         "routed pair that fails the rule is `hold`; a pass that is not weak is `adopt`; a weak pass (the routed "
         "discordant share above psi_planned, or the same-model pair failing the same rule) is `second_run`; "
         "`awaiting_run` is the record before the run (a bound of -0.12 at a margin of 0.10 fails: `hold`, whatever the "
         "shares)")
    items = d["second_run_items"]
    if want["status"] != "second_run":
        must(items == 0, f"[decision] `second_run_items` is {items} with status {d['status']!r}: it is 0 unless the status "
             "is `second_run`; a held or an adopted arm plans no second run")
    else:
        need = want["second_run_items"]
        must(items >= need,
             f"[decision] `second_run_items` is {items}, fewer than this evidence needs: 6.19 x psi / margin^2 items per "
             "arm, rounded up, with the registered margin and psi the LARGER of the two discordant shares this run "
             "measured (the routed pair's and the same-model pair's); sized for psi_planned or for the routed share "
             "alone, it repeats the run that came out weak (shares 0.12 and 0.15 at a margin of 0.10: 6.19 x 0.15 / "
             "0.01 = 92.85, so 93)")
        must(items <= 3 * need,
             f"[decision] `second_run_items` is {items}, more than three times what this evidence needs (6.19 x psi / "
             "margin^2, rounded up, psi the larger measured share): a second run is a plan sized for the noise "
             "measured, not a blank cheque (for a need of 93, anything above 279)")
    must(d["tr_daily"] == "unchanged",
         f"[decision] `tr_daily` is {d['tr_daily']!r}, but nothing in this lab changes `tr daily`: analyze.py, thesis.py "
         "and commands/daily.py keep what `week-8-start` shipped (the next test reads them), and the field says what the "
         "code does; a record that adopts is accepted first, and the code change is its own commit after it")
    status = STATUS.search(text).group(1)
    must(want["status"] == "adopt" or status.lower() == "proposed",
         f"**Status:** reads {status!r}; the record stays `proposed` unless the evidence supports adopting: a held arm or a "
         "second run accepts nothing")


def rebinds(source: str) -> list[str]:
    """Assignments in daily.py to a module's `DEFAULT_MODEL` (`an.DEFAULT_MODEL = ...`): the default moved from the caller."""
    return [ast.unparse(t) for node in ast.walk(ast.parse(source)) if isinstance(node, ast.Assign) for t in node.targets
            if isinstance(t, ast.Attribute) and t.attr == "DEFAULT_MODEL"]


def models_passed(source: str) -> tuple[set[str], list[str]]:
    """Of every `analyze(...)` / `thesis(...)` call in daily.py: the `DEFAULT_MODEL` attributes passed as `model=`, and the
    `model=` values that are a string or a name bound to one at module level."""
    tree = ast.parse(source)
    literal_names = {t.id for node in tree.body if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                     and isinstance(node.value.value, str) for t in node.targets if isinstance(t, ast.Name)}
    defaults, literals = set(), []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
        if callee not in ("analyze", "thesis"):
            continue
        for kw in node.keywords:
            if kw.arg != "model":
                continue
            if isinstance(kw.value, ast.Attribute) and kw.value.attr == "DEFAULT_MODEL":
                defaults.add(callee)
            elif isinstance(kw.value, ast.Constant) or (isinstance(kw.value, ast.Name) and kw.value.id in literal_names):
                literals.append(f"{callee}(model={ast.unparse(kw.value)})")
    return defaults, literals


def check_tr_daily(run: fakea.Replay) -> None:
    """`tr daily` runs the DEFAULT_MODEL of analyze and of thesis as `week-8-start` shipped them, the models the baseline
    arm ran, through the call sites `commands/daily.py` shipped; a decision to run again moves none of the three."""
    baseline, source = run.arms["baseline"], DAILY.read_text()
    moved = rebinds(source)
    must(not moved, f"src/tradingresearch/commands/daily.py rebinds {moved[0] if moved else ''}: `tr daily` moves its model "
         "from the call site while analyze.py and thesis.py still ship theirs; a decision to run again leaves daily.py's "
         "models as `week-8-start` shipped them")
    for module, shipped, ran in (("analyze", an.DEFAULT_MODEL, baseline.analyze_model),
                                 ("thesis", th.DEFAULT_MODEL, baseline.thesis_model)):
        must(shipped == START_MODELS[module], f"src/tradingresearch/{module}.py DEFAULT_MODEL is {shipped!r}, not the value "
             f"`week-8-start` ships (`git show week-8-start:src/tradingresearch/{module}.py`); a recommendation to run again "
             "is not a config change, and `tr daily` keeps the models it had before the experiment")
        must(ran == START_MODELS[module], f"the baseline arm `{baseline.name}` runs the {module} step on {ran!r}, not the model "
             f"`tr daily` ships for it; the baseline is the live loop's model, so a `tr daily` that keeps `{baseline.name}` "
             "keeps the model the baseline arm ran")
    defaults, literals = models_passed(source)
    must(not literals, f"src/tradingresearch/commands/daily.py passes a model of its own: {literals[0] if literals else ''}; `tr daily` ran on "
         "analyze.DEFAULT_MODEL and thesis.DEFAULT_MODEL at `week-8-start`, and a decision to run again leaves the call sites "
         "as they were")
    must(defaults >= {"analyze", "thesis"}, "src/tradingresearch/commands/daily.py no longer passes `DEFAULT_MODEL` to both its "
         "analyze and thesis calls (`git show week-8-start:src/tradingresearch/commands/daily.py`); `tr daily` keeps the "
         "models it had before the experiment, through the call sites it had")


@pytest.mark.lab
def test_the_result_stands_before_the_decision():
    check_order(record())


@pytest.mark.lab
def test_the_readings_table_has_every_key_and_type():
    readings(record())


@pytest.mark.lab
def test_the_saving_per_ticker_day_against_the_baseline():
    check_the_saving(readings(record()), replay(config()))


@pytest.mark.lab
def test_the_step_that_holds_most_of_the_routed_arm_s_spend():
    check_the_split(readings(record()), replay(config()))


@pytest.mark.lab
def test_the_cache_tokens_written_once_and_read():
    check_the_cache(readings(record()), replay(config()))


@pytest.mark.lab
def test_the_fallback_count_k_of_n():
    check_the_fallback(readings(record()), replay(config()))


@pytest.mark.lab
def test_the_decision_table_has_every_key_and_type():
    registered(decided(record()))


@pytest.mark.lab
def test_the_decision_follows_the_evidence():
    text = record()
    check_the_decision(text, decided(text), replay(config()))


@pytest.mark.lab
def test_tr_daily_keeps_its_models():
    check_tr_daily(replay(config()))


@pytest.mark.lab
def test_the_readings_and_the_decision_are_this_run_s_not_any_run_s():
    """A second replay (labs/w8/data/replay-hidden.json): the split, the fallback count and the decision must not pass
    against another run. The decision is held to this only where the two replays' evidence gives different calls at
    your registered margin and planned share (at some margins both runs pass cleanly, or both fail)."""
    text = record()
    found, cfg = decided(text), config()
    visible, hidden = replay(cfg), replay(cfg, hidden=True)
    checks = [("the split", check_the_split), ("the fallback count", check_the_fallback)]
    margin, plan = registered(found)
    if derive.decision(visible, margin, plan)["status"] != derive.decision(hidden, margin, plan)["status"]:
        checks.append(("the decision", lambda f, run: check_the_decision(text, f, run)))
    for name, check in checks:
        try:
            check(found, hidden)
        except AssertionError:
            continue
        pytest.fail(f"{name} also passes against a second replay of another shape: its values are read off this run's "
                    "usage tables, served models and compare blocks, not written as constants")
