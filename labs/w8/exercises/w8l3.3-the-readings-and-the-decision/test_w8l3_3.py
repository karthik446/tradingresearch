"""w8l3.3 the readings and the decision: after the rule, ADR-011's Result reads the rest of the run off `tr usage`
and the spans, and the Decision follows the evidence. Between `**Result` and `**Decision.**`: the routed arm's cost
saving per ticker-day against the baseline (a percent), which step holds most of the routed arm's spend, the cache
tokens the cached arm's analyze run wrote once and read, and how many routed analyze calls the fallback served (`k of
N`). Then `**Decision.**` no longer waits, `**Status:**` stays `proposed` unless the pass cleared the noise floor and
psi under plan, nothing is adopted the evidence does not support, and `tr daily`'s default models are the tag's. The
numbers are read against the lab's replay through the shipped usage code; the same readings must fail against a
second replay. No call is made.
"""

import ast
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import analyze as an  # noqa: E402
from tradingresearch import experiment  # noqa: E402
from tradingresearch import thesis as th  # noqa: E402

NUMBER = re.compile(r"(?<![\w.-])-?\d[\d,]*(?:\.\d+)?")
PERCENT = re.compile(r"(?<![\w.-])(\d+(?:\.\d+)?)\s*(?:%|percent\b|per cent\b)", re.IGNORECASE)
COUNT = re.compile(r"(?<![\w.-])(\d+)\s*(?:of|/|out of|in|over)\s*(\d+)")
COST_WORDS = re.compile(r"cost|cheaper|less|saving|saves?|spend|spent|\$|ticker-day|per item", re.IGNORECASE)
STEP = re.compile(r"analy[sz]|thes[ei]s", re.IGNORECASE)
MOST = re.compile(r"\b(?:most|larger|largest|bigger|bulk|majority|lion's share)\b", re.IGNORECASE)
CACHE = re.compile(r"\bcach", re.IGNORECASE)
FALLBACK = re.compile(r"fallback|fell back|falls back|served by|resolved", re.IGNORECASE)
UNTESTED = re.compile(r"not tested|untested|did not run|never ran|never fired|did not fire", re.IGNORECASE)
ADOPT = re.compile(r"\b(?:adopt(?:s|ed|ing)?|switch(?:es|ed|ing)?|mov(?:e|es|ed|ing)|replac(?:e|es|ed|ing)|ship(?:s|ped|ping)?)\b"
                   r"|\brout(?:e|es|ed|ing)\b(?![./-])(?=.*\bto\b)"
                   r"|\b(?:use[sd]?|using|go(?:es)? with|went with)\s+(?:\w+\s+){0,2}?(?:haiku|the cheaper model|the route)\b",
                   re.IGNORECASE)
NEGATED = re.compile(r"\b(?:not|never|cannot)\b|n't\b|\b(?:no|nothing|none|neither|nor)\b[^,]{0,30}$", re.IGNORECASE)
CONDITION = re.compile(r"\b(?:only|after|until|unless|before|if|when|once|provided|whether|pending|wait(?:s|ed|ing)?)\b"
                       r"|\b(?:for|on) (?:a|another|the) (?:second |new |next |larger )?(?:run|experiment|sample)\b",
                       re.IGNORECASE)
NOW = re.compile(r"(?<!for )(?<!not )\bnow\b|\b(?:immediately|at once|today|tomorrow|right away|straight away|as of|effective|"
                 r"from this)\b", re.IGNORECASE)
WRITE_WORD = re.compile(r"\bwr(?:ote|ites?|itten|iting)\b", re.IGNORECASE)
READ_WORD = re.compile(r"\bread(?:s|ing)?\b", re.IGNORECASE)
AGAIN = re.compile(r"\bagain\b|second run|another run|rerun|re-run|repeat|further run|second sample", re.IGNORECASE)
KEEPS = re.compile(r"stays|stay|unchanged|keeps|kept|nothing|no change|not change|remains|untouched", re.IGNORECASE)
STATUS = re.compile(r"\*\*Status:\*\*\s*`?(\w+)")
DAILY = fakea.ROOT / "src/tradingresearch/commands/daily.py"
# `git show week-8-start:src/tradingresearch/analyze.py` and `thesis.py`: the DEFAULT_MODEL each ships with. The check
# cannot run git (the offline guard), so the start state's two values are pinned here, as the page says.
START_MODELS = {"analyze": "anthropic/claude-sonnet-5.5", "thesis": "anthropic/claude-sonnet-5.5"}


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


def after_the_run(text: str) -> str:
    """Everything between `**Result` and `**Decision.**`, whitespace collapsed: the paragraph w8l3.2 wrote and any
    paragraph added after it; the readings go there, the recommendation goes under **Decision.**"""
    must("**Result" in text, "no **Result...** paragraph; the readings go after the rule applied by hand, before **Decision.**")
    must("**Decision." in text, "no **Decision.** label; the readings stand before it and the decision is read off them")
    must(text.index("**Result") < text.index("**Decision."), "the **Result...** paragraph stands after **Decision.**; the decision is read off the result, so the result comes first")
    return " ".join(text[text.index("**Result"):text.index("**Decision.")].split())


def margin(text: str) -> float:
    prereg = fakea.paragraph(text, "**Pre-registration") or ""
    found = fakea.MARGIN.search(prereg)
    must(found is not None, "no `margin <number>` in the pre-registration; the decision is read against the margin you registered")
    return float(found.group(1))


def planned_psi(text: str) -> float | None:
    found = fakea.PSI.search(fakea.paragraph(text, "**Pre-registration") or "")
    return float(found.group(1)) / (100 if found.group(2) else 1) if found else None


def numbers(sentence: str) -> list[tuple[float, int]]:
    """(value, decimals) of every number in the sentence; thousands separators dropped."""
    return [(float(m.group().replace(",", "")), len(m.group().partition(".")[2])) for m in NUMBER.finditer(sentence)]


def near_cost(sentence: str, truth: float) -> bool:
    """A dollar amount written to three or more decimals, within half a unit of its last digit of `truth`."""
    return any(decimals >= 3 and abs(value - truth) <= 0.5 * 10 ** -decimals + 1e-9 for value, decimals in numbers(sentence))


def near_percent(sentence: str, truth: float, within: float = 1.0) -> bool:
    return any(abs(float(m.group(1)) - truth) <= within + 1e-9 for m in PERCENT.finditer(sentence))


def names(cfg: experiment.Config) -> dict[str, re.Pattern]:
    """The arm names as words (a model name like claude-sonnet-5.5 does not count as the arm `sonnet`)."""
    return {arm.name: re.compile(rf"(?<![\w/.-]){re.escape(arm.name)}(?![\w/.-])", re.IGNORECASE) for arm in cfg.arms}


def nearest(sentence: str, at: int, patterns: dict[str, re.Pattern], skip: str = "") -> str | None:
    """The key (other than `skip`) whose pattern matches closest to position `at` in the sentence."""
    hits = [(min(abs(m.start() - at), abs(m.end() - at)), key) for key, pattern in patterns.items() if key != skip
            for m in pattern.finditer(sentence)]
    return min(hits)[1] if hits else None


def steps() -> dict[str, re.Pattern]:
    return {"analyze": re.compile(r"analy[sz]", re.IGNORECASE), "thesis": re.compile(r"thes[ei]s", re.IGNORECASE)}


def check_the_saving(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """The routed arm's cost saving per ticker-day against the baseline, as a percent, beside the routed arm's name."""
    sentences, patterns, base, routed = fakea.sentences(after_the_run(text)), names(cfg), run.names["baseline"], run.names["routed"]
    base_cost, routed_cost = run.arm_usage("baseline").cost_usd, run.arm_usage("routed").cost_usd
    saving = 100 * (1 - routed_cost / base_cost)
    found = [s for s in sentences if COST_WORDS.search(s)
             and any(abs(float(m.group(1)) - saving) <= 1 + 1e-9 and nearest(s, m.start(), patterns, base) == routed
                     for m in PERCENT.finditer(s))]
    must(found, f"no sentence gives `{routed}`'s cost saving per ticker-day against `{base}` as a percent, beside the arm's name "
         f"(its `tr usage --by arm` cost over the same items, against the baseline's, within a point); a saving against "
         f"`{run.names['cached']}`, the analyze step's saving alone, a share of the run's total, or a dollar difference without "
         "the percent is not the arm's saving per ticker-day")


def check_the_split(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """Which step holds most of the routed arm's spend, with that step's cost or its share of the arm's spend."""
    sentences, routed = fakea.sentences(after_the_run(text)), run.names["routed"]
    costs = {step: run.step_usage("routed", step).cost_usd for step in fakea.STEPS}
    larger = max(costs, key=costs.get)
    share = 100 * costs[larger] / sum(costs.values())
    words = steps()
    for s in sentences:
        for m in MOST.finditer(s):
            must(nearest(s, m.start(), words) in (None, larger),
                 f"a sentence puts most of `{routed}`'s spend on the step that does not hold it: {s!r}; the two `tr usage --by step "
                 "--run` rows of the arm say which step's cost is the larger")
    must(any(words[larger].search(s) and (near_cost(s, costs[larger]) or near_percent(s, share)) for s in sentences),
         f"no sentence says which step holds most of `{routed}`'s spend with that step's cost (its `tr usage --by step --run` row, "
         "three or more decimals) or its share of the arm's two runs as a percent (within a point); the split is a reading, "
         "not a guess, and the next saving is on the step that holds the money")


def step_before(sentence: str, at: int) -> str | None:
    """The step word last named before position `at` (the run a count belongs to is named before the count); the nearest
    one when none precedes it."""
    before = [(m.start(), key) for key, pattern in steps().items() for m in pattern.finditer(sentence) if m.start() < at]
    return max(before)[1] if before else nearest(sentence, at, steps())


def step_in_clause(sentence: str, at: int) -> str | None:
    """`step_before` inside the clause that holds position `at`: a step named in an earlier clause (or a bullet the
    sentence split ran into) is not the one the count belongs to."""
    breaks = list(fakea.CLAUSE_BREAK.finditer(sentence))
    start = max((m.end() for m in breaks if m.end() <= at), default=0)
    end = min((m.start() for m in breaks if m.start() >= at), default=len(sentence))
    return step_before(sentence[start:end], at - start)


def check_the_cache(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """The cache tokens the cached arm's analyze run wrote once and read, both counts, tied to the analyze step."""
    sentences, cached = fakea.sentences(after_the_run(text)), run.names["cached"]
    used = run.step_usage("cached", "analyze")
    write, read = used.cache_write or 0, used.cache_read or 0
    found = [s for s in sentences if CACHE.search(s) and {write, read} <= {v for v, d in numbers(s) if d == 0}]
    must(found, f"no sentence gives both the cache-write and the cache-read token counts of `{cached}`'s analyze run (its "
         "`tr usage --by step --run` row, the `cache write` and `cache read` columns, as whole tokens); the `tokens in` column, "
         "or a write multiplied by the calls, is not the cache reading")
    # Every arm name counts, the baseline's too; an arm named like a word (`cached`) is that word, not the arm, before `tokens`.
    patterns = {name: re.compile(pattern.pattern + r"(?!\s+tokens?\b)", re.IGNORECASE) for name, pattern in names(cfg).items()}

    def at(s: str, count: int) -> int | None:
        return next((m.start() for m in NUMBER.finditer(s) if float(m.group().replace(",", "")) == count), None)

    def owner(s: str, count: int) -> str | None:
        return nearest(s, at(s, count), patterns)

    named = [s for s in found if owner(s, write) == cached and owner(s, read) == cached]
    other = next((o for o in (owner(found[0], write), owner(found[0], read)) if o != cached), None)
    must(named, f"the cache counts {f'stand beside `{other}`' if other else 'name no arm'}, not `{cached}`'s: {found[0]!r}; "
         "the counts are that arm's analyze run's, and the arm name nearest each count says whose cache they are (an arm "
         "name followed by `tokens` is read as the word, not the arm)")
    roles = {"write": WRITE_WORD, "read": READ_WORD}
    swapped = [s for s in named if nearest(s, at(s, write), roles) == "read" and nearest(s, at(s, read), roles) == "write"]
    must(len(swapped) < len(named), f"the cache counts are swapped: {swapped[0] if swapped else ''!r}; the count nearest the "
         "read word is the cache-write count and the one nearest the write word is the cache-read count. The write is the "
         "prefix stored once, on the first call; the read is that prefix served from the cache on every call after it")
    tied = [s for s in named if s not in swapped and step_before(s, at(s, read)) in (None, "analyze")]
    must(tied, f"the cache reading is tied to the wrong step: the step named before the cache-read count is not analyze; "
         f"`{cached}`'s analyze run is the one with cache tokens on it, and its thesis run shows none")


def check_the_fallback(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """How many routed analyze calls the fallback model served, as `k of N`, from the spans' served models."""
    sentences, patterns, base, routed = fakea.sentences(after_the_run(text)), names(cfg), run.names["baseline"], run.names["routed"]
    k, n = run.fallbacks("routed")
    counts = [(s, [m for m in COUNT.finditer(s) if int(m.group(1)) == k and int(m.group(2)) == n])
              for s in sentences if FALLBACK.search(s)]
    counted = [(s, ms) for s, ms in counts if ms]
    must(counted, f"no sentence gives the fallback count of `{routed}`'s analyze calls as `k of N` beside a fallback word (k calls "
         "served by the fallback model, of the N analyze calls of the arm, read off each call's served model: observe prints "
         "the count per model); 0 where the run shows fallbacks, or N over both steps' calls, is not the count")
    found = [(s, ms) for s, ms in counted if any(nearest(s, m.start(), patterns, base) == routed for m in ms)]
    who = nearest(counted[0][0], counted[0][1][0].start(), patterns, base)
    must(found, f"the fallback count {f'stands beside `{who}`' if who else 'names no arm'}, not `{routed}`'s: "
         f"{counted[0][0]!r}; the fallback served `{routed}`'s analyze calls, and the arm name nearest the count (the "
         f"baseline's excluded: it names the fallback model) is the arm whose calls they were")
    tied = [s for s, ms in found if any(step_in_clause(s, m.start()) in (None, "analyze") for m in ms)]
    must(tied, f"the fallback count is tied to the {step_in_clause(found[0][0], found[0][1][0].start())} step: {found[0][0]!r}; "
         f"the route and its fallback wrap `{routed}`'s analyze calls (the thesis step runs on one model), and the step "
         "named before the count in its clause, or nearest it there when none is, says whose calls they were")
    if k == 0:
        must(any(UNTESTED.search(s) for s in tied), "the run shows no fallback, and no sentence says the fallback path was not "
             "tested; a path that never ran is untested, and the record says so beside the count")


def check_the_decision(text: str, cfg: experiment.Config, run: fakea.Replay) -> None:
    """Status stays proposed unless the pass cleared both the noise floor and the planned psi; the decision no longer
    waits, adopts nothing the evidence does not support, and names `tr daily` as unchanged."""
    m, plan = margin(text), planned_psi(text)
    routed, cached = run.metric("routed"), run.metric("cached")
    psi = (routed.mcnemar.b + routed.mcnemar.c) / routed.items
    cleared = (routed.ci.lower >= -m - 1e-9 and cached.ci.lower >= -m - 1e-9
               and (plan is None or psi <= plan + 1e-9))
    status = STATUS.search(text)
    must(status is not None, "no `**Status:** <word>` line; expected the ADR's status, `proposed` until the evidence supports more")
    must(cleared or status.group(1).lower() == "proposed",
         f"**Status:** reads {status.group(1)!r}; the pass did not clear the noise floor and the planned share, so the evidence "
         "supports a second run, not an adoption, and the status stays proposed")
    decision = fakea.paragraph(text, "**Decision.") or ""
    must(decision.strip(), "**Decision.** is empty; the run is in, and the decision it supports is written under the label")
    must(not re.search(r"awaiting|pending|after the run", decision, re.IGNORECASE),
         f"**Decision.** still waits for the run: {decision!r}; the run is in, and the decision it supports goes here")
    sentences = fakea.sentences(decision)
    if not cleared:
        adopting = [s for s in sentences if adopts(s, [arm.name for arm in cfg.arms])]
        must(not adopting, f"the decision adopts what the evidence does not support: {adopting[0] if adopting else ''!r}; "
             "a pass beside a failing noise floor or a share above plan supports a second run, not a switch (in each clause, "
             "an adopt / switch / move / replace / ship / route-to word adopts unless a negation governs it, or a condition "
             "word stands in that clause and no now-word does; an arm's name is not the verb)")
        must(any(AGAIN.search(s) for s in sentences), "no sentence of **Decision.** recommends a second run; the evidence is weak "
             "(the noise floor or the share above plan), and the decision it supports is to run again, sized for the share this "
             "run measured")
    must(any("tr daily" in s and KEEPS.search(s) for s in sentences),
         "no sentence of **Decision.** says what happens to `tr daily`; the live loop's models are part of the decision, and "
         "the record says whether they move (here they do not)")


def without_arms(sentence: str, arms: list[str]) -> str:
    """The sentence with the config's arm names cut out, backticked or before 's / arm / pair / run / column: the arm
    `routed` is a name, not the verb."""
    for name in arms:
        sentence = re.sub(rf"`{re.escape(name)}`(?:'s)?|(?<![\w/.-]){re.escape(name)}(?:'s)?(?=\s+(?:arms?|pairs?|runs?|columns?)\b)",
                          "", sentence, flags=re.IGNORECASE)
    return sentence


def adopts(sentence: str, arms: list[str]) -> bool:
    """Per clause, an adopt word that no negation governs (not / never / cannot / n't earlier in the clause, or no / nothing /
    none / neither / nor shortly before it, with no comma between), with a now-word in its clause or no condition word
    there. A question adopts nothing."""
    if sentence.rstrip().endswith("?"):
        return False
    for clause in fakea.CLAUSE_BREAK.split(without_arms(sentence, arms)):
        for m in ADOPT.finditer(clause):
            if NEGATED.search(clause[:m.start()]):
                continue
            if NOW.search(clause) or not CONDITION.search(clause):
                return True
    return False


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
def test_the_saving_per_ticker_day_against_the_baseline():
    check_the_saving(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_step_that_holds_most_of_the_routed_arm_s_spend():
    check_the_split(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_cache_tokens_written_once_and_read():
    check_the_cache(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_fallback_count_k_of_n():
    check_the_fallback(record(), config(), replay(config()))


@pytest.mark.lab
def test_the_decision_follows_the_evidence():
    check_the_decision(record(), config(), replay(config()))


@pytest.mark.lab
def test_tr_daily_keeps_its_models():
    check_tr_daily(replay(config()))


@pytest.mark.lab
def test_the_readings_are_this_run_s_not_any_run_s():
    """A second replay (labs/w8/data/replay-hidden.json): the same split and fallback count must not pass against another run."""
    text, cfg = record(), config()
    for check in (check_the_split, check_the_fallback):
        with pytest.raises(AssertionError):
            check(text, cfg, replay(cfg, hidden=True))
