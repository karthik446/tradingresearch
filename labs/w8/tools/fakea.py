"""Invented FAKEA data for the week-8 lab checks and observe: one indicator snapshot and three headlines per day
(labs/w8/data), copied to every ticker-day of the learner's experiments/routing.toml, so the shipped pre-flight
(`experiment.stage` then `experiment.plan`) runs on the learner's arms exactly as `tr exp run` runs it before its first
call, for $0 and with no call after it; invented `trace.Call` rows, so `tr usage` prints each view's columns from
nothing a model wrote; and the shipped `tr` parser, so a command an ADR names is parsed by the code that would run it.
Nothing here is the author's news, the author's tickers or a model's reply. The checks import this module from
labs/w8/tools (sys.path), as observe does.

`capped` runs one call of the learner's code under an interval timer: a loop that never ends fails the check instead
of hanging it.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import shlex
import signal
import tempfile
import tomllib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

from gigai_core import DatasetItem, Run
from gigai_core.dataset import DatasetRef
from gigai_core.providers import CallSettings, ProviderIdentity, Turn
from gigai_core.records import RunRecord
from gigai_core.sample import Sample
from gigai_core.score import ScoreRecord
from tradingresearch import analyze as an, cli, experiment, news, thesis as th, trace, usage
from tradingresearch.commands import exp as exp_cmd, usage as usage_cmd
from tradingresearch.hashing import new_id
from tradingresearch.providers import anthropic
from tradingresearch.records import (Analysis, Claim, Congestion, EntryRule, IndicatorSnapshot, Level, NoTrade,
                                     SourceRef, Thesis)

ROOT = Path(__file__).resolve().parents[3]
DATA = Path(os.environ.get("TR_LAB_DATA", ROOT / "labs" / "w8" / "data"))
CONFIG = ROOT / "experiments" / "routing.toml"
ADR_DIR = ROOT / "docs" / "adr"
ADR_GLOB = "ADR-011-*.md"
TICKERS = tuple(f"FAKE{c}" for c in "ABCDEFGHIJ")
SESSIONS = (date(2026, 11, 10), date(2026, 11, 11), date(2026, 11, 12), date(2026, 11, 13))  # Tuesday to Friday
T0 = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)  # after the last session's close
PROBE_CAP = 0.01  # the cap the chapter runs the pre-flight at: refused before any call, every arm's floor printed
RUN_ID = "run_0123456789abcdef"  # stands in for a RUN_ID placeholder in a command an ADR names


def company(ticker: str) -> str:
    return f"Fake{ticker[-1]} Corp"


# ---------- the contexts and the news store ----------

def context(ticker: str, session: date) -> an.Context:
    """The invented snapshot of labs/w8/data/context.json as this ticker-day's context: bars, computed rows and three
    EDGAR rows, each with its own SourceRef, as `an.gather` would build it from fetched data."""
    raw = json.loads((DATA / "context.json").read_text())
    snap = raw["snapshot"]
    bars_id = f"src_bars_{ticker.lower()}_{session:%m%d}"
    snapshot = IndicatorSnapshot(ticker=ticker, session=session, values=snap["values"],
                                 levels=tuple(Level(**level) for level in snap["levels"]),
                                 congestion=Congestion(**snap["congestion"]), regime=snap["regime"],
                                 bars_source_id=bars_id, code_version=snap["code_version"])
    sources = [SourceRef(source_id=bars_id, kind="bars_daily", uri=f"lab://bars/{ticker}/{session}", retrieved_at=T0,
                         content_sha256="sha256:" + "a" * 64, feed="sip",
                         licence_note="invented bars for the week-8 labs")]
    rows = []
    for n, (name, value) in enumerate(snap["values"].items()):
        source_id = f"src_{ticker.lower()}_{session:%m%d}_c{n:02d}"
        sources.append(SourceRef(source_id=source_id, kind="computed", uri=f"lab://computed/{name}", retrieved_at=T0,
                                 content_sha256="sha256:" + "b" * 64, feed=None,
                                 licence_note="computed from invented bars"))
        rows.append(an.Row(source_id, name, value, an.unit_of(name)))
    for n, fact in enumerate(raw["edgar"]):
        source_id = f"src_{ticker.lower()}_e{n}"
        sources.append(SourceRef(source_id=source_id, kind="edgar_fact", uri=f"lab://edgar/{ticker}/{fact['name']}",
                                 retrieved_at=T0, content_sha256="sha256:" + "c" * 64, feed=None,
                                 licence_note="invented filing fact"))
        rows.append(an.Row(source_id, fact["name"], fact["value"], fact["unit"]))
    return an.Context(ticker, session, snapshot, sources, rows)


def contexts(config: experiment.Config) -> list[an.Context]:
    return [context(ticker, session) for ticker in config.tickers for session in config.sessions]


def headlines(ticker: str) -> list[news.Headline]:
    """The invented headlines of labs/w8/data/headlines.json under this ticker's invented company name."""
    raw = json.loads((DATA / "headlines.json").read_text())["headlines"]
    out = []
    for n, row in enumerate(raw):
        day = date.fromisoformat(row["day"])
        created = datetime(day.year, day.month, day.day, row["hour_utc"], tzinfo=UTC)
        out.append(news.Headline(article_id=10_000 * (ord(ticker[-1]) - 64) + n, headline=row["text"].format(company=company(ticker)),
                                 url=f"https://news.example.invalid/{ticker.lower()}/{n}", source=row["source"],
                                 created_at=created, symbols=(ticker,), retrieved_at=T0,
                                 content_sha256="sha256:" + "d" * 64))
    return out


def news_store(tickers: tuple[str, ...]) -> Path:
    """A temp data dir holding the invented headlines of every ticker, as `tr news` would have stored them."""
    data_dir = Path(tempfile.mkdtemp(prefix="labs-w8-"))
    for ticker in tickers:
        news.store(data_dir, ticker, headlines(ticker))
    return data_dir


# ---------- the pre-flight ----------

def load() -> experiment.Config:
    """The learner's config through the shipped loader, every refusal one SystemExit sentence that names the file by
    its repo path: the loader's own (`missing [...]`, a TTL it does not price), a TOML the parser rejects (a key
    written twice, an unclosed quote) and an arm table without a key the loader reads (`name`, `prompt`), which the
    loader raises raw. A check's first E line then reads `experiment.load refused experiments/routing.toml: ...`
    whatever the mistake."""
    path = repo_path(CONFIG)
    try:
        return experiment.load(CONFIG)
    except SystemExit as refusal:
        raise SystemExit(str(refusal).replace(str(CONFIG), path)) from None
    except tomllib.TOMLDecodeError as exc:
        raise SystemExit(f"{path}: not TOML: {exc}") from None
    except KeyError as exc:
        raise SystemExit(f"{path}: an [[arms]] table has no {exc} key; every arm needs `name` and `prompt`") from None


def staged(config: experiment.Config, provider) -> experiment.Staged:
    """Every arm's input, as `tr exp run` builds it before its first call: the headline rows read from the store."""
    return experiment.stage(config, contexts(config), provider, news_store(config.tickers))


def provider():
    """The Anthropic adapter with a key that is not one: the pre-flight prices requests, it sends none."""
    return anthropic.Anthropic("not-a-real-key")


def worst(config: experiment.Config) -> dict[str, experiment.Worst]:
    """Every arm's worst case (floor and bound) with no cap in the way: the numbers the refusal at $0.01 prints."""
    uncapped = replace(config, max_usd_per_arm=math.inf)
    adapter = provider()
    return experiment.plan(uncapped, staged(uncapped, adapter), adapter, anthropic.prices(experiment.models(config)))


def refusal(config: experiment.Config, cap: float = PROBE_CAP) -> str | None:
    """The OverCap message `tr exp run` would print at `cap`, or None when every arm's floor fits."""
    probed = replace(config, max_usd_per_arm=cap)
    adapter = provider()
    try:
        experiment.plan(probed, staged(probed, adapter), adapter, anthropic.prices(experiment.models(config)))
    except experiment.OverCap as exc:
        return str(exc)
    return None


# ---------- the learner's files ----------

def adr_paths() -> list[Path]:
    return sorted(ADR_DIR.glob(ADR_GLOB))


def repo_path(path: Path) -> str:
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


# ---------- the ADR as text: the shapes tests/test_week8.py reads, shared by observe and the checks ----------

LABELS = ("**Status:**", "**Options considered.**", "**Pre-registration", "**Decision.**", "**Consequences.**",
          "**Readings.**")
ROUTING_ROWS = ("all_claims_valid", "$ per ticker-day", "p50", "p95", "thesis changed")
JUDGE_ROWS = ("cost per call", "turnaround", "cost per day at 10x shortlist")
AWAITING, AWAITING_RUN = "awaiting experiment", "awaiting run"
NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
TR_MENTION = re.compile(r"`(tr\s[^`]*)`")
# the discordant-pair rate a pre-registration says it is sized for: `ψ ≤ 0.14`, `psi <= 0.14`, `ψ up to 14%`,
# `ψ of up to 14 percent`, `ψ no higher than 0.14`, `discordant-pair rate (ψ) at most 0.14`, ...
PSI = re.compile(r"(?:ψ|\bpsi\b|discordant(?:-pair)?\s+rate(?:\s*\(ψ\))?)\s*(?:(?:≤|<=|<|=|up to|of|at most|at|"
                 r"below|under|no (?:more|higher|larger|greater) than)\s*)+(\d*\.?\d+)\s*(%|percent|per cent)?",
                 re.IGNORECASE)
MARGIN = re.compile(r"\bmargin\b\s*(?:=|of|is|at|:)?\s*(\d*\.?\d+)", re.IGNORECASE)
CLAUSE_BREAK = re.compile(r"[;:]|,\s*(?:but|and|while|yet|though|whereas)\b|\s(?:but|while|whereas|yet)\s",
                          re.IGNORECASE)


def adr_text() -> str | None:
    """The first docs/adr/ADR-011-*.md, HTML comments stripped (a stub's TODO slots are not the learner's words)."""
    paths = adr_paths()
    return re.sub(r"<!--.*?-->", "", paths[0].read_text(), flags=re.S) if paths else None


def paragraph(text: str, label: str) -> str | None:
    """The text after `label` up to the next bold label (`\\n**`), whitespace collapsed; None if the label is absent."""
    if label not in text:
        return None
    body = re.split(r"\n\*\*", text.split(label, 1)[1], maxsplit=1)[0]
    return " ".join(body.split())


def numbers(text: str) -> list[float]:
    return [float(n.replace(",", "")) for n in NUMBER.findall(text)]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z`*(])", text) if s.strip()]


def tables(text: str) -> list[list[list[str]]]:
    """The cells of every markdown table, separator rows dropped (tests/test_week8.py's reading)."""
    found, block = [], []
    for line in [*text.splitlines(), ""]:
        if line.lstrip().startswith("|"):
            block.append([cell.strip() for cell in line.strip().strip("|").split("|")])
        elif block:
            found.append([cells for cells in block if not set("".join(cells)) <= set("-: ")])
            block = []
    return found


def bare(cell: str) -> str:
    return cell.lower().strip("`* ")


def table(text: str, columns: set[str]) -> tuple[list[str], list[list[str]]] | None:
    """The first table whose header holds every name in `columns`: (header, body), cells bare; None if there is none."""
    for found in tables(text):
        if found and columns <= {bare(c) for c in found[0]}:
            header, *body = found
            return [bare(c) for c in header], body
    return None


def heading(cell: str) -> str:
    """A header cell as a name: bare, a parenthesised note dropped (`sonnet (baseline)` is `sonnet`)."""
    return bare(re.sub(r"\s*\([^)]*\)", "", cell))


def tables_with(text: str, columns: set[str], any_of: bool = False) -> list[tuple[list[str], list[list[str]]]]:
    """Every table whose header holds every name in `columns` (with `any_of`, one or more of them after its first
    column), header cells read by `heading`: a draft table after the waiting one is a table too, and so is one that
    keeps only some of the names or writes `sonnet (baseline)`."""
    out = []
    for found in tables(text):
        header = [heading(c) for c in found[0]] if found else []
        if header and (columns <= set(header) or (any_of and columns & set(header[1:]))):
            out.append((header, found[1:]))
    return out


def row(body: list[list[str]], name: str) -> list[str] | None:
    return next((cells for cells in body if name in bare(cells[0])), None)


def tr_mentions(text: str) -> list[str]:
    """Every backticked `tr ...` in the text, in order."""
    return [" ".join(m.split()) for m in TR_MENTION.findall(text)]


def column_claims(text: str) -> list[tuple[str, str, bool, str]]:
    """Every column a sentence claims a `tr usage --by <view>` view has or lacks: (view, column, claimed present,
    sentence). A claim is `<name> column`, `<a>, <b> and <c> columns` or `column <name>` (a name backticked, or one
    bare word; two bare words when the view prints a column of that two-word name, `the mean latency column`). `the
    <name> column of/in/from `tr usage --by <view>`` reads against the view that follows; any other claim reads
    against the nearest `--by` before it in the sentence, or the one after it when none precedes. A negation word
    between the two (no, not, without, lacks, never) reads as "lacks"; the window stops at a clause break (`, but`,
    `;`, ` while `), so `has no `x` column, but it has a `y` column` claims `y` present."""
    out = []
    skip = ("a", "the", "one", "each", "every", "that", "this", "no", "its", "their", "which", "same", "own")
    for sentence in sentences(text):
        views = [(m.start(), m.group(1)) for m in re.finditer(r"--by\s+(\w+)", sentence)]
        if not views:
            continue
        for m in re.finditer(r"((?:`(?!tr\s)[^`]+`\s*(?:,\s*|and\s+|,\s*and\s+)?)+|(?<!\S)(?:[\w$/-]+\s+){1,2})"
                             r"columns?\b|\bcolumns?\s+(?:`([^`]+)`|(?<!\S)([\w$/-]+))", sentence):
            start = m.start()
            if m.group(1) and "`" in m.group(1):
                names = re.findall(r"`([^`]+)`", m.group(1))
            elif m.group(1):
                names = [m.group(1).strip()]
            else:
                names = [m.group(2) or m.group(3)]
            before = [(pos, view) for pos, view in views if pos < start]
            after = [(pos, view) for pos, view in views if pos > m.end()]
            of_view = after and re.match(r"\W*(?:of|in|from|under|printed by)\s+`tr\s", sentence[m.end():after[0][0]])
            pos, view = after[0] if of_view or not before else before[-1]
            if m.group(1) and "`" not in m.group(1) and " " in names[0]:
                words = names[0].split()
                printed = usage_columns(view) if view in usage_views() else []
                if names[0].lower() not in (c.lower() for c in printed):
                    names = words[-1:]  # the first word was an article or a verb: `the latency column`
                    start = m.start(1) + m.group(1).rindex(words[-1])
            names = [name for name in names if name.lower() not in skip]
            if not names:
                continue
            lo, hi = sorted((pos, start if pos < start else m.end()))
            window = sentence[lo:hi]
            window = CLAUSE_BREAK.split(window)[-1 if pos < start else 0]
            negated = bool(re.search(r"\b(no|not|without|lacks|lack|never|neither|nor)\b", window.lower()))
            out += [(view, name.strip(), not negated, sentence) for name in names]
    return out


# ---------- `tr usage` and the shipped parser ----------

def usage_calls() -> list[trace.Call]:
    """Two invented ticker-days of one invented analysis run: four calls, none a model's."""
    out = []
    for n, ticker in enumerate(("FAKEA", "FAKEB")):
        for k in range(2):
            out.append(trace.Call(run_id=RUN_ID, item_id=f"{ticker}:2026-11-10", started_at=T0, model="anthropic/claude-haiku-5.5",
                                  provider_route="anthropic:claude-haiku-5-5", arm="routing:routed", prompt_tokens=3000 + n,
                                  cache_write_tokens=None, cache_read_tokens=None, completion_tokens=400 + k,
                                  cost_usd=0.0005, latency_ms=1200 + 100 * k, status="succeeded", error=None,
                                  step="analyze"))
    return out


def usage_record() -> RunRecord:
    return RunRecord(run_id=RUN_ID, dataset=DatasetRef(id="routing", version="1", sha256="sha256:" + "e" * 64),
                     settings=CallSettings(model="anthropic/claude-haiku-5.5"),
                     provider=ProviderIdentity(provider="anthropic", endpoint="lab://none", adapter="lab"),
                     created_at=T0, spent_usd=0.002, calls_made=4, prices=(), repeats=1, tag="routing:routed:analyze-3")


def usage_output(by: str, run: str | None = None) -> str:
    """What `tr usage --by <by>` prints over the invented calls: the shipped `cmd_usage`, its run listing and call
    reading replaced by the invented run (no file read), the OpenRouter key absent (no key read)."""
    return usage_print([(usage_record(), usage_calls())], by, run)


def usage_print(runs: list[tuple[RunRecord, list[trace.Call]]], by: str, run: str | None = None) -> str:
    """The shipped `cmd_usage` over in-memory runs: `trace.iter_runs` and `trace.calls` answer from `runs`."""
    paths = {Path(f"lab://runs/{record.run_id}.jsonl"): calls for record, calls in runs}
    kept = trace.iter_runs, trace.calls
    trace.iter_runs = lambda data_dir: iter([(record, Path(f"lab://runs/{record.run_id}.jsonl")) for record, _ in runs])
    trace.calls = lambda run_path: iter(paths[run_path])
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            usage_cmd.cmd_usage(SimpleNamespace(by=by, run=run, since=None),
                                SimpleNamespace(data_dir=Path("data-dev"), provider="anthropic", openrouter_key=None))
    finally:
        trace.iter_runs, trace.calls = kept
    return out.getvalue()


def usage_columns(by: str) -> list[str]:
    """The column names of one `tr usage --by` view, read from its printed header."""
    header = usage_output(by).splitlines()[0]
    return [cell.strip() for cell in header.split("  ") if cell.strip()]


def usage_views() -> list[str]:
    return sorted(usage_cmd.VIEWS)


def tr_tokens(command: str) -> list[str]:
    """A backticked `tr ...` mention as argv (without `tr`), placeholders filled: RUN_ID, <run id>, <...>."""
    filled = re.sub(r"<[^<>]*>", RUN_ID, command)  # before the split: `<run id>` is one placeholder, not two words
    return [RUN_ID if token == "RUN_ID" else token for token in shlex.split(filled)[1:]]


def parsed(command: str) -> tuple[object | None, str]:
    """The shipped parser's reading of one `tr ...` mention: (namespace, "") or (None, what argparse said)."""
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            return cli.build_parser().parse_args(tr_tokens(command)), ""
    except SystemExit:
        lines = [line.strip() for line in err.getvalue().splitlines() if "error:" in line]
        return None, (lines[-1] if lines else "not accepted by the shipped `tr` parser")


# ---------- the replay: one invented run through the shipped compare, drift and usage ----------

REPLAY = DATA / "replay.json"  # what observe, the hints and the pages show
HIDDEN_REPLAY = DATA / "replay-hidden.json"  # a second shape the checks also read, so no constant text passes both
ROLES = ("baseline", "routed", "cached")
GRADER = "all_claims_valid"
STEPS = ("analyze", "thesis")
CLOSE, ATR = 100.0, 2.0  # a level moved past max(0.5% of it, 0.25 x ATR) counts as a changed thesis
LONG = dict(direction="long", entry=("stop", 102.0), stop=98.0, target=110.0, invalidation_price=98.0)


def roles(config: experiment.Config) -> dict[str, experiment.Arm]:
    """The config's arms by role: the first arm is the baseline, the arm with a cache on the baseline's model is the
    cached one, the arm whose analyze step is routed to another model is the routed one."""
    base = config.arms[0]
    found = {"baseline": base}
    for arm in config.arms[1:]:
        if arm.cache is not None and arm.route.analyze in (None, base.model) and "cached" not in found:
            found["cached"] = arm
        elif arm.route.analyze not in (None, base.model) and "routed" not in found:
            found["routed"] = arm
    missing = [role for role in ROLES if role not in found]
    if missing:
        raise SystemExit(f"experiments/routing.toml has no {' or '.join(missing)} arm among "
                         f"{[arm.name for arm in config.arms]}: the replay needs a baseline, a cached arm on the "
                         f"baseline's model and an arm whose analyze step is routed elsewhere")
    return found


def analysis(ticker: str, session: date) -> Analysis:
    """A minimal analysis record for the drift rule: its snapshot's ATR sets the level tolerance."""
    analysis_id = new_id("an")
    source = SourceRef(source_id="src_0123456789abcdef", kind="computed", uri="tradingresearch:indicators.py#rsi_14",
                       retrieved_at=T0, content_sha256="sha256:" + "0" * 64, feed=None,
                       licence_note="computed from invented bars")
    snapshot = IndicatorSnapshot(ticker=ticker, session=session, values={"close": CLOSE, "atr_14": ATR}, levels=(),
                                 congestion=None, regime="bull-normal", bars_source_id="src_bars", code_version="0.1.0")
    claim = Claim(claim_id=new_id("cl"), analysis_id=analysis_id, text="Close was {value} USD.", tag="fact",
                  value=CLOSE, unit="USD", source_ids=(source.source_id,), derived_from=(), steps=None)
    return Analysis(analysis_id=analysis_id, ticker=ticker, session=session, created_at=T0, run_id="run_0",
                    snapshot=snapshot, claims=(claim,), input_hash="sha256:" + "1" * 64, prompt_version="analyze-3",
                    model="example/model", sample_trace_id="tr_0", provider_route="lab:none",
                    terms_class="restricted", context_tokens=3000)


def thesis(a: Analysis, **overrides) -> Thesis:
    """A valid short-horizon long thesis on `a`; `overrides` move its levels."""
    fields = dict(LONG) | overrides
    kind, price = fields.pop("entry")
    start = T0 + timedelta(hours=16, minutes=30)
    words = {"prediction": "Closes above the range within 5 sessions.", "reason": "20-day high break.",
             "invalidation_text": "Back inside the range."}
    return Thesis(thesis_id=new_id("th"), analysis_id=a.analysis_id, ticker=a.ticker, horizon="short",
                  setup_type="breakout_20d", entry=EntryRule(kind=kind, price=price, window_start=start,
                                                             window_end=start + timedelta(hours=6, minutes=30)),
                  hold_sessions=5, evidence=("cl_0",), regime="bull-normal", arm="challenger",
                  sample_trace_id="tr_0", provider_route="lab:none", terms_class="restricted",
                  rules_version="1", created_at=T0, input_hash="sha256:" + "2" * 64, **(words | fields))


def outcome(ticker: str, session: date, changed: bool) -> experiment.Outcome:
    """One arm's outcome on a ticker-day: the thesis the baseline wrote, its target moved when `changed`."""
    a = analysis(ticker, session)
    levels = {"target": 116.0} if changed else {}
    checked = th.Checked(theses=[thesis(a, **levels)],
                         no_trades=[NoTrade(analysis_id=a.analysis_id, horizon=h, reason="no_setup", created_at=T0)
                                    for h in ("day", "swing")], rejected=[])
    return experiment.Outcome(a, checked)


class Replay:
    """One invented `tr exp run` as the shipped code reads it: a gigai_core `Run` per arm and step, an `ArmResult`
    per arm, `trace.Call` rows per call. Keyed by role; `names` maps each role to the learner's arm name."""

    def __init__(self, path: Path, config: experiment.Config):
        self.raw = json.loads(path.read_text())
        self.config = config
        self.arms = roles(config)
        self.names = {role: arm.name for role, arm in self.arms.items()}
        self.items = {item_id: DatasetItem(id=item_id, cluster_id=cluster, expected=None)
                      for item_id, cluster in self._clusters().items()}
        self._results: dict[str, experiment.ArmResult] = {}

    def _clusters(self) -> dict[str, str]:
        return {f"{ticker}:{session}": (session if self.config.cluster == "session" else ticker)
                for ticker in self.raw["tickers"] for session in self.raw["sessions"]}

    def rows(self, role: str) -> dict[str, dict]:
        return self.raw["arms"][role]["items"]

    def run_id(self, role: str, step: str) -> str:
        return self.raw["arms"][role]["analysis_run" if step == "analyze" else "thesis_run"]

    def record(self, role: str, step: str) -> RunRecord:
        arm, calls = self.arms[role], self.calls(role, step)
        model = (arm.route.analyze if step == "analyze" else arm.route.thesis) or arm.model
        return RunRecord(run_id=self.run_id(role, step), dataset=DatasetRef(id="routing", version="1",
                                                                             sha256="sha256:" + "e" * 64),
                         settings=CallSettings(model=model),
                         provider=ProviderIdentity(provider="anthropic", endpoint="lab://none", adapter="lab"),
                         created_at=T0, spent_usd=round(sum(c.cost_usd for c in calls), 6), calls_made=len(calls),
                         prices=(), repeats=1, tag=f"{self.config.name}:{arm.name}:{arm.prompt}")

    def run(self, role: str, step: str) -> Run:
        """The arm's run of one step; the analyze run carries the `all_claims_valid` score of every item."""
        run_id, samples, scores = self.run_id(role, step), [], []
        for n, (item_id, row) in enumerate(self.rows(role).items()):
            trace_id = f"tr_{run_id[4:12]}{n:04d}"
            samples.append(Sample(trace_id=trace_id, run_id=run_id, item_id=item_id, item_version="1",
                                  cluster_id=self.items[item_id].cluster_id, repeat_index=0,
                                  input=(Turn(role="user", content=f"{step} {item_id}"),), output_text="",
                                  output_parsed=None, parse_status="ok", outcome="succeeded", error=None,
                                  recorded_at=T0))
            if step == "analyze":
                scores.append(ScoreRecord(score_id=f"sc_{trace_id[3:]}", trace_id=trace_id, grader_id=GRADER,
                                          grader_version="lab", kind="code", value=float(row["valid"]),
                                          recorded_at=T0))
        return Run(record=self.record(role, step), items=self.items, samples=tuple(samples), scores=tuple(scores))

    def result(self, role: str) -> experiment.ArmResult:
        """The arm as `tr exp run` holds it after the run: both runs and the outcomes `drift` compares."""
        if role not in self._results:
            outcomes = {item_id: outcome(item_id.split(":")[0], date.fromisoformat(item_id.split(":")[1]),
                                         row["changed"]) for item_id, row in self.rows(role).items()}
            self._results[role] = experiment.ArmResult(arm=self.arms[role], run=self.run(role, "analyze"),
                                                       path=Path(f"lab://runs/{self.run_id(role, 'analyze')}.jsonl"),
                                                       analyses=len(outcomes), theses=self.run(role, "thesis"),
                                                       outcomes=outcomes, rows={})
        return self._results[role]

    def calls(self, role: str, step: str) -> list[trace.Call]:
        """The step's call per item, as `tr usage` reads a saved run."""
        arm, run_id = self.arms[role], self.run_id(role, step)
        model = (arm.route.analyze if step == "analyze" else arm.route.thesis) or arm.model
        return [trace.Call(run_id=run_id, item_id=item_id, started_at=T0, model=model, provider_route=c["served"],
                           arm=f"{self.config.name}:{arm.name}", prompt_tokens=c["tokens_in"],
                           cache_write_tokens=c["cache_write"], cache_read_tokens=c["cache_read"],
                           completion_tokens=c["tokens_out"], cost_usd=c["cost"], latency_ms=c["ms"],
                           status="succeeded", error=None, step=step)
                for item_id, row in self.rows(role).items() for c in [row[step]]]

    def runs(self) -> list[tuple[RunRecord, list[trace.Call]]]:
        return [(self.record(role, step), self.calls(role, step)) for role in ROLES for step in STEPS]

    # ---- what the shipped code says about it ----

    def metric(self, role: str):
        """`all_claims_valid` of `role` against the baseline: the shipped paired comparison (mean, diff, CI,
        McNemar's discordant counts b and c, the MDE)."""
        compared = experiment.compare(self.result("baseline").run, self.result(role).run, [GRADER])
        return compared.comparison.metrics[0]

    def mean(self, role: str) -> float:
        return experiment.means(self.result(role).run)[GRADER][0]

    def drift(self, role: str) -> experiment.Verdict:
        return experiment.drift(self.result("baseline"), self.result(role))

    def step_usage(self, role: str, step: str) -> usage.Usage:
        """The row `tr usage --by step --run <the arm's run of this step>` prints."""
        return usage.summarize(step, self.calls(role, step))

    def arm_usage(self, role: str) -> usage.Usage:
        """The arm's row of `tr usage --by arm`: both steps, 40 items, `$/item` the $ per ticker-day."""
        return usage.summarize(self.names[role], self.calls(role, "analyze") + self.calls(role, "thesis"))

    def fallbacks(self, role: str) -> tuple[int, int]:
        """(calls the fallback model served, calls) of the arm's analyze step: the served model is in each call's
        `provider_route`, which `tr usage` never prints."""
        calls = self.calls(role, "analyze")
        return sum(1 for c in calls if c.provider_route != c.model), len(calls)

    def exp_run_text(self) -> str:
        """The arm lines, compare blocks and drift lines `tr exp run` prints after the run, over this replay."""
        out = io.StringIO()
        base = self.result("baseline")
        with contextlib.redirect_stdout(out):
            for role in ROLES:
                r = self.result(role)
                scores = "  ".join(f"{g}={m:.3f} (n={n})" for g, (m, n) in experiment.means(r.run).items())
                print(f"arm {r.arm.name:<10} prompt={r.arm.prompt} run={r.run.record.run_id} "
                      f"theses={r.theses.record.run_id} spent=${r.run.record.spent_usd + r.theses.record.spent_usd:.4f} "
                      f"failed=0 analyses={r.analyses}")
                print(f"    {scores}")
            for role in ROLES[1:]:
                exp_cmd.show(base.arm.name, self.names[role], base.run, self.result(role).run, [GRADER])
            for role in ROLES[1:]:
                found = self.drift(role)
                print(f"drift {base.arm.name} -> {self.names[role]}: changed {found.attack_success:.3f}  "
                      f"CI {exp_cmd.interval(found)}  n={found.n}")
        return out.getvalue()

    def usage_text(self, by: str, run: str | None = None) -> str:
        return usage_print(self.runs(), by, run)


def replay(config: experiment.Config, hidden: bool = False) -> Replay:
    return Replay(HIDDEN_REPLAY if hidden else REPLAY, config)


# ---------- a time cap on the learner's code ----------

class OutOfTime(BaseException):
    """`capped` ran out of time. A BaseException, not an Exception, so a `try: ... except Exception: pass` around the
    code under test cannot swallow it and keep going until pytest is killed."""


UNCAPTURE = None
"""Set by a check's tests to pytest's capture suspend: during a test, fd 2 is pytest's capture file, and the one line
`capped` writes before it ends the process (a bare `except:` swallowed the stop) must reach the real stderr, where
`tr lab` and prove.py read it. Observe runs without pytest and leaves it None."""


def capped(seconds: float, call, *args):
    """`call(*args)`, interrupted with OutOfTime after `seconds` (an interval timer on the main thread), so a loop
    that never returns fails the check instead of hanging it. A bare `except:` (or `except BaseException`) around
    the code swallows even that, and a one-shot timer would never fire again; so the timer keeps firing once a
    second, and on the second firing, the call still running, `capped` writes one pytest-shaped `E   FAIL: ...` line
    to stderr and ends the process with exit 1: a red check, not a hang. A call that swallowed the stop and returned
    anyway is OutOfTime too. Nothing stays armed after a normal return or a normal stop."""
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
