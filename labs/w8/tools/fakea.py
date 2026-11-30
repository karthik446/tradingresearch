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
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

from gigai_core.dataset import DatasetRef
from gigai_core.providers import CallSettings, ProviderIdentity
from gigai_core.records import RunRecord
from tradingresearch import analyze as an, cli, experiment, news, trace
from tradingresearch.commands import usage as usage_cmd
from tradingresearch.providers import anthropic
from tradingresearch.records import Congestion, IndicatorSnapshot, Level, SourceRef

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
# the discordant-pair rate a pre-registration says it is sized for: `ψ ≤ 0.14`, `psi <= 0.14`, `ψ up to 14%`, ...
PSI = re.compile(r"(?:ψ|\bpsi\b|discordant(?:-pair)?\s+rate(?:\s*\(ψ\))?)\s*(?:≤|<=|<|=|up to|of|at most|at|"
                 r"below|under|no more than)\s*(\d*\.?\d+)\s*(%?)", re.IGNORECASE)
MARGIN = re.compile(r"\bmargin\b\s*(?:=|of|is|at|:)?\s*(\d*\.?\d+)", re.IGNORECASE)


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


def row(body: list[list[str]], name: str) -> list[str] | None:
    return next((cells for cells in body if name in bare(cells[0])), None)


def tr_mentions(text: str) -> list[str]:
    """Every backticked `tr ...` in the text, in order."""
    return [" ".join(m.split()) for m in TR_MENTION.findall(text)]


def column_claims(text: str) -> list[tuple[str, str, bool, str]]:
    """Every column a sentence claims a `tr usage --by <view>` view has or lacks: (view, column, claimed present,
    sentence). A claim is `<name> column`, `<a>, <b> and <c> columns` or `column <name>` (a name backticked, or one
    bare word). `the <name> column of/in/from `tr usage --by <view>`` reads against the view that follows; any other
    claim reads against the nearest `--by` before it in the sentence, or the one after it when none precedes. A
    negation word between the two (no, not, without, lacks, never) reads as "lacks"."""
    out = []
    skip = ("a", "the", "one", "each", "every", "that", "this", "no", "its", "their", "which", "same", "own")
    for sentence in sentences(text):
        views = [(m.start(), m.group(1)) for m in re.finditer(r"--by\s+(\w+)", sentence)]
        for m in re.finditer(r"((?:`(?!tr\s)[^`]+`\s*(?:,\s*|and\s+|,\s*and\s+)?)+|(?<!\S)[\w$/-]+\s+)columns?\b"
                             r"|\bcolumns?\s+(?:`([^`]+)`|(?<!\S)([\w$/-]+))", sentence):
            names = re.findall(r"`([^`]+)`", m.group(1)) or [m.group(1).strip()] if m.group(1) else \
                [m.group(2) or m.group(3)]
            names = [name for name in names if name.lower() not in skip]
            before = [(pos, view) for pos, view in views if pos < m.start()]
            after = [(pos, view) for pos, view in views if pos > m.end()]
            of_view = after and re.match(r"\W*(?:of|in|from|under|printed by)\s+`tr\s", sentence[m.end():after[0][0]])
            if not names or not views:
                continue
            pos, view = after[0] if of_view or not before else before[-1]
            lo, hi = sorted((pos, m.start()))
            negated = bool(re.search(r"\b(no|not|without|lacks|lack|never|neither|nor)\b", sentence[lo:hi].lower()))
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
    record, path = usage_record(), Path(f"lab://runs/{RUN_ID}.jsonl")
    kept = trace.iter_runs, trace.calls
    trace.iter_runs, trace.calls = lambda data_dir: iter([(record, path)]), lambda run_path: iter(usage_calls())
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
