"""The one error taxonomy every provider adapter maps into (ADR-014).

Five kinds: `credit_exhausted` (out of credit, billing refused or a spend limit reached), `rate_limited` (429; the
server's Retry-After is honoured by `retry.Policy.wait`), `upstream_5xx` (the provider or its upstream failed),
`output_not_json` (a JSON or schema call that returned an empty reply) and `refused` (the model declined). Any other
HTTP error is `rejected`. A billed reply is never raised, so its cost reaches the run: a refusal comes back as a
ModelResult with `finish_reason="content_filter"` (`kind` names it `refused`) and a reply that is not JSON comes back
for the caller's parser, on every provider. `code` stays the journal's error string and is the same on every provider
(`insufficient_credits`, `rate_limited`, `http_<status>`, `model_output_not_json`), so `retry.py`, the daily run and
the journal treat a failure the same whichever provider raised it. Only 429 and 5xx are retryable.

A refused key (401 or 403, on a model call or a free read) is `KeyRejected`: one line naming the provider, the key
variable and the env file, never the key or the reply body. While `tr` runs a command (`watching`) each provider's
first one is remembered, so the command ends with that line (one per refusing provider) and exit 1 even where a
caller records the failure and goes on, and every later call to that provider in the command is refused before it is
sent (`not_sent`); the other provider's calls still go."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from gigai_core.providers import AuthenticationRequired, OutputNotJSON, ProviderError

from .. import config, redact

CREDIT_EXHAUSTED = "credit_exhausted"
RATE_LIMITED = "rate_limited"
UPSTREAM_5XX = "upstream_5xx"
OUTPUT_NOT_JSON = "output_not_json"
REFUSED = "refused"
REJECTED = "rejected"  # any other HTTP error (400, 403, 404, 413...): never retried

CODES = {CREDIT_EXHAUSTED: "insufficient_credits", RATE_LIMITED: "rate_limited"}
STATUS = {401: "401 Unauthorized", 403: "403 Forbidden"}  # the statuses that mean the key was refused
KEY_NAMES = {"OpenRouter": "OPENROUTER_API_KEY", "Anthropic": "ANTHROPIC_API_KEY"}


def kind_of(status: int) -> str:
    if status == 402:
        return CREDIT_EXHAUSTED
    if status == 429:
        return RATE_LIMITED
    if status >= 500:
        return UPSTREAM_5XX
    return REJECTED


class HttpFailure(ProviderError):
    """A provider answered with an HTTP error (or a 200 carrying one). `kind` overrides the status's own kind, for an
    error the provider reports under another status (Anthropic's out-of-credit 400)."""

    def __init__(self, provider: str, status: int, message: str, *, kind: str | None = None,
                 retry_after: float | None = None) -> None:
        super().__init__(f"{provider} {status}: {redact.scrub(message)}")
        self.status = status
        self.kind = kind or kind_of(status)
        self.code = CODES.get(self.kind, f"http_{status}")
        self.retryable = self.kind in (RATE_LIMITED, UPSTREAM_5XX)
        self.retry_after = retry_after if self.retryable else None


def kind(outcome: object) -> str | None:
    """The taxonomy kind of an adapter's error, or `refused` for a returned refusal (a ModelResult whose
    finish_reason is content_filter); None for anything else (a success, a connection error, a bug)."""
    if isinstance(outcome, OutputNotJSON):
        return OUTPUT_NOT_JSON
    if getattr(outcome, "finish_reason", None) == "content_filter":
        return REFUSED
    return getattr(outcome, "kind", None)


class KeyRejected(AuthenticationRequired):
    """The provider refused the key (401 or 403). `code` stays the journal's string from before: a 401
    `model_authentication_required`, a 403 `http_403`."""

    def __init__(self, provider: str, status: int) -> None:
        super().__init__(f"{provider} rejected {KEY_NAMES[provider]} ({STATUS[status]}). "
                         f"Check the key in {config.env_file_shown()}.")
        self.provider = provider
        self.status = status
        if status == 403:
            self.code = f"http_{status}"
            self.kind = REJECTED


_seen: list[KeyRejected] | None = None  # a list while `tr` runs a command (`watching`), else None


def key_rejected(provider: str, status: int) -> KeyRejected:
    """The error to raise for a refused key; in a watched command each provider's first one is remembered."""
    error = KeyRejected(provider, status)
    if _seen is not None and all(seen.provider != provider for seen in _seen):
        _seen.append(error)
    return error


def not_sent(provider: str) -> None:
    """Refuse a call to `provider` before it is sent once that provider refused the key in this command, so nothing
    more is asked or spent there; the other provider's calls still go."""
    for seen in _seen or ():
        if seen.provider == provider:
            raise KeyRejected(seen.provider, seen.status)


def refused() -> bool:
    """Whether a provider refused a key so far in this command: a loop of paid calls stops there."""
    return bool(_seen)


@contextmanager
def watching() -> Iterator[list[KeyRejected]]:
    """Remember each provider's first refused key while the block runs (one `tr` command), in the order they came;
    the list is empty when none was."""
    global _seen
    _seen = []
    try:
        yield _seen
    finally:
        _seen = None
