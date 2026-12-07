"""Which model key is used, the message when there is none, and the Anthropic adapter. Fake keys in a tmp env file
(TR_ENV_FILE); the Anthropic API is an httpx.MockTransport, so nothing here touches the network."""

import json
import os
import subprocess
import sys
from datetime import date

import httpx
import pytest

from factories import snapshot, source
from tradingresearch import analyze as an, anthropic, cli, journal, openrouter
from tradingresearch.config import settings

FAKE_OR = "sk-or-fake-0000"
FAKE_AN = "sk-ant-fake-0000"
FIRST_LINE = ("No model API key found. Add OPENROUTER_API_KEY or ANTHROPIC_API_KEY to {path}. "
              "That file is git-ignored and never committed.")
SRC = source().source_id
REPLY = {"claims": [dict(id="c1", tag="fact", text="Close was {value} USD.", value=230.0, unit="USD",
                         source_ids=[SRC], derived_from=[], steps=None)]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Write the tmp env file with the given lines and point tr at it; returns its path."""
    path = tmp_path / "test.env"
    monkeypatch.setenv("TR_ENV_FILE", str(path))
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("TR_PROVIDER", raising=False)

    def write(*lines: str):
        path.write_text("".join(f"{line}\n" for line in lines))
        return path
    return write


# ---------- provider selection ----------

@pytest.mark.parametrize("lines, provider", [
    ((), "openrouter"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}",), "openrouter"),
    ((f"ANTHROPIC_API_KEY={FAKE_AN}",), "anthropic"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}"), "openrouter"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=anthropic"), "anthropic"),
    ((f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=openrouter"), "openrouter"),
    ((f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER="), "anthropic"),
])
def test_the_provider_follows_tr_provider_else_the_only_key(env, lines, provider):
    env(*lines)
    assert settings().provider == provider


def test_tr_provider_in_the_shell_wins_over_the_file(env, monkeypatch):
    env(f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=openrouter")
    monkeypatch.setenv("TR_PROVIDER", "anthropic")
    assert settings().provider == "anthropic"


def test_an_unknown_provider_is_refused(env, monkeypatch):
    env()
    monkeypatch.setenv("TR_PROVIDER", "openai")
    with pytest.raises(SystemExit, match="TR_PROVIDER must be one of openrouter, anthropic, not 'openai'"):
        settings()


# ---------- the missing-key message ----------

@pytest.mark.parametrize("argv", [["usage"], ["analyze", "AAPL", "--session", "2026-01-02"],
                                  ["exp", "run", "experiments/observe.toml"]])
def test_no_key_stops_with_one_message(env, argv, monkeypatch):
    monkeypatch.chdir(os.path.dirname(os.path.dirname(__file__)))  # experiments/ is relative to the clone
    path = env()
    with pytest.raises(SystemExit) as stop:
        cli.main(argv)
    lines = str(stop.value.code).splitlines()
    assert lines == [
        FIRST_LINE.format(path=path),
        "Needs a key: tr analyze, tr exp run, tr usage.",
        "Works without one: tr sessions, tr bars, tr facts, tr snapshot, tr check, and pytest (no key needed).",
        "Either key is enough. Use TR_PROVIDER=anthropic or openrouter to choose when you have both.",
    ]


@pytest.mark.parametrize("argv", [["usage"], ["analyze", "AAPL", "--session", "2026-01-02"]])
def test_the_real_entry_prints_the_message_without_a_traceback(tmp_path, argv):
    empty = tmp_path / "empty.env"
    empty.write_text("")
    environ = {k: v for k, v in os.environ.items() if k != "TR_PROVIDER"}
    environ |= {"TR_ENV_FILE": str(empty), "TR_DATA_DIR": str(tmp_path / "data")}
    done = subprocess.run([sys.executable, "-c", "from tradingresearch.cli import main; main()", *argv],
                          env=environ, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1
    assert done.stderr.splitlines()[0] == FIRST_LINE.format(path=empty)
    assert "Traceback" not in done.stderr and done.stdout == ""


def test_explicit_anthropic_without_its_key_names_it_and_the_other_key(env):
    path = env(f"OPENROUTER_API_KEY={FAKE_OR}", "TR_PROVIDER=anthropic")
    with pytest.raises(SystemExit) as stop:
        cli.main(["analyze", "AAPL", "--session", "2026-01-02"])
    message = str(stop.value.code)
    assert message.startswith(f"TR_PROVIDER=anthropic needs ANTHROPIC_API_KEY: add it to {path}.")
    assert "OPENROUTER_API_KEY is set" in message and FAKE_OR not in message


def test_a_model_anthropic_cannot_serve_is_refused_before_any_fetch(env, monkeypatch):
    path = env(f"ANTHROPIC_API_KEY={FAKE_AN}")
    monkeypatch.setattr(cli, "context_for", lambda *a: pytest.fail("fetched data before refusing the model"))
    with pytest.raises(SystemExit) as stop:
        cli.main(["analyze", "AAPL", "--session", "2026-01-02", "--model", "openai/gpt-5.5"])
    message = str(stop.value.code)
    assert "openai/gpt-5.5 is not a Claude model, so ANTHROPIC_API_KEY cannot serve it" in message
    assert f"OPENROUTER_API_KEY can serve it (add it to {path}" in message and FAKE_AN not in message


def test_the_refusal_says_switch_when_the_openrouter_key_is_set(env):
    path = env(f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=anthropic")
    with pytest.raises(SystemExit) as stop:
        cli.main(["analyze", "AAPL", "--session", "2026-01-02", "--model", "openai/gpt-5.5"])
    message = str(stop.value.code)
    assert message.endswith("OPENROUTER_API_KEY is set: run this with TR_PROVIDER=openrouter")
    assert str(path) not in message and FAKE_OR not in message


# ---------- Anthropic adapter ----------

@pytest.mark.parametrize("model, wire", [
    ("anthropic/claude-sonnet-5.5", "claude-sonnet-5-5"),
    ("anthropic/claude-opus-5.5", "claude-opus-5-5"),
    ("anthropic/claude-haiku-5.5", "claude-haiku-5-5"),
])
def test_wire_model_maps_through_the_table(model, wire):
    assert anthropic.wire_model(model) == wire
    assert anthropic.prices([model])[model].prompt_usd_per_token == anthropic.PRICES[wire]["input"] / 1_000_000


@pytest.mark.parametrize("model, says", [
    ("openai/gpt-5.5", "openai/gpt-5.5 is not a Claude model"),
    ("anthropic/claude-sonnet-4.5", "anthropic/claude-sonnet-4.5 is not in anthropic.MODELS"),
])
def test_wire_model_refuses_what_the_table_lacks(model, says):
    with pytest.raises(anthropic.WrongProvider, match=says) as refused:
        anthropic.wire_model(model)
    assert "OPENROUTER_API_KEY" in str(refused.value)


def message(text, stop="end_turn", usage=None):
    return {"id": "msg_1", "model": "claude-sonnet-5-5", "stop_reason": stop,
            "content": [{"type": "text", "text": text}] if text else [],
            "usage": usage or {"input_tokens": 1000, "output_tokens": 200}}


@pytest.fixture
def fake_api(monkeypatch):
    """Every httpx.Client the adapter builds answers from `replies` (status, json) and records the requests."""
    replies, seen = [], []
    real = httpx.Client

    def handler(request):
        seen.append(request)
        status, body = replies.pop(0)
        return httpx.Response(status, json=body)

    monkeypatch.setattr(anthropic.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return replies, seen


def ctx():
    rows = [an.Row(SRC, "close", 230.0, "USD")]
    return an.Context("AAPL", date(2026, 11, 13), snapshot(), [source()], rows)


def test_analyze_and_usage_with_only_an_anthropic_key(env, fake_api, monkeypatch, tmp_path, capsys):
    env(f"ANTHROPIC_API_KEY={FAKE_AN}")
    replies, seen = fake_api
    replies.append((200, message(json.dumps(REPLY))))
    monkeypatch.setattr(an, "context_tokens", lambda system, prompt: 100)  # the tokenizer would download
    monkeypatch.setattr(cli, "context_for", lambda args, cfg: (journal.connect(cfg.db_path), ctx()))
    monkeypatch.setattr(openrouter, "prices", lambda models: pytest.fail("asked OpenRouter for prices"))
    cli.main(["analyze", "AAPL", "--session", "2026-11-13"])
    out = capsys.readouterr().out
    assert "route=anthropic:claude-sonnet-5-5" in out and "valid 1, rejected 0" in out
    [request] = seen
    body = json.loads(request.content)
    assert request.url == "https://api.anthropic.com/v1/messages" and request.headers["x-api-key"] == FAKE_AN
    assert body["model"] == "claude-sonnet-5-5" and body["output_config"]["format"]["type"] == "json_schema"
    assert "temperature" not in body and body["system"]

    cli.main(["usage"])
    out = capsys.readouterr().out
    assert "OPENROUTER_API_KEY" not in out and "credits" not in out and FAKE_AN not in out
    lines = out.splitlines()
    assert lines[0] == ("anthropic spend recorded by tradingresearch (derived from token counts and the price table, "
                        "not an Anthropic balance): $0.004000 over 1 call(s) in 1 run file(s) under "
                        f"{tmp_path / 'data' / 'runs'}")
    assert lines[1].startswith("Account balance and billed spend: console.anthropic.com (Anthropic has no balance")
    assert len(lines) == 2


def test_usage_with_an_openrouter_key_is_unchanged(env, monkeypatch, capsys):
    env(f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=anthropic")
    monkeypatch.setattr(openrouter, "key_usage", lambda key: 1.5 if key == FAKE_OR else pytest.fail("wrong key"))
    cli.main(["usage"])
    assert capsys.readouterr().out == "openrouter key usage $1.500000\n"


def request(mode="schema"):
    from gigai_core.providers import ModelRequest, Turn
    return ModelRequest(settings=an.call_settings(an.DEFAULT_MODEL).model_copy(update={"output_mode": mode}),
                        turns=(Turn(role="system", content="s"), Turn(role="user", content="u")))


def test_a_reply_is_priced_from_the_table_and_routed(fake_api):
    replies, _ = fake_api
    replies.append((200, message("{}", usage={"input_tokens": 500, "output_tokens": 100, "inference_geo": "us"})))
    provider = anthropic.Anthropic(FAKE_AN)
    result = provider.invoke(request())
    assert result.cost_status == "derived" and result.cost_usd == pytest.approx((500 * 2.0 + 100 * 10.0) / 1e6)
    assert result.usage.total_tokens == 600 and provider.route_for("u") == "anthropic:claude-sonnet-5-5/us"


def test_a_refusal_comes_back_billed_not_raised(fake_api):
    replies, _ = fake_api
    replies.append((200, message("", stop="refusal")))
    result = anthropic.Anthropic(FAKE_AN).invoke(request())
    assert result.finish_reason == "content_filter" and result.cost_usd is not None


@pytest.mark.parametrize("status, error, code, retryable, says", [
    (400, {"type": "invalid_request_error", "message": "Your credit balance is too low to access the API."},
     "insufficient_credits", False, "credit exhausted"),
    (400, {"type": "invalid_request_error", "message": "You have reached your specified API usage limits."},
     "insufficient_credits", False, "credit exhausted"),
    (402, {"type": "billing_error", "message": "billing\nproblem"}, "insufficient_credits", False, "credit exhausted"),
    (429, {"type": "rate_limit_error", "message": "slow down"}, "rate_limited", True, "rate limited"),
    (529, {"type": "overloaded_error", "message": "overloaded"}, "http_529", True, "overloaded_error"),
    (400, {"type": "invalid_request_error", "message": "bad field"}, "http_400", False, "invalid_request_error"),
])
def test_errors_map_to_one_line(fake_api, status, error, code, retryable, says):
    replies, _ = fake_api
    replies.append((status, {"type": "error", "error": error}))
    with pytest.raises(anthropic.AnthropicError) as failed:
        anthropic.Anthropic(FAKE_AN).invoke(request())
    assert failed.value.code == code and failed.value.retryable is retryable
    assert says in str(failed.value) and "\n" not in str(failed.value)


def test_a_rejected_key_is_an_authentication_error_without_the_key(fake_api):
    from gigai_core.providers import AuthenticationRequired
    replies, _ = fake_api
    replies.append((401, {"type": "error", "error": {"type": "authentication_error", "message": "invalid x-api-key"}}))
    with pytest.raises(AuthenticationRequired) as failed:
        anthropic.Anthropic(FAKE_AN).invoke(request())
    assert "ANTHROPIC_API_KEY" in str(failed.value) and FAKE_AN not in str(failed.value)
