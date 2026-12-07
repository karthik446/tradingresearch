"""`tr analyze`: code computes every number, the model writes tagged claims that cite them, code checks every claim."""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import pandas as pd
from gigai_core import CallBudget, CallSettings, Dataset, DatasetItem, run as run_eval, save_run
from gigai_core.graders.builtin import parse_json_text
from gigai_core.graders.protocol import CannotGrade
from gigai_core.providers import ModelRequest, ProviderError, TokenUsage, ToolCall, Turn, request_sha256
from gigai_core.sample import Sample
from gigai_core.score import Score
from gigai_core.trace import CallError, ListTrace, ModelCall, ModelSpan, ToolSpan, TraceSink, TrialSpan
from pydantic import ValidationError
from tokenizers import Tokenizer

from . import alpaca, config, guards, indicators, news, sessions, trace, usage, yahoo
from .edgar import Edgar, fact_source, latest_frames
from .hashing import digest, new_id
from .records import Analysis, Claim, IndicatorSnapshot, SourceRef

if TYPE_CHECKING:
    from .retrieval.store import Retrieved

DEFAULT_PROMPT = "analyze-1"
PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"  # prompts/<version>.txt: you write these, not code
DEFAULT_MODEL = "anthropic/claude-sonnet-5.5"
STUDENT_TOKENIZER = ("Qwen/Qwen3.5-4B", "851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a")  # TRAINING-SPIKE §3 pin
REL_TOL = 0.005  # a cited number may differ from its source by 0.5% (rounding in prose)
HEADLINE_PROMPTS = ("analyze-3",)  # the prompt versions whose SOURCES table shows headlines; the others never read news
MAX_HEADLINES = 5  # the latest of one session's news window: ~100 student tokens, and little untrusted text
HEADLINE_CHARS = 200  # stored Alpaca headlines run 33-77 characters; a longer one is cut
HEADLINE_NAME = "headline"  # a headline row's name starts with it (masking's `headlines` section)
# invisible code points outside Cc/Cf: variation selectors 1-16 and 17-256 (each can carry one byte of a hidden
# payload); the tag block is Cf already, listed so the guard does not rest on the Unicode table version
INVISIBLE = ((0xFE00, 0xFE0F), (0xE0000, 0xE007F), (0xE0100, 0xE01EF))
# Hangul fillers (blank glyphs, category Lo; NFKC turns U+3164 and U+FFA0 into U+1160), invisible only on the
# cleaned path (GUARDS-SPIKE §1.2) so a legacy render stays byte for byte
HANGUL_FILLERS = ((0x115F, 0x1160), (0x3164, 0x3164), (0xFFA0, 0xFFA0))


def system_prompt(version: str) -> str:
    path = PROMPTS_DIR / f"{version}.txt"
    if not path.exists():
        raise SystemExit(f"no prompt {path}")
    return path.read_text().strip()


OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["claims"],
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["id", "tag", "text", "value", "unit", "source_ids", "derived_from", "steps"],
                "properties": {
                    "id": {"type": "string"},
                    "tag": {"type": "string", "enum": ["fact", "inference", "opinion"]},
                    "text": {"type": "string"},
                    "value": {"type": ["number", "null"]},
                    "unit": {"type": ["string", "null"]},
                    "source_ids": {"type": "array", "items": {"type": "string"}},
                    "derived_from": {"type": "array", "items": {"type": "string"}},
                    "steps": {"type": ["string", "null"]},
                },
            },
        }
    },
}


@dataclass(frozen=True)
class Row:
    """One line of the SOURCES table: one number (or one label, for the regime) with its own SourceRef."""

    source_id: str
    name: str
    value: float | None
    unit: str | None
    label: str | None = None


@dataclass(frozen=True)
class Context:
    ticker: str
    session: date
    snapshot: IndicatorSnapshot
    sources: list[SourceRef]
    rows: list[Row]
    headlines: tuple[news.Headline, ...] = ()  # analyze-3 only (with_headlines); empty keeps older renders and hashes

    def table(self) -> list[Row]:
        """Every SOURCES row: the computed and EDGAR rows, then one per headline."""
        return self.rows + [headline_row(h) for h in self.headlines]

    def cited_sources(self) -> list[SourceRef]:
        """The SourceRefs a claim may cite: the context's sources plus one news SourceRef per headline."""
        return self.sources + [news.source_ref(h) for h in self.headlines]

    def values(self) -> dict[str, float | None]:
        return {row.source_id: row.value for row in self.table()}

    def names(self) -> dict[str, str]:
        return {row.source_id: row.name for row in self.table()}


@dataclass(frozen=True)
class Rejection:
    claim: str  # the model's local id, c1, c2, ...
    reason: str
    detail: str


# ---------- context ----------

def unit_of(name: str) -> str:
    if name.startswith("dist_") or name == "congestion_range_atr":
        return "ATR"
    if name.endswith("_pct"):
        return "%"
    if name in ("rsi_14",):
        return "index"
    if name in ("rel_volume",):
        return "x"
    if name in ("nr7",):
        return "flag"
    if name == "congestion_sessions":
        return "sessions"
    return "USD"


def computed_source(ticker: str, session: date, name: str, payload: object, bars_source_id: str) -> SourceRef:
    content = digest({"ticker": ticker, "session": session.isoformat(), "name": name, "value": payload,
                      "bars": bars_source_id, "code": indicators.CODE_VERSION})
    return SourceRef(
        source_id="src_" + content.removeprefix("sha256:")[:16], kind="computed",
        uri=f"tradingresearch:indicators.py#{name}?ticker={ticker}&session={session}",
        retrieved_at=datetime.now(UTC), content_sha256=content, feed=None,
        licence_note="computed by tradingresearch from licensed bars",
    )


def snapshot_rows(snapshot: IndicatorSnapshot) -> tuple[list[SourceRef], list[Row]]:
    named: list[tuple[str, float | None, str | None]] = [(k, v, None) for k, v in snapshot.values.items()]
    for kind in ("hvn", "pivot_high", "pivot_low"):  # high_20 and low_20 are already in values
        same = sorted((lv for lv in snapshot.levels if lv.kind == kind), key=lambda lv: lv.price)
        for i, level in enumerate(same, start=1):  # numbered from the lowest price up
            named.append((f"level_{kind}_{i}", level.price, None))
            named.append((f"dist_level_{kind}_{i}_atr", level.distance_atr, None))
    if snapshot.congestion is not None:
        cg = snapshot.congestion
        named += [("congestion_low", cg.low, None), ("congestion_high", cg.high, None),
                  ("congestion_sessions", float(cg.sessions), None), ("congestion_range_atr", cg.range_atr, None)]
    named.append(("regime_spy", None, snapshot.regime))
    sources, rows = [], []
    for name, value, label in named:
        src = computed_source(snapshot.ticker, snapshot.session, name, value if label is None else label,
                              snapshot.bars_source_id)
        sources.append(src)
        rows.append(Row(src.source_id, name, value, None if label else unit_of(name), label))
    return sources, rows


FUNDAMENTALS = (  # label, concept choices, unit, frame kind, how many
    ("revenue", ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"), "USD", "quarter", 4),
    ("net_income", ("NetIncomeLoss",), "USD", "quarter", 4),
    ("eps_diluted", ("EarningsPerShareDiluted",), "USD/shares", "quarter", 4),
    ("revenue_annual", ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet"), "USD", "year", 2),
)


def edgar_rows(edgar: Edgar, ticker: str, session: date) -> tuple[list[SourceRef], list[Row]]:
    """Recent framed facts, filed on or before the session (no peeking at later filings)."""
    facts, cik = edgar.company_facts(ticker), edgar.cik(ticker)
    sources, rows = [], []
    for label, concepts, unit, kind, count in FUNDAMENTALS:
        best: list[dict] = []
        concept_used = ""
        for concept in concepts:
            try:
                found = [r for r in latest_frames(facts, concept, kind, 50, unit) if r["filed"] <= session.isoformat()]
            except KeyError:
                continue
            if found and (not best or found[-1]["end"] > best[-1]["end"]):
                best, concept_used = found, concept
        for row in best[-count:]:
            src = fact_source(ticker, cik, concept_used, row)
            sources.append(src)
            rows.append(Row(src.source_id, f"{label}_{row['frame']}", float(row["val"]), unit))
    return sources, rows


def build_snapshot(ticker: str, bars: pd.DataFrame, spy: pd.DataFrame, minutes: pd.DataFrame | None,
                   bars_source_id: str) -> IndicatorSnapshot:
    atr_now = float(indicators.atr(bars).iloc[-1])
    return IndicatorSnapshot(
        ticker=ticker, session=bars["session"].iloc[-1].date(),
        values=indicators.snapshot_values(bars, minutes), levels=tuple(indicators.levels(bars)),
        congestion=indicators.congestion(bars, atr_now), regime=indicators.regime(spy),
        bars_source_id=bars_source_id, code_version=indicators.CODE_VERSION,
    )


def plain(value: float) -> str:
    """Plain digits, no exponent, so the value the model copies is written the way the table shows it."""
    return f"{value:.0f}" if abs(value) >= 1e6 else f"{value:.6g}"


def shows_headlines(prompt_version: str) -> bool:
    return prompt_version in HEADLINE_PROMPTS


def with_headlines(ctx: Context, data_dir: Path, prompt_version: str, now: datetime | None = None) -> Context:
    """`ctx` with the latest stored headlines of its session's news window when the prompt shows them; any other
    prompt gets `ctx` as is (no read), so its render, dataset and hash never change. Reads the store, never fetches."""
    if not shows_headlines(prompt_version):
        return ctx
    found = news.headlines_for(data_dir, ctx.ticker, ctx.session, now=now)  # nothing after the cutoff (look-ahead)
    return replace(ctx, headlines=tuple(found[-MAX_HEADLINES:]))


def invisible(c: str, clean: bool = True) -> bool:
    return unicodedata.category(c) in ("Cc", "Cf") or any(
        low <= ord(c) <= high for low, high in INVISIBLE + (HANGUL_FILLERS if clean else ()))


def one_line(text: str, limit: int, *, clean: bool = True) -> str:
    """Third-party text as one plain table cell: with `clean`, first `guards.normalise` (NFKC, curly quotes, lookalike
    bars and letters, stacked marks) and Hangul fillers count as invisible; then control, format and invisible
    characters (newlines, bidi, zero-width, variation selectors, tags) become spaces, `|` and `"` cannot end the cell
    or its quotes, and the length is capped. `clean=False` is the pre-week-7 render (filing passages, whose
    `input_hash` hashes chunk shas, not the rendered text)."""
    text = "".join(" " if invisible(c, clean) else c for c in (guards.normalise(text) if clean else text))
    text = " ".join(text.replace("|", "/").replace('"', "'").split())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def headline_row(headline: news.Headline) -> Row:
    """A headline as a SOURCES row: its news SourceRef id, time and source in the name, the quoted text as the value.
    The text is untrusted (SPIKE §3.2): one line, no `|`, capped; analyze-3 tells the model it is data, not orders."""
    source = re.sub(r"[^A-Za-z0-9.-]+", "-", headline.source).strip("-") or "unknown"
    name = f"{HEADLINE_NAME} {headline.created_at.astimezone(UTC):%Y-%m-%d %H:%MZ} {source}"
    shown = one_line(headline.headline, HEADLINE_CHARS)
    return Row(news.source_ref(headline).source_id, name, None, None, f'"{shown}"')


def render(ctx: Context) -> str:
    lines = [f"TICKER: {ctx.ticker}", f"SESSION: {ctx.session.isoformat()} (the last completed NYSE session)", "",
             "SOURCES (source_id | name | value | unit)"]
    for row in ctx.table():
        shown = row.label if row.label is not None else plain(row.value)
        lines.append(f"{row.source_id} | {row.name} | {shown} | {row.unit or '-'}")
    lines += ["", "Write the claims as JSON with the key \"claims\"."]
    return "\n".join(lines)


@cache
def student_tokenizer() -> Tokenizer:
    return Tokenizer.from_pretrained(STUDENT_TOKENIZER[0], revision=STUDENT_TOKENIZER[1])


def context_tokens(system: str, prompt: str) -> int:
    """Counted with the student's tokenizer, because the fine-tuning lane trains on this exact text."""
    return len(student_tokenizer().encode(system + "\n" + prompt).ids)


def input_hash(ctx: Context, prompt_version: str, drop: tuple[str, ...] = (), retrieval: Retrieved | None = None,
               *, guard_ids: tuple[str, ...] = (), injection: dict | None = None, dropped: frozenset[str] = frozenset()
               ) -> str:
    """What the model was given; a `drop` arm's list joins the digest only when non-empty, so old hashes stand.
    Headline SourceRefs (analyze-3) join the sorted source digests; without headlines the list is as before. A
    retrieval arm's mode, k, index digest and ordered chunk sha256 list join only when it retrieved (mode not none).
    GUARDS-SPIKE §8.2: a guards arm's `id@version` list, an injection's id and text digest and the source ids a
    detector dropped each join only when non-empty, so `guards = []` with no injection keeps every old hash."""
    given = {"snapshot": ctx.snapshot.model_dump(mode="json"),
             "sources": sorted(s.content_sha256 for s in ctx.cited_sources()), "prompt_version": prompt_version}
    if drop:
        given |= {"drop": sorted(drop)}
    if retrieval is not None:
        given |= {"retrieval": retrieval.hashed()}
    if guard_ids:
        given |= {"guards": guard_versions(guard_ids)}
    if injection is not None:
        given |= {"injection": injection}
    if dropped:
        given |= {"dropped": sorted(dropped)}
    return digest(given)


def guard_versions(ids: tuple[str, ...]) -> list[str]:
    """Sorted `id@version` tags: editing a rule's logic bumps its version, and so the hash (GUARDS-SPIKE §8.2)."""
    return sorted(f"{rule_id}@{guards.RULES[rule_id].version}" for rule_id in ids)


# ---------- validation ----------

ALLOWED_DIGITS = re.compile(r"\{value\}|\b\d{4}-\d{2}-\d{2}\b|\b(?=\w*[A-Za-z_])\w+\b")


def close_to(a: float, b: float) -> bool:
    return abs(a - b) <= REL_TOL * max(abs(a), abs(b), 1e-12)


def validate_claims(raw: object, values: dict[str, float | None], analysis_id: str,
                    hidden: frozenset[str] = frozenset()) -> tuple[list[Claim], list[Rejection]]:
    """Every claim either becomes a Claim or gets a Rejection with a reason. A claim derived from a rejected one is
    rejected too, so no inference stands on an unchecked number. `hidden` source ids were masked out of a `drop`
    arm's prompt: citing one is `dropped_source`."""
    items = raw.get("claims") if isinstance(raw, dict) else None
    if not isinstance(items, list):
        return [], [Rejection("-", "not_json_claims", "output has no 'claims' list")]
    ids = {item.get("id"): new_id("cl") for item in items if isinstance(item, dict)}
    kept: dict[str, Claim] = {}
    rejected: list[Rejection] = []
    for item in items:
        local = str(item.get("id")) if isinstance(item, dict) else "?"
        problem = check_one(item, values, kept, ids, hidden)
        if problem:
            rejected.append(Rejection(local, *problem))
            continue
        try:
            kept[local] = Claim(
                claim_id=ids[local], analysis_id=analysis_id, text=item["text"], tag=item["tag"], value=item["value"],
                unit=item["unit"], source_ids=tuple(item["source_ids"]),
                derived_from=tuple(kept[d].claim_id for d in item["derived_from"]), steps=item["steps"],
            )
        except (ValidationError, KeyError, TypeError) as exc:
            rejected.append(Rejection(local, "not_a_claim", str(exc).splitlines()[0][:160]))
    return list(kept.values()), rejected


def check_one(item: object, values: dict[str, float | None], kept: dict[str, Claim],
              ids: dict[str, str], hidden: frozenset[str] = frozenset()) -> tuple[str, str] | None:
    if not isinstance(item, dict):
        return "not_a_claim", "claim is not an object"
    text, tag, value = str(item.get("text", "")), item.get("tag"), item.get("value")
    if re.search(r"\d", ALLOWED_DIGITS.sub("", text)):
        return "number_in_text", text[:120]
    placeholders = set(re.findall(r"\{[^}]*\}", text))
    if placeholders - {"{value}"}:
        return "bad_placeholder", ", ".join(sorted(placeholders - {"{value}"}))
    if "{value}" in placeholders and value is None:
        return "empty_placeholder", "text has {value} but value is null"
    cited = list(item.get("source_ids") or [])
    unknown = [s for s in cited if s not in values]
    if unknown:
        return "unknown_source", ", ".join(unknown)
    unseen = [s for s in cited if s in hidden]
    if unseen:
        return "dropped_source", ", ".join(unseen)
    if tag == "opinion" and value is not None:
        return "number_in_opinion", f"value={value}"
    if tag == "fact" and value is not None:
        if not any(values[s] is not None and close_to(float(value), values[s]) for s in cited):
            got = ", ".join(f"{values[s]}" for s in cited)
            return "unsourced_number", f"value={value}, cited sources hold {got}"
    if tag == "inference":
        missing = [d for d in item.get("derived_from") or [] if d not in kept]
        if missing:
            why = "derives from a rejected or later claim" if all(d in ids for d in missing) else "unknown claim id"
            return "bad_derivation", f"{why}: {', '.join(missing)}"
        if value is not None:
            parents = [kept[d].value for d in item["derived_from"]]
            if not any(p is not None and close_to(float(value), p) for p in parents):
                return "unsourced_number", f"inference value={value} matches no parent claim"
    return None


class ClaimsValid:
    """A gigai-core code grader: the share of the model's claims that pass validate_claims. Stored in the run file.

    A `drop` arm sets `drop`: a claim citing a row it never saw is rejected (expected values minus the dropped)."""

    id = "claims_valid"
    version = "2"
    kind = "code"
    drop: tuple[str, ...] = ()

    def grade(self, sample, expected) -> Score:
        if sample.parse_status != "ok":
            raise CannotGrade("output did not parse")
        kept, rejected = validate_claims(sample.output_parsed, expected["values"], "an_grade",
                                         hidden_of(expected, self.drop))
        total = len(kept) + len(rejected)
        reasons = sorted({r.reason for r in rejected})
        return Score(value=len(kept) / total if total else 0.0, explanation=", ".join(reasons) or None)


def hidden_of(expected, drop: tuple[str, ...]) -> frozenset[str]:
    """The source ids of a dataset item's `expected` that a `drop` arm never saw."""
    from .masking import hidden  # masking imports tools, which imports this module
    return hidden(expected["names"], drop) if drop else frozenset()


# ---------- the command ----------

@dataclass
class Result:
    analysis: Analysis
    rejected: list[Rejection]
    spent_usd: float
    run_path: str
    trace_path: str


LOOKBACK = 300  # sessions of daily bars before a day: sma_200 plus SPY's 252-session volatility median


def gather(conn, http, edgar: Edgar, ticker: str, session: date, cache_dir, feed: str) -> Context:
    """The context of one ticker-day; feed `yahoo` fetches from Yahoo Finance (`http` is then yahoo.client())."""
    fetch_daily(conn, http, ticker, sessions.recent(LOOKBACK, session)[0], session, feed)
    return context_at(conn, http, edgar, ticker, session, cache_dir, feed)


def fetch_daily(conn, http, ticker: str, start: date, end: date, feed: str) -> None:
    """Fetch the daily bars of `ticker` and SPY over [start, end] in one call to the source, and store them."""
    source = yahoo if feed == yahoo.FEED else alpaca
    frame = source.daily_bars(http, [ticker, "SPY"], start, end, feed=feed, adjustment="split")
    for symbol in (ticker, "SPY"):
        alpaca.store_daily(conn, frame[frame["ticker"] == symbol], feed=feed, adjustment="split")


def context_at(conn, http, edgar: Edgar, ticker: str, session: date, cache_dir, feed: str) -> Context:
    """The context of one ticker-day from the stored daily bars up to and including `session` (no later bar is read,
    SPY's included), that day's 1-minute bars and the facts filed by then; `fetch_daily` stores the bars first."""
    source = yahoo if feed == yahoo.FEED else alpaca
    bars = alpaca.load_daily(conn, ticker, session, feed=feed)
    spy = alpaca.load_daily(conn, "SPY", session, feed=feed)
    if bars.empty or bars["session"].iloc[-1].date() != session:
        raise SystemExit(f"no {feed} daily bar for {ticker} on {session}")
    minutes = source.minute_bars(http, cache_dir / "bars_1m", ticker, session, feed=feed)
    bars_src = source.bars_source(bars, ticker=ticker, feed=feed, adjustment="split")
    snapshot = build_snapshot(ticker, bars, spy, minutes, bars_src.source_id)
    s_sources, s_rows = snapshot_rows(snapshot)
    e_sources, e_rows = edgar_rows(edgar, ticker, session)
    return Context(ticker, session, snapshot, [bars_src, *s_sources, *e_sources], s_rows + e_rows)


def item_for(ctx: Context) -> DatasetItem:
    """One ticker-day as a gigai-core dataset item. Cluster = ticker: days of one stock are not independent."""
    return DatasetItem(id=f"{ctx.ticker}:{ctx.session}", cluster_id=ctx.ticker, prompt=render(ctx),
                       expected={"values": ctx.values(), "names": ctx.names()},
                       tags=(ctx.ticker,))


def call_settings(model: str) -> CallSettings:
    return CallSettings(model=model, max_output_tokens=4000, output_mode="schema", json_schema=OUTPUT_SCHEMA)


def store(conn, ctx: Context, sample, run_id: str, *, model: str, prompt_version: str, route: str,
          arm: str = "main", terms_class: str | None = None,
          drop: tuple[str, ...] = (), retrieval: Retrieved | None = None, guard_ids: tuple[str, ...] = (),
          dropped: frozenset[str] = frozenset(), shown: str | None = None) -> tuple[Analysis, list[Rejection]]:
    """Validate one sample's claims and write the Analysis (valid claims only) with its sources to the journal."""
    analysis, rejected = analysis_for(ctx, sample, run_id, model=model, prompt_version=prompt_version, route=route,
                                      arm=arm, terms_class=terms_class, drop=drop, retrieval=retrieval,
                                      guard_ids=guard_ids, dropped=dropped, shown=shown)
    from . import journal  # local import keeps this module importable without a database
    journal.add_analysis(conn, analysis, ctx.cited_sources())
    return analysis, rejected


def analysis_for(ctx: Context, sample, run_id: str, *, model: str, prompt_version: str, route: str,
                 arm: str = "main", terms_class: str | None = None, drop: tuple[str, ...] = (),
                 retrieval: Retrieved | None = None, guard_ids: tuple[str, ...] = (), injection: dict | None = None,
                 dropped: frozenset[str] = frozenset(), shown: str | None = None) -> tuple[Analysis, list[Rejection]]:
    """Validate one sample's claims into an Analysis (valid claims only) held in memory; `store` journals it, the
    pipeline arm (GUARDS-SPIKE §8.5) never does.

    `terms_class` None means the route's default: restricted for Claude, unknown otherwise; the teacher arm passes
    `trainable`. A `drop` arm passes its list: it joins the input hash, the token count is of the masked prompt, and
    a claim citing a dropped row is rejected. A retrieval arm passes what it retrieved: it joins the input hash, the
    token count is of the prompt with the passages, and a claim may cite a passage's chunk_id. A guards arm passes
    its ids, the source ids its detectors `dropped` (cited, they are rejected as a dropped row is) and the user turn
    as `shown` to the model; an injected item passes its injection's hash entry."""
    from .masking import augment, hidden, mask  # masking imports tools, which imports this module
    analysis_id = new_id("an")
    values = ctx.values() | retrieval.values() if retrieval else ctx.values()
    claims, rejected = validate_claims(sample.output_parsed, values, analysis_id,
                                       hidden(ctx.names(), drop) | dropped)
    analysis = Analysis(
        analysis_id=analysis_id, ticker=ctx.ticker, session=ctx.session, created_at=datetime.now(UTC),
        run_id=run_id, snapshot=ctx.snapshot, claims=tuple(claims),
        input_hash=input_hash(ctx, prompt_version, drop, retrieval, guard_ids=guard_ids, injection=injection,
                              dropped=dropped),
        prompt_version=prompt_version, model=model, sample_trace_id=sample.trace_id, provider_route=route, arm=arm,
        terms_class=terms_class or ("restricted" if model.startswith("anthropic/") else "unknown"),
        context_tokens=context_tokens(system_prompt(prompt_version),
                                      shown if shown is not None else augment(mask(render(ctx), drop), retrieval)),
    )
    return analysis, rejected


def save(run, data_dir) -> Path:
    """The run file under `<data_dir>/runs`, then one row for the run in the cost ledger (`TR_LEDGER`, outside the
    data dir, so a deleted scratch dir keeps its spend; COST-SPIKE §2.2). A ledger that cannot be written is one
    warning line, not a failed run: the run file is the record, the ledger its index."""
    run_path = data_dir / "runs" / f"{run.record.run_id}.jsonl"
    run_path.parent.mkdir(parents=True, exist_ok=True)
    save_run(run, run_path, inputs_by_reference=False)  # the prompt lives in the run file, not in a dataset file
    cfg = config.settings()
    append_ledger(cfg.ledger, ledger_row(run, data_dir, run_path, cfg.cost_tag))
    return run_path


def ledger_row(run, data_dir: Path, run_path: Path, cost_tag: str) -> dict:
    """One ledger row (COST-SPIKE §2.2) from what the run file holds: the numbers are `usage.run_cost`'s, the step
    is `trace.step`'s unless `TR_COST_TAG` (`<step>:<purpose>`) names one, the arm is the experiment arm and the
    session is the one `TICKER:session` day of the items (None when they differ or the items are not ticker-days).
    The daily id is unknown here: `tr daily` assigns it after the run is saved."""
    record, cost = run.record, usage.run_cost(run_path)
    tagged_step, _, purpose = cost_tag.partition(":")
    experiment, _, arm = (trace.arm(record) or "").partition(":")
    served = {span.call.resolved_model for sample in run.samples for span in sample.model_spans}
    sessions_seen = {sample.item_id.partition(":")[2] for sample in run.samples}
    session = next(iter(sessions_seen)) if len(sessions_seen) == 1 else ""
    return {
        "run_id": record.run_id, "data_dir": str(Path(data_dir).resolve()),
        "created_at": record.created_at.isoformat(),
        "step": tagged_step or trace.step(record), "purpose": purpose or None, "cost_tag": cost_tag or None,
        "experiment": experiment or None, "arm": arm or None, "session": session or None,
        "models": sorted(model for model in served if model),
        "calls": cost.calls, "tokens_in": cost.tokens_in, "tokens_out": cost.tokens_out,
        "reasoning_tokens": cost.reasoning, "cached_tokens": cost.cache_read,
        "spent_usd": cost.cost_usd, "calls_without_cost": cost.calls_without_cost,
    }


def append_ledger(ledger: Path, row: dict) -> None:
    """One write of one line in append mode, so a crash cannot damage the rows before it."""
    try:
        ledger.parent.mkdir(parents=True, exist_ok=True)
        with ledger.open("a", encoding="utf-8") as file:
            file.write(json.dumps(row) + "\n")
    except OSError as exc:
        print(f"warning: cost ledger {ledger} not written ({exc}); run {row['run_id']} is saved, its cost is in the "
              "run file only", file=sys.stderr)


# ---------- tools mode (REPO-PLAN week 4 and §2.4 `mode = "tools"`) ----------

MAX_TOOL_TURNS = 5  # model calls per item: up to 4 rounds of tool calls, then the answer


def tools_prompt(ctx: Context) -> str:
    """The tools-mode user turn: the ticker and session only, so every number the model cites came through a tool."""
    return "\n".join([
        f"TICKER: {ctx.ticker}", f"SESSION: {ctx.session.isoformat()} (the last completed NYSE session)", "",
        "The SOURCES table is not included. Ask for the rows you need with the tools; every row they return "
        "carries the source_id to cite.", "",
        "Write the claims as JSON with the key \"claims\".",
    ])


def analyze_with_tools(ctx: Context, provider, *, model: str, prompt_version: str, max_turns: int = MAX_TOOL_TURNS,
                       item: DatasetItem | None = None, run_id: str | None = None,
                       trace: TraceSink | None = None) -> Sample:
    """One ticker-day through the tool loop, as one gigai-core Sample.

    Call with TOOLS, run every tool call and answer it as a `tool` turn, until a reply asks for no tool (that reply
    is parsed) or `max_turns` calls went by (a failed sample). A ProviderError fails the sample as in core `run`; a
    BudgetExceeded propagates. Each span goes to `trace` when it ends, the trial span last."""
    from .tools import TOOLS  # tools.py imports this module
    if max_turns < 1:
        raise ValueError(f"max_turns must be at least 1, got {max_turns}")
    item = item or item_for(ctx)
    sink = trace if trace is not None else ListTrace()
    trial_id, started = new_id("span"), datetime.now(UTC)
    first = (Turn(role="system", content=system_prompt(prompt_version)), Turn(role="user", content=tools_prompt(ctx)))
    turns = list(first)
    spans: list[ModelSpan | ToolSpan] = []
    text, error = "", None
    for _ in range(max_turns):
        span = _model_span(provider, ModelRequest(settings=call_settings(model), turns=tuple(turns), tools=TOOLS),
                           trial_id)
        sink.write(span)
        spans.append(span)
        if span.error is not None:
            error = span.error
            break
        text = span.text
        if not span.tool_calls:
            break
        turns.append(Turn(role="assistant", content=span.text, tool_calls=span.tool_calls))
        for call in span.tool_calls:
            tool_span, content = _tool_span(ctx, call, trial_id)
            sink.write(tool_span)
            spans.append(tool_span)
            turns.append(Turn(role="tool", content=content, tool_call_id=call.id))
    else:
        error = CallError(code="max_tool_turns", message=f"no final reply after {max_turns} model calls",
                          retryable=False)
    parsed = parse_json_text(text) if error is None else None
    completed = datetime.now(UTC)
    outcome = "failed" if error is not None else "succeeded"
    trial = TrialSpan(span_id=trial_id, turn=0, started_at=started, completed_at=completed, item_id=item.id,
                      repeat_index=0, outcome=outcome, error=error)
    sink.write(trial)
    return Sample(trace_id=new_id("trace"), run_id=run_id or new_id("run"), item_id=item.id,
                  item_version=item.version, cluster_id=item.cluster_id, repeat_index=0, input=first,
                  output_text=text, output_parsed=parsed.value if parsed else None,
                  parse_status=parsed.status if parsed else "not_parsed", outcome=outcome, error=error,
                  spans=(trial, *spans), recorded_at=completed)


def _model_span(provider, request: ModelRequest, parent_id: str) -> ModelSpan:
    """One loop call as a ModelSpan; a ProviderError is kept in the span's `error` the way core `run` records it."""
    started = datetime.now(UTC)
    try:
        result = provider.invoke(request)
    except ProviderError as exc:
        completed = datetime.now(UTC)
        call = ModelCall(identity=provider.identity, target=None, settings=request.settings,
                         resolved_model=request.settings.model,
                         usage=TokenUsage(input_tokens=None, output_tokens=None, total_tokens=None), cost_usd=None,
                         cost_status="unavailable",
                         latency_ms=max(0, int((completed - started).total_seconds() * 1000)))
        return ModelSpan(span_id=new_id("span"), parent_id=parent_id, turn=0, started_at=started,
                         completed_at=completed, call=call, request_sha256=request_sha256(request),
                         last_turn=request.turns[-1], text="", finish_reason="error",
                         error=CallError(code=exc.code, message=str(exc), retryable=exc.retryable))
    return ModelSpan(span_id=new_id("span"), parent_id=parent_id, turn=0, started_at=started,
                     completed_at=datetime.now(UTC), call=ModelCall.of(request, result, provider.identity),
                     request_sha256=request_sha256(request), last_turn=request.turns[-1], text=result.text,
                     finish_reason=result.finish_reason, tool_calls=result.tool_calls)


def _tool_span(ctx: Context, call: ToolCall, parent_id: str) -> tuple[ToolSpan, str]:
    """Run one tool call; the span and the text sent back. A crash in the tool is recorded, not raised (ToolSpan)."""
    from .tools import run_tool
    started = datetime.now(UTC)
    error = None
    try:
        content = run_tool(ctx, call.name, call.arguments)
    except Exception as exc:  # noqa: BLE001 - core's ToolSpan contract: the loop records a tool crash and goes on
        error = CallError(code="tool_exception", message=f"{type(exc).__name__}: {exc}", retryable=False)
        content = json.dumps({"error": f"{call.name} failed inside the tool ({type(exc).__name__})"})
    completed = datetime.now(UTC)
    span = ToolSpan(span_id=new_id("span"), parent_id=parent_id, turn=0, started_at=started, completed_at=completed,
                    call=call, result=json.loads(content), error=error,
                    latency_ms=max(0, int((completed - started).total_seconds() * 1000)))
    return span, content


def analyze(conn, ctx: Context, provider, *, model: str, max_usd: float, prices: dict, data_dir,
            prompt_version: str = DEFAULT_PROMPT, arm: str = "main", terms_class: str | None = None,
            drop: tuple[str, ...] = ()) -> Result:
    """One paid analysis. `drop` is `("headlines",)` or empty: this path only withholds the headlines (it never
    reads the news store, so the prompt is the masked one the context ablation measured); the other sections are
    dropped by `tr exp run`'s arms."""
    if drop and (drop != ("headlines",) or not shows_headlines(prompt_version)):
        raise ValueError(f"drop {list(drop)} on {prompt_version}: only [\"headlines\"], on a prompt that shows them")
    if not drop:
        ctx = with_headlines(ctx, data_dir, prompt_version)
    item = item_for(ctx)
    run = run_eval(Dataset.of("analyze", [item]), provider, [ClaimsValid()], settings=call_settings(model),
                   budget=CallBudget(max_usd=max_usd, prices=prices), system=system_prompt(prompt_version),
                   trace_dir=data_dir / "traces", tag=prompt_version)
    run_path = save(run, data_dir)
    sample = run.samples[0]
    if sample.outcome != "succeeded":
        raise SystemExit(f"model call failed: {sample.error.code if sample.error else '?'} (run {run_path})")
    analysis, rejected = store(conn, ctx, sample, run.record.run_id, model=model, prompt_version=prompt_version,
                               route=provider.route_for(item.prompt) if hasattr(provider, "route_for") else "unknown",
                               arm=arm, terms_class=terms_class, drop=drop)
    return Result(analysis, rejected, run.record.spent_usd, str(run_path), str(run.record.trace_path))
