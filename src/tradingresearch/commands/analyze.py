"""`tr analyze`: one checked Analysis for a ticker-day (SPIKE §7, paid call); `--arm teacher` pins a DeepInfra
teacher (SPIKE §9.4)."""

from __future__ import annotations

from .. import analyze as an, providers, teacher as tc
from .common import context_for, source_token


def cmd_analyze(args, cfg) -> None:
    teacher = tc.from_args(args.arm, args.teacher, args.model, an.DEFAULT_MODEL)
    model = teacher.model if teacher else args.model
    role = "teacher" if teacher else "champion"
    providers.check_models(cfg, role, [model])
    provider = providers.make_provider(cfg, role, routing=teacher.routing if teacher else None)
    conn, ctx = context_for(args, cfg)
    prompt = args.prompt or (tc.PROMPT if teacher else an.DEFAULT_PROMPT)
    drop = tc.DROP if teacher and not args.prompt else ()  # the teacher default is analyze-3 without headlines
    try:
        result = an.analyze(conn, ctx, provider, model=model, max_usd=args.max_usd,
                            prices=providers.prices(cfg, role, [model]),
                            data_dir=cfg.data_dir, prompt_version=prompt, arm=args.arm, drop=drop,
                            terms_class=teacher.terms_class if teacher else None)
    finally:
        provider.close()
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
    p.add_argument("--session")
    p.add_argument("--prompt", help=f"prompt version: prompts/<version>.txt (default {an.DEFAULT_PROMPT}; "
                                    f"the teacher arm: {tc.PROMPT} with the headlines withheld)")
    p.add_argument("--model", default=an.DEFAULT_MODEL)
    p.add_argument("--arm", choices=("main", "teacher"), default="main")
    p.add_argument("--teacher", choices=tuple(tc.TEACHERS), metavar="MODEL",
                   help="the teacher arm's model, pinned to its DeepInfra endpoint: " + ", ".join(tc.TEACHERS))
    p.add_argument("--max-usd", type=float, default=0.25)
    p.set_defaults(func=cmd_analyze)
