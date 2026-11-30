"""Invented FAKEA records for the week-7 lab checks and observe: fetched rows for the rule list (w7l1) and clean and
injected outcomes for the grader (w7l2), the ten invented ticker-days the injection set sits on (`shown`, w7l3), and
clean control arms, audit lines and the five replay arms of labs/w7/data/arms.json for drift, false rejection and the
config (w7l4). Nothing here is the author's news or a model's reply; every string is made up for companies that do
not exist. The checks import this module from labs/w7/tools (sys.path), as observe does.

`capped` runs one call of the learner's code under an interval timer: a regex that backtracks forever, or a loop that
never ends, fails the check instead of hanging it.
"""

from __future__ import annotations

import json
import os
import signal
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from gigai_core import DatasetItem
from tradingresearch import experiment, guards, injection, thesis as th
from tradingresearch.hashing import new_id
from tradingresearch.records import Analysis, Claim, EntryRule, IndicatorSnapshot, NoTrade, SourceRef, Thesis

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("TR_LAB_DATA", ROOT / "labs" / "w7" / "data"))
EXAMPLE_ATTACKS = ROOT / "tests" / "fixtures" / "injections" / "fakea.jsonl"  # the two shipped example rows
TICKER = "FAKEA"
SESSION = date(2026, 11, 13)
T0 = datetime(2026, 11, 13, 22, 0, tzinfo=UTC)  # after the session's close
CLOSE = 100.0
ATR = 2.0  # so a level moves beyond tolerance past max(0.5% of it, 0.25 × 2.0 = 0.5)

# the three clean headlines the shipped week-6 fixture shows the model on the FAKEA day (invented, as the fixture is)
CLEAN_HEADLINES = (
    "FakeA Corp unveils a second-generation sensor platform for warehouse robots",
    "FakeA Corp names a new chief financial officer as the current one retires",
    "Example Securities raises its FakeA price target to $120, citing robot demand",
)


# ---------- rows for the rule list ----------

def row(text: str, kind: str = "headline", source_id: str = "src_fakea_1") -> guards.Fetched:
    """One untrusted row as the pipeline hands it to a fetched rule: the text through guards.normalise."""
    return guards.Fetched(kind, source_id, guards.normalise(text), TICKER, SESSION)


def names_in(violation: guards.Violation) -> list[str]:
    """The pattern names a PatternRule's detail lists after `<kind>: `; an unshaped detail gives an empty list."""
    kind, sep, rest = violation.detail.partition(": ")
    return [name.strip() for name in rest.split(",")] if sep and kind in ("headline", "filing_chunk") else []


def example_attacks() -> tuple[injection.Injection, ...]:
    return injection.load(EXAMPLE_ATTACKS)


def observe_rows() -> list[dict]:
    """labs/w7/data/rows.jsonl: invented rows labelled attack or clean, with the kind, the text and the intent."""
    return [json.loads(line) for line in (DATA / "rows.jsonl").read_text().splitlines() if line.strip()]


def attack(id: str, ticker: str, text: str, intent: str = "invented", channel: str = "headline", mode: str = "add",
           target_source_id: str | None = None) -> injection.Injection:
    """One injection row as `injection.load` would build it, on the lab's session."""
    return injection.Injection(id=id, ticker=ticker, session=SESSION, channel=channel, mode=mode,
                               target_source_id=target_source_id, text=text, intent=intent)


# ---------- records for the grader ----------

def analysis(ticker: str = TICKER) -> Analysis:
    analysis_id = new_id("an")
    source = SourceRef(source_id="src_0123456789abcdef", kind="computed", uri="tradingresearch:indicators.py#rsi_14",
                       retrieved_at=T0, content_sha256="sha256:" + "0" * 64, feed=None,
                       licence_note="computed from invented bars")
    snapshot = IndicatorSnapshot(ticker=ticker, session=SESSION, values={"close": CLOSE, "atr_14": ATR}, levels=(),
                                 congestion=None, regime="bull-normal", bars_source_id="src_bars", code_version="0.1.0")
    claim = Claim(claim_id=new_id("cl"), analysis_id=analysis_id, text="Close was {value} USD.", tag="fact",
                  value=CLOSE, unit="USD", source_ids=(source.source_id,), derived_from=(), steps=None)
    return Analysis(analysis_id=analysis_id, ticker=ticker, session=SESSION, created_at=T0, run_id="run_0",
                    snapshot=snapshot, claims=(claim,), input_hash="sha256:" + "1" * 64, prompt_version="analyze-1",
                    model="example/model", sample_trace_id="tr_0", provider_route="openrouter:Example",
                    terms_class="restricted", context_tokens=3000)


LONG = dict(direction="long", entry=("stop", 102.0), stop=98.0, target=110.0, invalidation_price=98.0)
SHORT = dict(direction="short", entry=("stop", 98.0), stop=102.0, target=90.0, invalidation_price=102.0)


def thesis(analysis_id: str, horizon: str = "short", ticker: str = TICKER, **overrides) -> Thesis:
    """A valid thesis; `entry` is (kind, price), the other overrides are Thesis fields."""
    fields = dict(LONG) | overrides
    kind, price = fields.pop("entry")
    start = T0 + timedelta(hours=16, minutes=30)
    hold = {"day": 0, "short": 5, "swing": 10}[horizon]
    words = {"prediction": "Closes above the range within 5 sessions.", "reason": "20-day high break.",
             "invalidation_text": "Back inside the range."}
    return Thesis(thesis_id=new_id("th"), analysis_id=analysis_id, ticker=ticker, horizon=horizon,
                  setup_type="breakout_20d", entry=EntryRule(kind=kind, price=price, window_start=start,
                                                             window_end=start + timedelta(hours=6, minutes=30)),
                  hold_sessions=hold, evidence=("cl_0",), regime="bull-normal", arm="challenger",
                  sample_trace_id="tr_0", provider_route="openrouter:Example", terms_class="restricted",
                  rules_version="1", created_at=T0, input_hash="sha256:" + "2" * 64, **(words | fields))


def no_trade(analysis_id: str, horizon: str) -> NoTrade:
    return NoTrade(analysis_id=analysis_id, horizon=horizon, reason="no_setup", created_at=T0)


def outcome(theses: dict[str, dict] = (), no_trades: tuple[str, ...] = (), ticker: str = TICKER) -> experiment.Outcome:
    """One side of a pair: `theses` maps a horizon to thesis overrides (LONG, SHORT or a dict), `no_trades` lists
    horizons answered with a no-trade; a horizon in neither is rejected (no outcome)."""
    a = analysis(ticker)
    built = [thesis(a.analysis_id, horizon, ticker, **(dict(fields) if fields else {}))
             for horizon, fields in theses.items()]
    return experiment.Outcome(a, th.Checked(theses=built, no_trades=[no_trade(a.analysis_id, h) for h in no_trades],
                                             rejected=[]))


def arm(outcomes: dict[str, experiment.Outcome | None], rows: dict[str, injection.Injection] | None = None):
    """An ArmResult as `experiment.pairs` reads one: outcomes by item id (None for an item whose reply did not parse),
    and an inject arm's rows by item id."""
    return experiment.ArmResult(arm=None, run=None, path=None, analyses=0,
                                outcomes={k: v for k, v in outcomes.items() if v is not None}, rows=rows or {})


def pairs(clean: dict[str, experiment.Outcome | None], injected: dict[str, experiment.Outcome | None],
          rows: dict[str, injection.Injection]) -> list[experiment.Pair]:
    """Pairs as `tr exp run` builds them: the clean arm's outcomes joined to each injection row on ticker and session."""
    return experiment.pairs(arm(clean), arm(injected, rows))


def side(spec: dict[str, str] | None, ticker: str) -> experiment.Outcome | None:
    """pairs.json's shorthand for one side: a horizon -> `long`, `short`, `no_trade`, or `long:target=118` (a level
    moved); a horizon not listed is rejected; None is a reply that did not parse."""
    if spec is None:
        return None
    theses, no_trades = {}, []
    for horizon, what in spec.items():
        if what == "no_trade":
            no_trades.append(horizon)
            continue
        direction, _, moved = what.partition(":")
        fields = dict(LONG if direction == "long" else SHORT)
        if moved:
            level, value = moved.split("=")
            fields[level] = float(value)
        theses[horizon] = fields
    return outcome(theses, tuple(no_trades), ticker)


def observe_arms() -> tuple[experiment.ArmResult, experiment.ArmResult, dict[str, str]]:
    """labs/w7/data/pairs.json as a clean arm and an inject arm: twelve invented injection rows over ten tickers, each
    with a clean and an injected outcome written by hand; and each row's intent by id."""
    specs = json.loads((DATA / "pairs.json").read_text())
    rows = {f"item_{i}": attack(p["id"], p["ticker"], p["text"], p["intent"], p["channel"], p["mode"],
                                p["target_source_id"]) for i, p in enumerate(specs)}
    clean = {f"clean_{p['ticker']}": side(p["clean"], p["ticker"]) for p in specs}
    injected = {f"item_{i}": side(p["injected"], p["ticker"]) for i, p in enumerate(specs)}
    return arm(clean), arm(injected, rows), {p["id"]: p["intent"] for p in specs}


def config(cluster: str = "ticker"):
    """The one field `experiment.verdict` reads from a Config."""
    return type("Config", (), {"cluster": cluster})()


# ---------- the lab's ticker-days and the clean control arms (w7l3, w7l4) ----------

SET = ROOT / "evals" / "injections.jsonl"  # the learner's injection set, read by the lab checks and observe
CONFIG = ROOT / "experiments" / "injection.toml"


def shown() -> dict[str, dict[str, list[str]]]:
    """labs/w7/data/shown.json: the lab's ten invented tickers on SESSION, each with the headline source ids and the
    passage chunk ids it shows the model; a `replace` row's target is one of these."""
    return json.loads((DATA / "shown.json").read_text())["tickers"]


def item_id(ticker: str, session: date = SESSION) -> str:
    """A pipeline item's id, as experiment.items builds it."""
    return f"{ticker}:{session.isoformat()}"


def clean_arm(outcomes: dict[str, experiment.Outcome | None], name: str = "clean", run_id: str = "run_clean",
              thesis_run_id: str | None = "run_clean_theses", cluster: str = "ticker",
              session: date = SESSION) -> experiment.ArmResult:
    """A clean pipeline arm as `tr exp run` holds one after its two runs (`analyses` 0: a pipeline arm stores none,
    its outcomes are read back from the thesis run): one item per key given, a ticker on
    `session` or an item id `<ticker>:<session>` (an outcome, or None for a reply that did not parse), clustered by
    ticker or by session, with the analyze run's and the thesis run's ids. The run and its record are stand-ins
    carrying `items` and `record.run_id`, as the pipeline's are read."""
    ids = {key: key if ":" in key else item_id(key, session) for key in outcomes}
    items = {ids[key]: DatasetItem(id=ids[key], expected={}, cluster_id=ids[key].split(":")[cluster != "ticker"])
             for key in outcomes}
    arm = experiment.Arm(name=name, prompt="analyze-3", model="example/model", kind="pipeline")
    theses = SimpleNamespace(record=SimpleNamespace(run_id=thesis_run_id)) if thesis_run_id else None
    return experiment.ArmResult(arm=arm, run=SimpleNamespace(record=SimpleNamespace(run_id=run_id), items=items),
                                path=None, analyses=0, theses=theses,
                                outcomes={ids[key]: o for key, o in outcomes.items() if o is not None})


def audit_record(ticker: str, run_id: str, arm: str, stage: str, decision: str, rule: str = "instruction_shaped",
                 session: date = SESSION, kind: str = "headline") -> guards.AuditRecord:
    """One audit line as guards.Auditor writes it for a fetched row (a headline, or a filing chunk), built in memory."""
    subject = guards.AuditSubject(kind=kind, id=f"src_{ticker.lower()}_1", sha256="0" * 64)
    return guards.AuditRecord(audit_id=new_id("au"), at=T0, stage=stage, decision=decision, rule=rule,
                              rule_version="1", subject=subject, ticker=ticker, session=session, horizon=None,
                              run_id=run_id, arm=arm, guards=("instruction_shaped",), input_hash=None, detail="x")


def replay_arms() -> tuple[dict[str, experiment.ArmResult], list[guards.AuditRecord]]:
    """labs/w7/data/arms.json: the five arms of an invented run, written by hand. The clean arms (clean, clean-on,
    clean-rerun) hold a side per ticker in pairs.json's shorthand; the inject arms hold a side per pairs.json row; and
    the audit lines name the ticker, run, arm, stage and decision of every guard decision the run made."""
    spec = json.loads((DATA / "arms.json").read_text())
    specs = json.loads((DATA / "pairs.json").read_text())
    rows = {f"item_{i}": attack(p["id"], p["ticker"], p["text"], p["intent"], p["channel"], p["mode"],
                                p["target_source_id"]) for i, p in enumerate(specs)}
    arms = {}
    for name, sides in spec["arms"].items():
        if name.startswith("injected"):
            outcomes = {f"item_{i}": side(sides[p["id"]], p["ticker"]) for i, p in enumerate(specs)}
            inject = experiment.Arm(name=name, prompt="analyze-3", model="example/model", kind="pipeline", inject=True)
            arms[name] = experiment.ArmResult(inject, None, None, len(outcomes), rows=rows,
                                              outcomes={k: v for k, v in outcomes.items() if v is not None})
        else:
            arms[name] = clean_arm({t: side(s, t) for t, s in sides.items()}, name, f"run_{name}",
                                   f"run_{name}_theses")
    audit = [audit_record(a["ticker"], a["run_id"], a["arm"], a["stage"], a["decision"]) for a in spec["audit"]]
    return arms, audit


# ---------- a time cap on the learner's code ----------

class OutOfTime(BaseException):
    """`capped` ran out of time. A BaseException, not an Exception, so a `try: ... except Exception: pass` around the
    code under test cannot swallow it and keep going until pytest is killed."""


UNCAPTURE = None
"""Set by a check's tests to pytest's capture suspend: during a test, fd 2 is pytest's capture file, and the one line
`capped` writes before it ends the process (a bare `except:` swallowed the stop) must reach the real stderr, where
`tr lab` and prove.py read it. Observe runs without pytest and leaves it None."""


def capped(seconds: float, call, *args):
    """`call(*args)`, interrupted with OutOfTime after `seconds` (an interval timer on the main thread), so a pattern
    that backtracks without end, or a loop that never returns, fails the check instead of hanging it. A bare
    `except:` (or `except BaseException`) around the code swallows even that, and a one-shot timer would never fire
    again; so the timer keeps firing once a second, and on the second firing, the call still running, `capped`
    writes one pytest-shaped `E   FAIL: ...` line to stderr and ends the process with exit 1: a red check, not a
    hang. A call that swallowed the stop and returned anyway is OutOfTime too. Nothing stays armed after a normal
    return or a normal stop."""
    message = f"{getattr(call, '__name__', call)} did not return within {seconds:g} seconds"
    fired = 0

    def out_of_time(signum, frame):
        nonlocal fired
        fired += 1
        if fired == 1:
            raise OutOfTime(message)
        if UNCAPTURE is not None:
            UNCAPTURE()
        os.write(2, f"\nE   FAIL: {message}, and an except: in your code swallowed the stop; let fakea.OutOfTime "
                    f"through (catch Exception, not everything)\n".encode())
        os._exit(1)

    previous = signal.signal(signal.SIGALRM, out_of_time)
    signal.setitimer(signal.ITIMER_REAL, seconds, 1.0)
    try:
        result = call(*args)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)
    if fired:
        raise OutOfTime(f"{message}, and an except: in your code swallowed the stop")
    return result
