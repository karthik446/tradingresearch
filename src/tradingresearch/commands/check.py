"""`tr check`: every claim of a stored analysis beside the source values it cites (SPIKE §7), then the score the run
file stores for it."""

from __future__ import annotations

from gigai_core import open_run
from gigai_core.score import ScoreRecord

from .. import analyze as an, journal, masking
from ..records import Analysis
from ..retrieval import store as retrieval_store


def source_table(prompt: str) -> dict[str, tuple[str, str, str]]:
    """source_id -> (name, value as shown, unit), read back from the SOURCES table in the stored prompt."""
    rows = {}
    for line in prompt.splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) >= 4 and cells[0].startswith("src_"):
            rows[cells[0]] = (cells[1], cells[2], cells[3])
    return rows


def hidden_ids(table: dict[str, tuple[str, str, str]], sample) -> frozenset[str]:
    """The rows the call never showed: in the item's table but not in the user turn actually sent (a drop arm's run
    keeps its masked request in Sample.input). A sent turn without a table (a tools arm) hides nothing."""
    sent = source_table(next((t.content for t in sample.input if t.role == "user"), "") or "")
    return frozenset(table) - frozenset(sent) if sent else frozenset()


def cmd_check(args, cfg) -> None:
    """Every claim the model wrote, kept or rejected, beside the source values it cites, then each score the run file
    stores for the sample (read back, never re-graded). A retrieval arm's analysis also has the chunks of its
    `retrieval` row citable (no number), as the store validated it."""
    conn = journal.connect(cfg.db_path)
    a = journal.get(conn, Analysis, args.analysis_id)
    header = (f"{a.analysis_id}  {a.ticker} {a.session}  prompt={a.prompt_version}  run={a.run_id}  "
              f"trace={a.sample_trace_id}")
    path = cfg.data_dir / "runs" / f"{a.run_id}.jsonl"
    if not path.exists():
        print(header)
        print(f"run file {a.run_id} not found, no claims or score to show")
        return
    run = open_run(path)
    sample = next(s for s in run.samples if s.trace_id == a.sample_trace_id)
    item = run.items[sample.item_id]
    table = source_table(item.prompt)
    hidden = hidden_ids(table, sample)
    passages = {chunk_id for row in retrieval_store.rows(conn, a.analysis_id) for chunk_id, _, _ in row["chunks"]}
    values = item.expected["values"] | dict.fromkeys(passages)
    _, rejected = an.validate_claims(sample.output_parsed, values, "an_check", hidden)
    why = {r.claim: f"REJECTED {r.reason}: {r.detail}" for r in rejected}
    print(header)
    if hidden:
        sections = sorted({masking.section_of(table[sid][0]) for sid in hidden})
        print(f"drop arm: {len(hidden)} SOURCES rows not shown to the model ({', '.join(sections)})")
    for raw in (sample.output_parsed or {}).get("claims", []):
        value = "" if raw.get("value") is None else f"  value={an.plain(raw['value'])} {raw.get('unit') or ''}"
        print(f"{raw.get('id')} [{raw.get('tag')}] {why.get(raw.get('id'), 'ok')}")
        print(f"    text: {raw.get('text')}{value}")
        for sid in raw.get("source_ids") or []:
            if sid in passages:
                print(f"    src:  {sid} passage")
                continue
            name, shown, unit = table.get(sid, ("NOT IN TABLE", "-", ""))
            dropped = "  (not shown to the model)" if sid in hidden else ""
            print(f"    src:  {sid} {name} = {shown} {unit}".rstrip() + dropped)
        if raw.get("derived_from"):
            print(f"    from: {', '.join(raw['derived_from'])} ({raw.get('steps')})")
    print(f"kept {len(a.claims)}, rejected {len(rejected)}")
    claims = len((sample.output_parsed or {}).get("claims", []))
    scores = [s for s in run.scores if s.trace_id == a.sample_trace_id]
    for score in scores:
        print(score_line(score, claims))
    if not scores:
        print("score  none stored for this analysis")


def score_line(score: ScoreRecord, claims: int) -> str:
    """One stored score: grader and version, kind, value (claims_valid: with kept/total when it is exactly that share
    of the reply's claims), the first rejection reason (claims_valid) or the explanation, and who judged it."""
    counts_claims = score.grader_id == an.ClaimsValid.id and score.kind == "code"
    value = f"{score.value:.3f}"
    kept = round(score.value * claims)
    if counts_claims and claims and abs(kept / claims - score.value) <= 1e-9:
        value += f" ({kept}/{claims})"
    parts = [f"score  {score.grader_id} v{score.grader_version}", f"kind={score.kind}", value]
    if score.explanation:
        parts.append(f"first reason: {score.explanation.split(',')[0].strip()}" if counts_claims
                     else f"explanation: {score.explanation}")
    parts.append({"code": "judge: none (code grader)", "human": "judge: none (human grader)"}.get(
        score.kind, f"judge: model={score.judge_model} spans={','.join(score.judge_span_ids)}"))
    return "  ".join(parts)


def register(sub) -> None:
    p = sub.add_parser("check", help="every claim of an analysis beside the source values it cites")
    p.add_argument("analysis_id")
    p.set_defaults(func=cmd_check)
