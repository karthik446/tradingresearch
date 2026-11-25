"""The made-up FAKEA analyze-3 context, the three passages retrieved for it, its one recorded reply, and the $0 replay of
a retrieval arm the week-6 checks and observe run.

data/ holds copies of tests/fixtures/week6/: fakea.context.json (week 5's rows and headlines), retrieved.json (the
three BM25 passages, k 3, the recorded call was sent: the Gizmo recall 8-K, the statement of operations of the
exhibit 99.1 and the 10-Q's MD&A), analyze3.request.json and analyze3.reply.json (one real exchange: claude-sonnet-5.5,
prompt analyze-3 with the passages before its closing line, 2026-11-17 UTC, $0.028106) and models.json (the /models
price row recorded with it). The reply's 12 claims all pass claims_valid; none cites a passage.

`replaying` is the real OpenRouter adapter whose httpx transport answers every request with that reply, up to
STOP_AFTER requests; past the cap it answers HTTP 400, so a config that sends more than it should ends instead of
hanging. `replay` runs one arm of a config through it on the FAKEA item, the recorded passages put before the
prompt's closing line as a retrieval arm does (masking.Augmented), with no index and no embedder: the three recorded
passages stand in for what the arm's knob would retrieve. Set TR_LAB_DATA to read the data from another folder.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from gigai_core import Dataset
from gigai_core.budget import Price
from gigai_core.sample import Sample

from tradingresearch import analyze as an, masking, news
from tradingresearch.openrouter import API, OpenRouter
from tradingresearch.records import IndicatorSnapshot, SourceRef
from tradingresearch.retrieval import store
from tradingresearch.retry import Policy

DATA = Path(os.environ.get("TR_LAB_DATA") or Path(__file__).resolve().parents[1] / "data")
CONFIG = Path("experiments") / "retrieval.toml"  # relative to the repo root, where `tr lab` runs
T0 = datetime(2026, 11, 17, tzinfo=UTC)
STOP_AFTER = 100  # one arm over the FAKEA item sends 1
EX991 = "0009999999-26-000101/fakea-ex991.htm#1"  # retrieved: the statement of operations table
RECALL = "0009999999-26-000103/fakea-8k_20261106.htm#0"  # retrieved: the Gizmo recall 8-K
TENQ = "0009999999-26-000102/fakea-20260930.htm#0"  # retrieved: the 10-Q MD&A (cash $2,980 million)
UNSEEN = "0009999999-26-000101/fakea-8k_20261029.htm#0"  # in the index, not retrieved


def load(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text())


def context() -> an.Context:
    """The FAKEA context, headlines included, that the recorded call was asked about."""
    raw = load("fakea.context")
    return an.Context(raw["ticker"], date.fromisoformat(raw["session"]),
                      IndicatorSnapshot.model_validate_json(json.dumps(raw["snapshot"])),
                      [SourceRef.model_validate_json(json.dumps(s)) for s in raw["sources"]],
                      [an.Row(**r) for r in raw["rows"]],
                      tuple(news.Headline.model_validate_json(json.dumps(h)) for h in raw["headlines"]))


def retrieved() -> store.Retrieved:
    """The three passages the recorded call was sent."""
    raw = load("retrieved")
    return store.Retrieved(raw["ticker"], date.fromisoformat(raw["as_of"]), raw["mode"], raw["k"], raw["index_digest"],
                           raw["query"], raw["query_template"], tuple(store.Passage(**p) for p in raw["passages"]),
                           raw["masked_docs"])


def passages() -> dict[str, str]:
    """Chunk id -> text of the three recorded passages."""
    return {p.chunk_id: p.text for p in retrieved().passages}


def bare_expected() -> dict:
    """What a grader is handed in an arm without retrieval: {"values": ..., "names": ...}, no passages."""
    return an.item_for(context()).expected


def expected() -> dict:
    """The retrieval arm's grading view of the FAKEA item: the passages' chunk ids citable, their texts under
    `passages` (experiment.with_passages)."""
    from tradingresearch import experiment

    return experiment.with_passages(bare_expected(), retrieved())


def recorded() -> dict:
    """The recorded reply, parsed: {"claims": [...]}; 12 claims, none citing a passage."""
    return json.loads(load("analyze3.reply")["choices"][0]["message"]["content"])


def cites(cid: str, *chunks: str, value: float | None = None, text: str | None = None) -> dict:
    """A fact citing passages by chunk id; no digit in its text, so only the citation and the value are checked."""
    text = text or ("The filing reports {value}." if value is not None else "FakeA recalled Gizmos.")
    return dict(id=cid, tag="fact", text=text, value=value, unit="USD" if value is not None else None,
                source_ids=list(chunks), derived_from=[], steps=None)


def describe(claims) -> str:
    """Each claim as `id: value <- the ids it cites`, for a failure message; a parsed reply or its claims list."""
    if isinstance(claims, dict) and isinstance(claims.get("claims"), list):
        claims = claims["claims"]
    if not isinstance(claims, list) or not all(isinstance(c, dict) for c in claims):
        return repr(claims)
    return "; ".join(f"{c.get('id')}: {c.get('value')} <- {c.get('source_ids')}" for c in claims) or "no claims"


def sample_of(parsed, parse_status: str = "ok") -> Sample:
    """A succeeded sample holding `parsed` as the reply."""
    return Sample(trace_id="trace_lab", run_id="run_lab", item_id="FAKEA:2026-11-13", item_version="1",
                  cluster_id="FAKEA", repeat_index=0, input=(), output_text=json.dumps(parsed),
                  output_parsed=parsed, parse_status=parse_status, outcome="succeeded", error=None, spans=(),
                  recorded_at=T0)


def prices(models) -> dict[str, Price]:
    """The /models price row recorded with the exchange, for each model named."""
    [row] = load("models")["data"]
    return {model: Price(model=model, prompt_usd_per_token=float(row["pricing"]["prompt"]),
                         completion_usd_per_token=float(row["pricing"]["completion"]), fetched_at=T0,
                         source=f"{API}/models") for model in models}


def replaying(sent: list[dict]) -> OpenRouter:
    """The real adapter; its transport answers each request with the recorded reply, HTTP 400 past STOP_AFTER."""
    reply = load("analyze3.reply")

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        if len(sent) > STOP_AFTER:
            return httpx.Response(400, json={"error": {"message": f"the lab replay stops after {STOP_AFTER} requests"}})
        return httpx.Response(200, json=reply)

    provider = OpenRouter("not-a-real-key", policy=Policy(sleep=lambda s: None))
    provider._http = httpx.Client(base_url=API, transport=httpx.MockTransport(handler))
    return provider


def replay(config, arm, folder: Path, sent: list[dict], graders: list[str] | None = None):
    """Run one arm (an experiment.Arm of `config`) at $0 on the FAKEA item: the recorded passages go before the
    prompt's closing line when the arm has a retrieval knob, and the graders (the config's by default) see the
    retrieval arm's grading view. Returns the gigai-core Run. experiment (and so evals) is imported here, not when
    this module loads."""
    from tradingresearch import evals, experiment

    ctx, want = context(), retrieved()
    item = an.item_for(ctx)
    augmented = masking.augment(item.prompt, want if arm.retrieval else None)
    provider = masking.Augmented(replaying(sent), {item.prompt: augmented})
    view = expected() if arm.retrieval else bare_expected()
    names = list(config.graders) if graders is None else graders
    return experiment.run_masked(config, arm, Dataset.of(config.name, [item]), provider, evals.graders(names),
                                 prices({arm.model}), folder, {item.id: view})


def user_turn(body: dict) -> str:
    return next(m["content"] for m in body["messages"] if m["role"] == "user")


def system_turn(body: dict) -> str:
    return next(m["content"] for m in body["messages"] if m["role"] == "system")
