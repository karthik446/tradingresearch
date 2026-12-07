"""`tr analyze`: one checked Analysis for a ticker-day (SPIKE §7, paid call), or one per session over the last N
with `--days N`; `--arm teacher` pins a DeepInfra teacher (SPIKE §9.4)."""

from __future__ import annotations

from .. import analyze as an, journal, providers, redact, sessions, teacher as tc
from ..providers import errors
from .common import bars_client, context_for, edgar_client, session_arg, source_token


def cmd_analyze(args, cfg) -> None:
    count = getattr(args, "days", 1)  # 1 when a caller builds the args without --days
    if count < 1:
        raise SystemExit(f"--days must be 1 or more, not {count}")
    teacher = tc.from_args(args.arm, args.teacher, args.model, an.DEFAULT_MODEL)
    model = teacher.model if teacher else args.model
    role = "teacher" if teacher else "champion"
    providers.check_models(cfg, role, [model])
    provider = providers.make_provider(cfg, role, routing=teacher.routing if teacher else None)
    prompt = args.prompt or (tc.PROMPT if teacher else an.DEFAULT_PROMPT)
    drop = tc.DROP if teacher and not args.prompt else ()  # the teacher default is analyze-3 without headlines

    def one(conn, ctx) -> an.Result:
        return an.analyze(conn, ctx, provider, model=model, max_usd=args.max_usd,
                          prices=providers.prices(cfg, role, [model]),
                          data_dir=cfg.data_dir, prompt_version=prompt, arm=args.arm, drop=drop,
                          terms_class=teacher.terms_class if teacher else None)

    if count > 1:
        try:
            analyze_days(args, cfg, count, one)
        finally:
            provider.close()
        return
    conn, ctx = context_for(args, cfg)
    try:
        result = one(conn, ctx)
    finally:
        provider.close()
    show(result, cfg)


def analyze_days(args, cfg, count: int, one) -> None:
    """The last `count` sessions ending at --session, oldest first: the daily bars of the whole span (with the history
    the oldest day needs) fetched and stored once, then each day computed from the bars up to it and analyzed in its
    own paid call and run file. A failed day is one line and the next day runs; a refused key stops the loop."""
    end = session_arg(args.session)
    try:
        days = sessions.recent(count, end)
        start = sessions.recent(an.LOOKBACK, days[0])[0]
    except ValueError:  # the span or its history starts before the exchange calendar's first session
        raise SystemExit(f"--days {count} reaches before the first calendar session") from None
    conn = journal.connect(cfg.db_path)
    done: list[an.Result] = []
    failed = 0
    with bars_client(cfg) as http:
        edgar = edgar_client(cfg)
        an.fetch_daily(conn, http, args.ticker, start, days[-1], cfg.feed)
        for i, day in enumerate(days, 1):
            print(f"day {i}/{count} {day}")
            try:
                result = one(conn, an.context_at(conn, http, edgar, args.ticker, day, cfg.data_dir, cfg.feed))
            except (Exception, SystemExit) as error:
                failed += 1
                print(f"failed {day}: {reason(error)}")
                if errors.refused():  # every later call would be refused too; `tr` ends on the key's line
                    break
                continue
            show(result, cfg)
            done.append(result)
    kept = sum(len(r.analysis.claims) for r in done)
    rejected = sum(len(r.rejected) for r in done)
    spent = sum(r.spent_usd for r in done)
    print(f"{len(done)} analyses, {kept} claims kept, {rejected} rejected, recorded spend ${spent:.4f}"
          + (f", {failed} failed" if failed else ""))
    if failed:
        raise SystemExit(1)


def reason(error: BaseException) -> str:
    """A failed day's cause as one line: the message `tr` would have ended on."""
    text = str(error.code if isinstance(error, SystemExit) else error) or type(error).__name__
    return redact.scrub(text.splitlines()[0])


def show(result: an.Result, cfg) -> None:
    a = result.analysis
    print(f"analysis {a.analysis_id}  {a.ticker} {a.session}  arm={a.arm}  prompt={a.prompt_version}  model={a.model}  "
          f"route={a.provider_route}  terms={a.terms_class}{source_token(cfg)}")
    print(f"context_tokens={a.context_tokens}  input_hash={a.input_hash[:19]}…  spent=${result.spent_usd:.4f}")
    print(f"run={result.run_path}")
    for c in a.claims:
        shown = c.text.replace("{value}", an.plain(c.value)) if c.value is not None else c.text
        refs = ",".join(c.source_ids or c.derived_from)
        print(f"  [{c.tag:<9}] {shown}  <- {refs}")
    print(f"valid {len(a.claims)}, rejected {len(result.rejected)}")
    for r in result.rejected:
        print(f"  REJECTED {r.claim}: {r.reason}: {r.detail}")


def register(sub) -> None:
    p = sub.add_parser("analyze", help="write a checked Analysis for one ticker-day (paid call)")
    p.add_argument("ticker")
    p.add_argument("--session", help="the session to analyze, or with --days the last session of the span (default: "
                                     "the last completed NYSE session)")
    p.add_argument("--days", type=int, default=1,
                   help="how many sessions to analyze: the last N ending at --session, oldest first, one paid call "
                        "each (default 1)")
    p.add_argument("--prompt", help=f"prompt version: prompts/<version>.txt (default {an.DEFAULT_PROMPT}; "
                                    f"the teacher arm: {tc.PROMPT} with the headlines withheld)")
    p.add_argument("--model", default=an.DEFAULT_MODEL)
    p.add_argument("--arm", choices=("main", "teacher"), default="main")
    p.add_argument("--teacher", choices=tuple(tc.TEACHERS), metavar="MODEL",
                   help="the teacher arm's model, pinned to its DeepInfra endpoint: " + ", ".join(tc.TEACHERS))
    p.add_argument("--max-usd", type=float, default=0.25,
                   help="cost cap in USD for each model call; with --days each session's call has its own cap "
                        "(default 0.25)")
    p.set_defaults(func=cmd_analyze)
