"""`tr show`: one saved analysis, printed readably from the journal and its run file (free, read-only)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from gigai_core import open_run

from .. import analyze as an, journal, masking
from ..records import Analysis, Claim
from ..retrieval import store as retrieval_store
from .check import hidden_ids, source_table

FIXED = ("close", "sma_200", "rsi_14", "atr_14")  # the snapshot line when no cited row names an indicator


@dataclass(frozen=True)
class FromRun:
    """What the run file adds to the stored analysis: the SOURCES table, the rows a drop arm hid, the model's own claim
    ids (stored claim_id -> c7), or why the run file could not be read."""

    table: dict[str, tuple[str, str, str]] = field(default_factory=dict)
    hidden: frozenset[str] = frozenset()
    raw_ids: dict[str, str] = field(default_factory=dict)
    missing: str | None = None


def shown_text(claim: Claim) -> str:
    """The text with its first `{value}` filled in (any other placeholder stays literal), plus the unit unless the text
    writes the unit (or `$`) right before the placeholder or the unit right after it."""
    before, placeholder, after = claim.text.partition("{value}")
    if claim.value is None or not placeholder:
        return claim.text
    unit = claim.unit or ""
    written = not unit or before.rstrip().endswith((unit, "$")) or after.lstrip().startswith(unit)
    value = an.plain(claim.value) if written else f"{an.plain(claim.value)} {unit}"
    return f"{before}{value}{after}"


def snapshot_line(a: Analysis, table: dict[str, tuple[str, str, str]]) -> str:
    """Regime plus the snapshot values the claims cite (a SOURCES row's name is its snapshot.values key), or a fixed
    short list when no cited row names one (or the table is unreadable)."""
    cited = {table[sid][0] for c in a.claims for sid in c.source_ids if sid in table}
    names = [name for name in a.snapshot.values if name in cited]
    label = "snapshot:"
    if not names:
        names, label = [name for name in FIXED if name in a.snapshot.values], "snapshot (fixed list):"
    values = "  ".join(f"{name}={an.plain(a.snapshot.values[name])} {an.unit_of(name)}" for name in names)
    return f"{label} regime={a.snapshot.regime}  {values}".rstrip()


def raw_ids(a: Analysis, parsed: object) -> dict[str, str]:
    """stored claim_id -> the model's own id, matching the stored claims to the reply's claims as an ordered
    subsequence on (text, tag): the validator keeps the claims it accepts in reply order. Empty when they do not match
    (re-validating would not do: the validator has changed since some analyses were stored)."""
    replied = parsed.get("claims") if isinstance(parsed, dict) else None
    if not isinstance(replied, list):
        return {}
    rest = iter(replied)
    found = {}
    for c in a.claims:
        for raw in rest:
            if isinstance(raw, dict) and raw.get("text") == c.text and raw.get("tag") == c.tag:
                found[c.claim_id] = str(raw.get("id"))
                break
        else:
            return {}
    return found


def from_run(cfg, a: Analysis) -> FromRun:
    path = cfg.data_dir / "runs" / f"{a.run_id}.jsonl"
    if not path.exists():
        return FromRun(missing=f"run file not found: {path} (sources shown as raw ids)")
    run = open_run(path)
    sample = next((s for s in run.samples if s.trace_id == a.sample_trace_id), None)
    if sample is None:
        return FromRun(missing=f"trace {a.sample_trace_id} not in {path} (sources shown as raw ids)")
    table = source_table(run.items[sample.item_id].prompt)
    return FromRun(table, hidden_ids(table, sample), raw_ids(a, sample.output_parsed))


def cmd_show(args, cfg) -> None:
    """Header, snapshot line, every kept claim with the source values it cites, and the counts. No model call."""
    if not cfg.db_path.exists():
        raise SystemExit(f"no analysis {args.analysis_id} in {cfg.db_path}")
    conn = journal.connect(cfg.db_path)
    try:
        a = journal.get(conn, Analysis, args.analysis_id)
    except KeyError:
        raise SystemExit(f"no analysis {args.analysis_id} in {cfg.db_path}") from None
    run = from_run(cfg, a)
    passages = {chunk_id for row in retrieval_store.rows(conn, a.analysis_id) for chunk_id, _, _ in row["chunks"]}

    def named(claim_id: str) -> str:
        return f"{claim_id} ({run.raw_ids[claim_id]})" if claim_id in run.raw_ids else claim_id

    print(f"analysis {a.analysis_id}  {a.ticker} {a.session}  created_at={a.created_at.isoformat()}")
    print(f"arm={a.arm}  prompt={a.prompt_version}  model={a.model}  route={a.provider_route}  terms={a.terms_class}")
    print(f"run={a.run_id}  trace={a.sample_trace_id}  context_tokens={a.context_tokens}")
    print(snapshot_line(a, run.table))
    if run.missing:
        print(run.missing)
    if run.hidden:  # the line `tr check` prints for a drop arm's analysis
        sections = sorted({masking.section_of(run.table[sid][0]) for sid in run.hidden})
        print(f"drop arm: {len(run.hidden)} SOURCES rows not shown to the model ({', '.join(sections)})")
    for c in a.claims:
        print(f"{named(c.claim_id)} [{c.tag:<9}] {shown_text(c)}")
        for sid in c.source_ids:
            if sid in passages:
                print(f"    src:  {sid} passage")
            elif run.table:
                name, shown, unit = run.table.get(sid, ("NOT IN TABLE", "-", ""))
                print(f"    src:  {sid} {name} = {shown} {unit}".rstrip())
            else:
                print(f"    src:  {sid}")
        if c.derived_from:
            print(f"    from: {', '.join(named(d) for d in c.derived_from)}")
        if c.steps:
            print(f"    steps: {c.steps}")
    tags = Counter(c.tag for c in a.claims)
    print(f"{len(a.claims)} claims: facts {tags['fact']}, inferences {tags['inference']}, opinions {tags['opinion']}")


def register(sub) -> None:
    p = sub.add_parser("show", help="one saved analysis: header, snapshot, claims and their sources (no model call)")
    p.add_argument("analysis_id")
    p.set_defaults(func=cmd_show)
