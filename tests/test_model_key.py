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


@pytest.mark.parametrize("lines, reads", [
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}"), "openrouter"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=anthropic"), "anthropic"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=openrouter"), "openrouter"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}",), "openrouter"),
    ((f"ANTHROPIC_API_KEY={FAKE_AN}",), "anthropic"),
])
def test_usage_follows_the_provider(env, monkeypatch, capsys, lines, reads):
    env(*lines)
    monkeypatch.setattr(openrouter, "key_usage", lambda key: 1.5 if key == FAKE_OR else pytest.fail("wrong key"))
    if reads == "anthropic":
        monkeypatch.setattr(openrouter, "key_usage", lambda key: pytest.fail("read the OpenRouter key"))
    cli.main(["usage"])
    out = capsys.readouterr().out
    if reads == "openrouter":
        assert out == "openrouter key usage $1.500000\n"
    else:
        assert out.startswith("anthropic spend recorded by tradingresearch") and "console.anthropic.com" in out


def test_usage_for_openrouter_with_only_an_anthropic_key_names_the_missing_key(env, monkeypatch):
    path = env(f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=openrouter")
    monkeypatch.setattr(openrouter, "key_usage", lambda key: pytest.fail("read a key"))
    with pytest.raises(SystemExit) as stop:
        cli.main(["usage"])
    assert str(stop.value.code).startswith(f"TR_PROVIDER=openrouter needs OPENROUTER_API_KEY: add it to {path}.")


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


# ---------- a refused key (401/403): one line, exit 1 ----------

REJECTED = {"openrouter": "OpenRouter rejected OPENROUTER_API_KEY ({status}). Check the key in {path}.",
            "anthropic": "Anthropic rejected ANTHROPIC_API_KEY ({status}). Check the key in {path}."}
STATUS = {401: "401 Unauthorized", 403: "403 Forbidden"}
ONLY = {"openrouter": f"OPENROUTER_API_KEY={FAKE_OR}", "anthropic": f"ANTHROPIC_API_KEY={FAKE_AN}"}


@pytest.fixture
def refuse(monkeypatch):
    """Every httpx request in this process is answered here: /models with prices, anything else with the status set
    on the returned list's first slot (a body that echoes the key, which must never be printed). Returns the paths
    asked, after the status slot."""
    asked = [401]

    def handle(self, request):
        asked.append(request.url.path)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": an.DEFAULT_MODEL, "pricing": {
                "prompt": "0.000002", "completion": "0.00001"}}]})
        echo = request.headers.get("authorization", "") + request.headers.get("x-api-key", "")
        return httpx.Response(asked[0], json={"error": {"message": f"bad key {echo}"}})
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", handle)
    return asked


@pytest.mark.parametrize("status", [401, 403])
def test_usage_with_a_refused_openrouter_key_is_one_line(env, refuse, status):
    path = env(ONLY["openrouter"])
    refuse[0] = status
    with pytest.raises(SystemExit) as stop:
        cli.main(["usage"])
    assert stop.value.code == REJECTED["openrouter"].format(status=STATUS[status], path=path)
    assert refuse[1:] == ["/api/v1/key"]


@pytest.mark.parametrize("provider", ["openrouter", "anthropic"])
@pytest.mark.parametrize("status", [401, 403])
def test_analyze_with_a_refused_key_records_the_call_and_stops_with_one_line(env, refuse, monkeypatch, tmp_path,
                                                                               provider, status):
    from gigai_core.run import open_run
    path = env(ONLY[provider])
    refuse[0] = status
    monkeypatch.setattr(an, "context_tokens", lambda system, prompt: 100)
    monkeypatch.setattr(cli, "context_for", lambda args, cfg: (journal.connect(cfg.db_path), ctx()))
    with pytest.raises(SystemExit) as stop:
        cli.main(["analyze", "AAPL", "--session", "2026-11-13"])
    line = REJECTED[provider].format(status=STATUS[status], path=path)
    assert stop.value.code == line
    [run_file] = (tmp_path / "data" / "runs").glob("*.jsonl")
    [sample] = open_run(run_file).samples
    code = "http_403" if status == 403 else "model_authentication_required"
    assert sample.outcome != "succeeded" and sample.error.code == code
    text = run_file.read_text()
    assert sample.error.message == line and FAKE_OR not in text and FAKE_AN not in text


@pytest.mark.parametrize("provider", ["openrouter", "anthropic"])
def test_exp_run_with_a_refused_key_sends_it_once_and_stops_with_one_line(env, refuse, monkeypatch, tmp_path,
                                                                         capsys, provider):
    import contextlib
    from gigai_core.run import open_run
    path = env(ONLY[provider])
    monkeypatch.setattr(an, "context_tokens", lambda system, prompt: 100)
    monkeypatch.setattr(cli, "bars_client", lambda cfg: contextlib.nullcontext())
    monkeypatch.setattr(cli, "edgar_client", lambda cfg: None)
    monkeypatch.setattr(an, "gather", lambda conn, http, edgar, t, s, data_dir, feed, bars_source: an.Context(
        t, s, snapshot(ticker=t, session=s), [source()], [an.Row(SRC, "close", 230.0, "USD")]))
    with pytest.raises(SystemExit) as stop:
        cli.main(["exp", "run", "experiments/observe.toml"])
    assert stop.value.code == REJECTED[provider].format(status=STATUS[401], path=path)
    assert [p for p in refuse[1:] if not p.endswith("/models")] == [
        "/api/v1/chat/completions" if provider == "openrouter" else "/v1/messages"]
    [run_file] = (tmp_path / "data" / "runs").glob("*.jsonl")
    samples = open_run(run_file).samples
    assert len(samples) == 20 and {s.error.code for s in samples} == {"model_authentication_required"}
    assert "arm " not in capsys.readouterr().out  # no comparison of 20 failures


TR = os.path.join(os.path.dirname(__file__), "tr_mocked_http.py")


@pytest.mark.parametrize("provider, argv", [
    ("openrouter", ["usage"]),
    ("openrouter", ["analyze", "AAPL", "--session", "2026-11-13"]),
    ("anthropic", ["analyze", "AAPL", "--session", "2026-11-13"]),
    ("openrouter", ["exp", "run", "experiments/observe.toml"]),
    ("anthropic", ["exp", "run", "experiments/observe.toml"]),
])
def test_the_real_tr_prints_one_line_on_a_401(tmp_path, provider, argv):
    path = tmp_path / "test.env"
    path.write_text(f"{ONLY[provider]}\n")
    environ = {k: v for k, v in os.environ.items() if k not in ("TR_PROVIDER", "TR_ENV_FILE", "TR_DATA_DIR")}
    environ |= {"TR_ENV_FILE": str(path), "TR_DATA_DIR": str(tmp_path / "data")}
    done = subprocess.run([sys.executable, TR, "401", *argv], env=environ, capture_output=True, text=True, timeout=120,
                          cwd=os.path.dirname(os.path.dirname(TR)))
    assert done.returncode == 1
    assert done.stderr == REJECTED[provider].format(status=STATUS[401], path=path) + "\n"
    assert FAKE_OR not in done.stdout + done.stderr and FAKE_AN not in done.stdout + done.stderr


# ---------- a key in the other provider's slot ----------

@pytest.mark.parametrize("lines, says", [
    (("OPENROUTER_API_KEY=sk-ant-fake-0001",), "openrouter"),  # the only key, so openrouter is chosen
    (("OPENROUTER_API_KEY=sk-ant-fake-0001", "TR_PROVIDER=anthropic"), "openrouter"),  # Kar's case
    (("OPENROUTER_API_KEY=sk-ant-fake-0001", "ANTHROPIC_API_KEY=", "TR_PROVIDER=anthropic"), "openrouter"),
    (("ANTHROPIC_API_KEY=sk-or-fake-0001",), "anthropic"),
    (("ANTHROPIC_API_KEY=sk-or-fake-0001", "TR_PROVIDER=openrouter"), "anthropic"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", "ANTHROPIC_API_KEY=sk-or-fake-0001", "TR_PROVIDER=anthropic"), "anthropic"),
])
@pytest.mark.parametrize("argv", [["usage"], ["analyze", "AAPL", "--session", "2026-11-13"]])
def test_a_key_in_the_wrong_slot_stops_before_it_is_sent(env, refuse, monkeypatch, lines, says, argv):
    path = env(*lines)
    monkeypatch.setattr(cli, "context_for", lambda args, cfg: pytest.fail("gathered data"))
    with pytest.raises(SystemExit) as stop:
        cli.main(argv)
    expected = {
        "openrouter": f"OPENROUTER_API_KEY holds an Anthropic key (sk-ant-...): move it to ANTHROPIC_API_KEY in {path}.",
        "anthropic": f"ANTHROPIC_API_KEY holds an OpenRouter key (sk-or-...): move it to OPENROUTER_API_KEY in {path}.",
    }[says]
    assert stop.value.code == expected and refuse[1:] == []


@pytest.mark.parametrize("lines, key", [
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}"), FAKE_OR),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", f"ANTHROPIC_API_KEY={FAKE_AN}", "TR_PROVIDER=anthropic"), FAKE_AN),
    (("OPENROUTER_API_KEY=other-format-0001",), "other-format-0001"),
    (("ANTHROPIC_API_KEY=other-format-0002",), "other-format-0002"),
    ((f"OPENROUTER_API_KEY={FAKE_OR}", "ANTHROPIC_API_KEY=sk-or-fake-0001"), FAKE_OR),  # the unused slot is not read
])
def test_keys_with_the_right_or_another_prefix_pass(env, lines, key):
    from tradingresearch.config import model_key
    env(*lines)
    assert model_key(settings()) == key


def test_commands_without_a_model_key_ignore_a_misplaced_one(env, capsys):
    env("OPENROUTER_API_KEY=sk-ant-fake-0001", "ANTHROPIC_API_KEY=sk-or-fake-0001")
    cli.main(["sessions", "--session", "2026-11-13", "--count", "2"])
    assert capsys.readouterr().out.splitlines()[-1].startswith("2026-11-13 ")
