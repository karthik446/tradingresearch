"""The `tr` command. Week 1: sessions, bars, facts, snapshot, analyze, check, exp run."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

from gigai_core import open_run
from gigai_core.comparison import ComparisonRefused

from . import alpaca, analyze as an, anthropic, experiment, journal, openrouter, sessions, yahoo
from .config import KeyRejected, alpaca_keys, model_key, require, scrub, settings
from .edgar import Edgar, latest_frames
from .records import Analysis


def session_arg(text: str | None) -> date:
    day = date.fromisoformat(text) if text else sessions.last_completed(datetime.now(UTC))
    if not sessions.is_session(day):
        raise SystemExit(f"{day} is not an NYSE session")
    return day


def edgar_client(cfg) -> Edgar:
    return Edgar(require(cfg.sec_user_agent, "TR_SEC_USER_AGENT"), cfg.data_dir / "edgar")


def bars_client(cfg):
    """The HTTP client for cfg.bars_source: Yahoo needs no key, Alpaca both of its keys."""
    return yahoo.client() if cfg.bars_source == "yahoo" else alpaca.client(*alpaca_keys(cfg))


def source_note(cfg) -> str:
    """The header-line token that says Yahoo served the bars; Alpaca output keeps its existing lines."""
    return "  source yahoo" if cfg.bars_source == "yahoo" else ""


def make_provider(cfg, models: list[str]):
    """The model adapter for `cfg.provider`, built with that provider's key only. A missing key, or a model the
    provider cannot serve, exits here: before any data fetch or call."""
    key = model_key(cfg)
    if cfg.provider == "anthropic":
        try:
            for model in models:
                anthropic.wire_model(model, openrouter_key_set=bool(cfg.openrouter_key))
        except anthropic.WrongProvider as error:
            raise SystemExit(str(error)) from error
        return anthropic.Anthropic(key)
    return openrouter.OpenRouter(key)


def prices_for(cfg, models: list[str]) -> dict:
    """Per-token prices from the chosen provider: OpenRouter's public model list, or Anthropic's table."""
    return (anthropic.prices if cfg.provider == "anthropic" else openrouter.prices)(models)


def cmd_sessions(args, cfg) -> None:
    end = session_arg(args.session)
    for day in sessions.recent(args.count, end):
        o, c = sessions.open_close(day)
        print(day, o.strftime("%H:%MZ"), c.strftime("%H:%MZ"))


def cmd_bars(args, cfg) -> None:
    end = session_arg(args.session)
    start = sessions.recent(args.sessions, end)[0]
    conn = journal.connect(cfg.db_path)
    with bars_client(cfg) as http:
        frame = an.bars_api(cfg.bars_source).daily_bars(http, args.tickers, start, end, feed=cfg.feed)
    for ticker in args.tickers:
        rows = frame[frame["ticker"] == ticker]
        alpaca.store_daily(conn, rows, feed=cfg.feed, adjustment="split")
        print(f"{ticker}: {len(rows)} daily bars {start}..{end} feed={cfg.feed}{source_note(cfg)}")
    print(frame.groupby("ticker").tail(2).to_string(index=False))


def cmd_facts(args, cfg) -> None:
    edgar = edgar_client(cfg)
    facts = edgar.company_facts(args.ticker)
    print(f"{args.ticker} cik={edgar.cik(args.ticker)} {facts['entityName']}")
    for row in latest_frames(facts, args.concept, args.kind, args.count, args.unit):
        print(f"{row['frame']:<10} {row['val']:>16,} {row['start'] if 'start' in row else '':>10} {row['end']} "
              f"fy={row['fy']} fp={row['fp']} {row['form']} filed={row['filed']}")


def context_for(args, cfg):
    day = session_arg(args.session)
    conn = journal.connect(cfg.db_path)
    with bars_client(cfg) as http:
        ctx = an.gather(conn, http, edgar_client(cfg), args.ticker, day, cfg.data_dir, cfg.feed, cfg.bars_source)
    return conn, ctx


def cmd_snapshot(args, cfg) -> None:
    _, ctx = context_for(args, cfg)
    if source_note(cfg):  # stderr, so the JSON on stdout still pipes
        print(f"{ctx.ticker} {ctx.session}{source_note(cfg)}", file=sys.stderr)
    if args.prompt:
        print(an.render(ctx))
        print(f"\ncontext_tokens={an.context_tokens(an.system_prompt(an.DEFAULT_PROMPT), an.render(ctx))}")
        return
    print(json.dumps(ctx.snapshot.model_dump(mode="json"), indent=1))


def cmd_analyze(args, cfg) -> None:
    if args.days < 1:
        raise SystemExit(f"--days must be 1 or more, not {args.days}")
    provider = make_provider(cfg, [args.model])
    if args.days > 1:
        return analyze_days(args, cfg, provider)
    conn, ctx = context_for(args, cfg)
    try:
        result = an.analyze(conn, ctx, provider, model=args.model, max_usd=args.max_usd,
                            prices=prices_for(cfg, [args.model]), data_dir=cfg.data_dir, prompt_version=args.prompt)
    except SystemExit:
        if provider.rejected:  # the run file keeps the failed call; the one line says which key was refused
            raise provider.rejected from None
        raise
    finally:
        provider.close()
    print_analysis(result, cfg)


def analyze_days(args, cfg, provider) -> None:
    """The last args.days sessions ending at --session, oldest first: the daily bars fetched once for the span, then
    one analysis (one paid call, one run file) per day. A failed day is one line and the next day runs; a refused
    key stops the loop. Exit 1 when any day failed."""
    try:
        end = session_arg(args.session)
        try:  # the oldest day's history has to start inside the exchange calendar
            sessions.recent(args.days + an.LOOKBACK - 1, end)
        except ValueError:
            raise SystemExit(f"--days {args.days} reaches before the first calendar session") from None
        days = sessions.recent(args.days, end)
        conn = journal.connect(cfg.db_path)
        prices = prices_for(cfg, [args.model])
        done, failed = [], 0
        with bars_client(cfg) as http:
            edgar = edgar_client(cfg)
            an.fetch_daily(conn, http, args.ticker, days[0], days[-1], cfg.feed, cfg.bars_source)
            for i, day in enumerate(days, 1):
                print(f"day {i}/{len(days)} {day}")
                try:
                    ctx = an.context_on(conn, http, edgar, args.ticker, day, cfg.data_dir, cfg.feed, cfg.bars_source)
                    result = an.analyze(conn, ctx, provider, model=args.model, max_usd=args.max_usd, prices=prices,
                                        data_dir=cfg.data_dir, prompt_version=args.prompt)
                except (Exception, SystemExit) as error:
                    failed += 1
                    print(f"failed {day}: {reason(error, cfg)}")
                    if provider.rejected:  # more calls would be refused too: stop; `tr` ends on the key's line
                        break
                    continue
                print_analysis(result, cfg)
                done.append(result)
    finally:
        provider.close()
    print(f"{len(done)} analyses, {sum(len(r.analysis.claims) for r in done)} claims kept, "
          f"{sum(len(r.rejected) for r in done)} rejected, recorded spend ${sum(r.spent_usd for r in done):.4f}"
          + (f", {failed} failed" if failed else ""))
    if provider.rejected:
        raise provider.rejected
    if failed:
        raise SystemExit(1)


def reason(error: BaseException, cfg) -> str:
    """A failed day's cause as one line, the message `tr` would have ended on, with any key masked."""
    text = str(error.code if isinstance(error, SystemExit) else error) or type(error).__name__
    return scrub(text.splitlines()[0], cfg)


def print_analysis(result, cfg) -> None:
    a = result.analysis
    print(f"analysis {a.analysis_id}  {a.ticker} {a.session}  prompt={a.prompt_version}  model={a.model}  "
          f"route={a.provider_route}{source_note(cfg)}")
    print(f"context_tokens={a.context_tokens}  input_hash={a.input_hash[:19]}…  spent=${result.spent_usd:.4f}")
    print(f"run={result.run_path}")
    for c in a.claims:
        shown = c.text.replace("{value}", an.plain(c.value)) if c.value is not None else c.text
        refs = ",".join(c.source_ids or c.derived_from)
        print(f"  [{c.tag:<9}] {shown}  <- {refs}")
    print(f"valid {len(a.claims)}, rejected {len(result.rejected)}")
    for r in result.rejected:
        print(f"  REJECTED {r.claim}: {r.reason}: {r.detail}")


def source_table(prompt: str) -> dict[str, tuple[str, str, str]]:
    """source_id -> (name, value as shown, unit), read back from the SOURCES table in the stored prompt."""
    rows = {}
    for line in prompt.splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) >= 4 and cells[0].startswith("src_"):
            rows[cells[0]] = (cells[1], cells[2], cells[3])
    return rows


def cmd_check(args, cfg) -> None:
    """Every claim the model wrote, kept or rejected, beside the source values it cites, then the grader scores the
    run file stores for that reply (read back, never re-graded)."""
    conn = journal.connect(cfg.db_path)
    a = journal.get(conn, Analysis, args.analysis_id)
    header = (f"{a.analysis_id}  {a.ticker} {a.session}  prompt={a.prompt_version}  run={a.run_id}  "
              f"trace={a.sample_trace_id}")
    run_path = cfg.data_dir / "runs" / f"{a.run_id}.jsonl"
    if not run_path.exists():
        print(header)
        print(f"run file {a.run_id} not found, no claims or score to show")
        return
    run = open_run(run_path)
    sample = next(s for s in run.samples if s.trace_id == a.sample_trace_id)
    item = run.items[sample.item_id]
    table = source_table(item.prompt)
    _, rejected = an.validate_claims(sample.output_parsed, item.expected["values"], "an_check")
    why = {r.claim: f"REJECTED {r.reason}: {r.detail}" for r in rejected}
    print(header)
    for raw in (sample.output_parsed or {}).get("claims", []):
        value = "" if raw.get("value") is None else f"  value={an.plain(raw['value'])} {raw.get('unit') or ''}"
        print(f"{raw.get('id')} [{raw.get('tag')}] {why.get(raw.get('id'), 'ok')}")
        print(f"    text: {raw.get('text')}{value}")
        for sid in raw.get("source_ids") or []:
            name, shown, unit = table.get(sid, ("NOT IN TABLE", "-", ""))
            print(f"    src:  {sid} {name} = {shown} {unit}".rstrip())
        if raw.get("derived_from"):
            print(f"    from: {', '.join(raw['derived_from'])} ({raw.get('steps')})")
    print(f"kept {len(a.claims)}, rejected {len(rejected)}")
    total = len((sample.output_parsed or {}).get("claims", []))
    scores = [s for s in run.scores if s.trace_id == a.sample_trace_id]
    for s in scores:
        print(score_line(s, total))
    if not scores:
        print("score  none stored for this analysis")


def score_line(s, total: int) -> str:
    """One stored ScoreRecord as one line; `total` is the number of claims in the stored reply. Only the claims_valid
    code grader's value is a share of those claims and its explanation a list of reasons, so only it gets a
    (kept/total) fraction and a first reason."""
    claims_valid = s.grader_id == an.ClaimsValid.id and s.kind == "code"
    value = f"{s.value:.3f}"
    kept = round(s.value * total)
    if claims_valid and total and abs(kept / total - s.value) <= 1e-9:
        value += f" ({kept}/{total})"
    parts = ["score", f"{s.grader_id} v{s.grader_version}", f"kind={s.kind}", value]
    if s.explanation:
        parts.append(f"first reason: {s.explanation.split(',')[0].strip()}" if claims_valid
                     else f"explanation: {s.explanation}")
    parts.append(f"judge: model={s.judge_model} spans={','.join(s.judge_span_ids)}" if s.kind == "model"
                 else f"judge: none ({s.kind} grader)")
    return "  ".join(parts)


def cmd_exp_run(args, cfg) -> None:
    config = experiment.load(Path(args.config))
    provider = make_provider(cfg, sorted({arm.model for arm in config.arms}))
    conn = journal.connect(cfg.db_path)
    with bars_client(cfg) as http:
        edgar = edgar_client(cfg)
        contexts = [an.gather(conn, http, edgar, t, s, cfg.data_dir, cfg.feed, cfg.bars_source)
                    for s in config.sessions for t in config.tickers]
    print(f"experiment {config.name}: {len(contexts)} ticker-days x {len(config.arms)} arm(s), "
          f"graders {', '.join(config.graders)}, cap ${config.max_usd_per_arm:.2f}/arm")
    try:
        results = experiment.run_arms(conn, config, contexts, provider,
                                      prices_for(cfg, sorted({arm.model for arm in config.arms})), cfg.data_dir)
    finally:
        provider.close()
    if provider.rejected:  # every arm's run file is written, with the failed calls; no comparison of failures
        raise provider.rejected
    for r in results:
        failed = sum(1 for s in r.run.samples if s.outcome != "succeeded")
        scores = "  ".join(f"{g}={m:.3f} (n={n})" for g, (m, n) in experiment.means(r.run).items())
        print(f"arm {r.arm.name:<10} prompt={r.arm.prompt} run={r.run.record.run_id} "
              f"spent=${r.run.record.spent_usd:.4f} failed={failed} analyses={r.analyses}")
        print(f"    {scores}")
    baseline = results[0]
    for r in results[1:]:
        try:
            comparison = experiment.compare(baseline.run, r.run, config.graders)
        except ComparisonRefused as exc:
            print(f"compare {baseline.arm.name} -> {r.arm.name} refused: {exc}")
            continue
        print(f"compare {baseline.arm.name} -> {r.arm.name}: {comparison.items} items, {comparison.clusters} clusters")
        for m in comparison.metrics:
            ci = f"[{m.ci.lower:+.3f}, {m.ci.upper:+.3f}] ({m.ci.level:.0%})" if m.ci else "none"
            mde = "-" if m.minimum_detectable is None else f"{m.minimum_detectable:.3f}"
            print(f"    {m.metric:<18} {m.mean_a:.3f} -> {m.mean_b:.3f}  diff {m.difference:+.3f}  CI {ci}  "
                  f"{m.test} p={m.p:.3g}  mde={mde}")


def cmd_usage(args, cfg) -> None:
    key = model_key(cfg)  # the chosen provider's key, the same rule as the model calls
    if cfg.provider == "openrouter":
        print(f"openrouter key usage ${openrouter.key_usage(key):.6f}")
        return
    print(recorded_spend(cfg.data_dir))
    print("Account balance and billed spend: console.anthropic.com (Anthropic has no balance or per-key spend "
          "endpoint for a normal API key; its usage and cost API needs an Admin key, "
          "https://platform.claude.com/docs/en/manage-claude/usage-cost-api).")


def recorded_spend(data_dir: Path) -> str:
    """Each call's derived cost from the run files' model_call spans; anthropic calls only."""
    paths = sorted((data_dir / "runs").glob("*.jsonl"))
    costs = [span.call.cost_usd for path in paths for sample in open_run(path).samples for span in sample.spans
             if span.kind == "model_call" and span.call.identity.provider == "anthropic"]
    known = [c for c in costs if c is not None]
    line = (f"anthropic spend recorded by tradingresearch (derived from token counts and the price table, not an "
            f"Anthropic balance): ${sum(known):.6f} over {len(costs)} call(s) in {len(paths)} run file(s) under "
            f"{data_dir / 'runs'}")
    missing = len(costs) - len(known)
    return line + (f"; {missing} call(s) have no recorded cost and are left out" if missing else "")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tr", description="tradingresearch: educational, not investment advice")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("sessions", help="NYSE sessions ending at a date")
    p.add_argument("--session")
    p.add_argument("--count", type=int, default=5)
    p.set_defaults(func=cmd_sessions)

    p = sub.add_parser("bars", help="fetch and store daily bars (Yahoo Finance, or Alpaca when both keys are set)")
    p.add_argument("tickers", nargs="+")
    p.add_argument("--session")
    p.add_argument("--sessions", type=int, default=300)
    p.set_defaults(func=cmd_bars)

    p = sub.add_parser("facts", help="framed EDGAR facts for one concept")
    p.add_argument("ticker")
    p.add_argument("--concept", default="RevenueFromContractWithCustomerExcludingAssessedTax")
    p.add_argument("--kind", choices=["year", "quarter", "instant"], default="quarter")
    p.add_argument("--unit", default="USD")
    p.add_argument("--count", type=int, default=4)
    p.set_defaults(func=cmd_facts)

    p = sub.add_parser("snapshot", help="indicators, levels and regime for one ticker-day")
    p.add_argument("ticker")
    p.add_argument("--session")
    p.add_argument("--prompt", action="store_true", help="print the analyze prompt instead")
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("analyze", help="write a checked Analysis for one ticker-day (paid call)")
    p.add_argument("ticker")
    p.add_argument("--session", help="the session to analyze, or with --days the last session of the span (default: "
                                     "the last completed NYSE session)")
    p.add_argument("--days", type=int, default=1, help="how many sessions to analyze: the last N ending at --session, "
                                                       "oldest first, one paid call each (default 1)")
    p.add_argument("--prompt", default=an.DEFAULT_PROMPT, help="prompt version: prompts/<version>.txt")
    p.add_argument("--model", default=an.DEFAULT_MODEL)
    p.add_argument("--max-usd", type=float, default=0.25, help="cost cap in USD for each model call; with --days each "
                                                              "session's call has its own cap (default 0.25)")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("check", help="every claim of an analysis beside the source values it cites")
    p.add_argument("analysis_id")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("exp", help="experiments as config")
    exp = p.add_subparsers(dest="exp_command", required=True)
    p = exp.add_parser("run", help="run every arm of a config on the same ticker-days, then compare (paid calls)")
    p.add_argument("config", help="an experiments/*.toml file")
    p.set_defaults(func=cmd_exp_run)

    p = sub.add_parser("usage", help="model-key spend so far for the chosen provider: the OpenRouter key's total, or "
                                     "for anthropic the spend recorded in the run files (log it before and after "
                                     "paid runs)")
    p.set_defaults(func=cmd_usage)

    args = parser.parse_args(argv)
    cfg = settings()
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        args.func(args, cfg)
    except KeyRejected as rejected:  # a 401/403 from any provider call or read: one line, exit 1
        raise SystemExit(str(rejected)) from None
    except yahoo.YahooError as error:  # 429, 5xx, no data, no connection, bad JSON: one line naming Yahoo, exit 1
        raise SystemExit(str(error)) from None
