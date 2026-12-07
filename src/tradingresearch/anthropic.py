"""Anthropic's Messages API as a gigai-core ModelProvider: the same interface as `openrouter.OpenRouter`, so `analyze`
and `exp run` take either. Chosen by `TR_PROVIDER=anthropic`, or when ANTHROPIC_API_KEY is the only model key.

Configs keep OpenRouter-style ids (`anthropic/claude-sonnet-5.5`); `wire_model` maps one to the API id through the
explicit `MODELS` table and refuses any other model before a call. A `schema` call sends the schema as
`output_config.format` (structured outputs). Anthropic reports no cost, so the cost is derived from `PRICES` and the
reply's token counts. A refusal is a billed reply: it comes back with `finish_reason="content_filter"`, never raised.
The route is `anthropic:<served model>` (`/us` when the reply says it ran US-only)."""

from __future__ import annotations

import threading
import time
from datetime import UTC, datetime

import httpx
from gigai_core.budget import Price
from gigai_core.providers import (
    AuthenticationRequired, Capability, ModelRequest, ModelResult, OutputNotJSON, ProviderError, ProviderIdentity,
    TokenUsage, UnsupportedRequestField,
)

from .config import KeyRejected, env_path

API = "https://api.anthropic.com/v1"
VERSION = "2026-10-21"  # the anthropic-version header (platform.claude.com/docs/en/api/versioning)
FINISH = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length", "refusal": "content_filter"}
# config id -> API id. Add a model only with its PRICES row.
MODELS = {
    "anthropic/claude-sonnet-5.5": "claude-sonnet-5-5",
    "anthropic/claude-opus-5.5": "claude-opus-5-5",
    "anthropic/claude-haiku-5.5": "claude-haiku-5-5",
}
PRICES_SOURCE = "https://platform.claude.com/docs/en/about-claude/pricing (read 2026-11-17)"
MTOK = 1_000_000
# USD per million tokens by API id, global routing, standard tier. US-only routing costs 1.1x and is not modelled.
# Haiku: the rates for prompts up to 100k tokens (week-1 prompts are far under that).
PRICES = {
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0},
    "claude-opus-5-5": {"input": 4.0, "output": 20.0},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
}


class AnthropicError(ProviderError):
    def __init__(self, status: int, message: str, *, credit: bool = False) -> None:
        super().__init__(f"Anthropic {status}: {message}")
        self.code = "insufficient_credits" if credit else {429: "rate_limited"}.get(status, f"http_{status}")
        self.retryable = status == 429 or status >= 500


class WrongProvider(ProviderError):
    """The model has no Anthropic API id here: refused before any call."""

    code = "model_wrong_provider"


def wire_model(model: str, *, openrouter_key_set: bool = False) -> str:
    """The API id of a config id: `anthropic/claude-sonnet-5.5` -> `claude-sonnet-5-5`, from `MODELS` only. The refusal
    says how OpenRouter can serve the model: switch to it when its key is set, else add the key."""
    if model in MODELS:
        return MODELS[model]
    if model.startswith("anthropic/claude-"):
        why = f"{model} is not in anthropic.MODELS (add it there with its PRICES row from {PRICES_SOURCE})"
    else:
        why = f"{model} is not a Claude model, so ANTHROPIC_API_KEY cannot serve it"
    if openrouter_key_set:
        raise WrongProvider(f"{why}: OPENROUTER_API_KEY is set: run this with TR_PROVIDER=openrouter")
    raise WrongProvider(f"{why}: OPENROUTER_API_KEY can serve it (add it to {env_path()} and set "
                        "TR_PROVIDER=openrouter)")


def prices(models: list[str]) -> dict[str, Price]:
    """Per-token prices from `PRICES`, keyed by the config id (no network). CallBudget refuses a model with no price."""
    fetched = datetime.now(UTC)
    out = {}
    for model in models:
        row = PRICES[wire_model(model)]
        out[model] = Price(model=model, prompt_usd_per_token=row["input"] / MTOK,
                           completion_usd_per_token=row["output"] / MTOK, fetched_at=fetched, source=PRICES_SOURCE)
    return out


def cost(model: str, usage: dict) -> float | None:
    """The call's USD from the reply's token counts; None for a model with no price."""
    row = PRICES.get(model)
    if row is None:
        return None
    return ((usage.get("input_tokens") or 0) * row["input"] + (usage.get("output_tokens") or 0) * row["output"]) / MTOK


def failure(response: httpx.Response) -> AnthropicError:
    """A non-200 reply as one line. Out of credit: 402, `billing_error`, or a 400 saying the credit balance is too low
    or a spend limit you set was reached. 429 rate limited; 5xx and 529 retryable; anything else rejected."""
    try:
        error = response.json().get("error") or {}
    except ValueError:
        error = {}
    message = " ".join(str(error.get("message") or response.text).split())[:300]
    lower = message.lower()
    credit = (response.status_code == 402 or error.get("type") == "billing_error"
              or (response.status_code == 400
                  and ("credit balance" in lower or lower.startswith("you have reached your specified"))))
    if credit:
        return AnthropicError(response.status_code, f"credit exhausted (top up at console.anthropic.com): {message}",
                              credit=True)
    if response.status_code == 429:
        return AnthropicError(429, f"rate limited, try again later: {message}")
    return AnthropicError(response.status_code, f"{error.get('type', 'error')}: {message}")


class Anthropic:
    """Messages over httpx, the key in `x-api-key`. No temperature or seed, as on OpenRouter: the 5.5 models refuse
    them."""

    def __init__(self, api_key: str, *, timeout: float = 120.0) -> None:
        if not api_key:
            raise AuthenticationRequired("ANTHROPIC_API_KEY is not set")
        self._http = httpx.Client(
            base_url=API, timeout=timeout,
            headers={"x-api-key": api_key, "anthropic-version": VERSION, "content-type": "application/json"},
        )
        self.routes: dict[str, str] = {}  # last user turn -> the model that served it (Analysis.provider_route)
        self.rejected: KeyRejected | None = None  # set by a 401/403: later calls fail without sending the key again

    def route_for(self, prompt: str) -> str:
        return self.routes.get(prompt, "anthropic:unknown")

    @property
    def identity(self) -> ProviderIdentity:
        return ProviderIdentity(provider="anthropic", endpoint=f"{API}/messages",
                                adapter=f"tradingresearch/1 anthropic-version={VERSION}")

    @property
    def capabilities(self) -> frozenset[Capability]:
        return frozenset({"text", "json", "schema", "system", "messages"})

    def body(self, request: ModelRequest) -> dict:
        """The Messages request: system turns joined into `system`, the rest as messages."""
        s = request.settings
        body: dict = {"model": wire_model(s.model), "max_tokens": s.max_output_tokens}
        system = "\n\n".join(t.content for t in request.turns if t.role == "system")
        if system:
            body["system"] = system
        body["messages"] = [{"role": t.role, "content": t.content} for t in request.turns if t.role != "system"]
        if s.output_mode == "schema":
            body["output_config"] = {"format": {"type": "json_schema", "schema": s.json_schema}}
        return body

    def invoke(self, request: ModelRequest, *, cancel: threading.Event | None = None) -> ModelResult:
        if self.rejected:
            raise self.rejected
        s = request.settings
        refused = [name for name in ("temperature", "top_p", "seed") if getattr(s, name) is not None]
        if refused:
            raise UnsupportedRequestField(refused)
        body = self.body(request)
        started = datetime.now(UTC)
        t0 = time.monotonic()
        response = self._http.post("/messages", json=body)
        latency_ms = int((time.monotonic() - t0) * 1000)
        if response.status_code in (401, 403):
            self.rejected = KeyRejected("anthropic", response.status_code)
            raise self.rejected
        if response.status_code != 200:
            raise failure(response)
        data = response.json()
        usage = dict(data.get("usage") or {})
        served = data.get("model") or body["model"]
        geo = usage.get("inference_geo")
        self.routes[request.turns[-1].content] = f"anthropic:{served}" + (f"/{geo}" if geo and geo != "global" else "")
        text = "".join(block.get("text", "") for block in data.get("content") or [] if block.get("type") == "text")
        refusal = data.get("stop_reason") == "refusal"
        if s.output_mode != "text" and not text.strip() and not refusal:
            raise OutputNotJSON("empty reply in JSON mode")
        price = cost(served, usage)
        prompt, output = usage.get("input_tokens"), usage.get("output_tokens")
        return ModelResult(
            text=text,
            finish_reason=FINISH.get(data.get("stop_reason"), "unknown"),
            resolved_model=served,
            usage=TokenUsage(input_tokens=prompt, output_tokens=output,
                             total_tokens=prompt + output if prompt is not None and output is not None else None,
                             raw={**usage, "response_id": data.get("id")}),
            cost_status="derived" if price is not None else "unavailable",
            cost_usd=price,
            latency_ms=latency_ms,
            started_at=started,
            completed_at=datetime.now(UTC),
        )

    def close(self) -> None:
        self._http.close()
