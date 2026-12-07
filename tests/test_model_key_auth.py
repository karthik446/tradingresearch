"""A refused or misplaced model key: `tr usage` follows the provider, a provider's 401 or 403 is one line and exit 1,
and a key in the other provider's slot is named by its prefix before anything is sent. Fake keys with the real
prefixes in a tmp env file; every HTTP request is answered by a mock transport, never the network."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from gigai_core.providers import CallSettings, ModelRequest, Turn

from tradingresearch import analyze as an, config
from tradingresearch.cli import main
from tradingresearch.commands import usage as usage_command
from tradingresearch.commands.daily import credit_reader
from tradingresearch.providers import Anthropic, make_provider, openrouter
from tradingresearch.providers.errors import KeyRejected
from tradingresearch.records import IndicatorSnapshot, SourceRef

FIXTURES = Path(__file__).parent / "fixtures"
USAGE_RUNS = FIXTURES / "usage"
CONTEXT = FIXTURES / "teacher" / "AAPL_2026-11-16.context.json"
FAKE_A, FAKE_O = "sk-ant-fake-AAAA", "sk-or-fake-OOOO"
BODY = "reply-body-never-shown"  # the refusal's body: no output may carry it
SPEND = {"usage": 0.050546, "usage_daily": 0.0, "usage_weekly": 0.0, "total_credits": 5.0, "total_usage": 0.050546}
MODELS = {"data": [{"id": an.DEFAULT_MODEL, "pricing": {"prompt": "0.000003", "completion": "0.000015"}}]}
DATA_KEYS = ("APCA_API_KEY_ID=placeholder-id", "APCA_API_SECRET_KEY=placeholder-secret")
ANALYZE = ["analyze", "AAPL", "--session", "2026-11-16"]
EXPERIMENT = """\
name = "refused"
model = "anthropic/claude-sonnet-5.5"
max_usd_per_arm = 0.50
tickers = ["AAPL"]
sessions = ["2026-11-16"]
graders = ["parsed"]

[[arms]]
name = "baseline"
prompt = "analyze-1"
"""


def refused(provider: str, status: int, path: Path) -> str:
    name = {"OpenRouter": "OPENROUTER_API_KEY", "Anthropic": "ANTHROPIC_API_KEY"}[provider]
    reason = {401: "401 Unauthorized", 403: "403 Forbidden"}[status]
    return f"{provider} rejected {name} ({reason}). Check the key in {path}."


def recorded_context() -> an.Context:
    """The AAPL 2026-11-16 context gathered from Alpaca and EDGAR for the teacher fixture: no data read here."""
    raw = json.loads(CONTEXT.read_text())
    return an.Context(raw["ticker"], date.fromisoformat(raw["session"]),
                      IndicatorSnapshot.model_validate_json(json.dumps(raw["snapshot"])),
                      [SourceRef.model_validate_json(json.dumps(s)) for s in raw["sources"]],
                      [an.Row(**r) for r in raw["rows"]])


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Write the env file `tr` reads; the data dir is a tmp one and the trace's TR_SEC_USER_AGENT is set."""
    path = tmp_path / "tr.env"
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_ENV_FILE", str(path))
    monkeypatch.setenv("TR_LEDGER", str(tmp_path / "ledger.jsonl"))
    monkeypatch.setenv("TR_SEC_USER_AGENT", "tests placeholder@example.com")

    def write(*lines: str) -> Path:
        path.write_text("".join(f"{line}\n" for line in lines))
        return path
    return write


@pytest.fixture
def wire(monkeypatch):
    """Every httpx client answers `wire.status` (200 carries `SPEND`; the public model list is always 200) and
    `wire.sent` collects the request paths. The ticker-day context is the recorded one."""
    state = SimpleNamespace(status=401, sent=[], hosts={})  # `hosts`: a status per host over `status`

    def answer(request: httpx.Request) -> httpx.Response:
        state.sent.append(request.url.path)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json=MODELS)
        status = state.hosts.get(request.url.host, state.status)
        if status == 200:
            return httpx.Response(200, json={"data": SPEND})
        return httpx.Response(status, json={"error": {"message": BODY}})

    original = httpx.Client.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **(kwargs | {"transport": httpx.MockTransport(answer)}))

    monkeypatch.setattr(httpx.Client, "__init__", init)
    monkeypatch.setattr(an, "gather", lambda *args: recorded_context())
    return state


def stopped(argv: list[str], capsys) -> tuple[str, str]:
    """Run `tr argv` to its SystemExit: (the exit message, everything printed)."""
    with pytest.raises(SystemExit) as stop:
        main(argv)
    out = capsys.readouterr()
    return str(stop.value.code), out.out + out.err


def assert_clean(*texts: str) -> None:
    for text in texts:
        assert FAKE_A not in text and FAKE_O not in text and BODY not in text and "Traceback" not in text


# ---------- tr usage follows the provider ----------

@pytest.mark.parametrize(("lines", "reads"), [
    ((f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}"), True),  # both keys: openrouter picked
    ((f"OPENROUTER_API_KEY={FAKE_O}",), True),
    ((f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=openrouter"), True),
    ((f"ANTHROPIC_API_KEY={FAKE_A}",), False),
    ((f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=anthropic"), False),
])
@pytest.mark.parametrize("account", [False, True])
def test_tr_usage_reads_openrouter_only_under_provider_openrouter(env, wire, monkeypatch, capsys, lines, reads,
                                                                   account):
    env(*lines)
    monkeypatch.setenv("TR_DATA_DIR", str(USAGE_RUNS))
    wire.status = 200
    main(["usage", "--account"] if account else ["usage"])
    out = capsys.readouterr().out
    assert_clean(out)
    if reads:
        assert "/api/v1/key" in wire.sent and "openrouter key usage $0.050546" in out
        assert "recorded spend" not in out
    else:
        assert wire.sent == [] and "openrouter key" not in out and "balance $" not in out
        assert f"recorded spend $0.000000 on Anthropic under {USAGE_RUNS}" in out
        assert "console.anthropic.com" in out
        assert ("provider anthropic: Anthropic has no account endpoint" in out) is account


def test_tr_usage_under_anthropic_never_reads_openrouter_and_names_the_misplaced_key(env, wire, monkeypatch, capsys):
    """The run that found this: TR_PROVIDER=anthropic, ANTHROPIC_API_KEY empty, the Anthropic key in the OpenRouter
    slot. The trace tables and the recorded spend print, then the one line; OpenRouter is never asked."""
    path = env(f"OPENROUTER_API_KEY={FAKE_A}", "ANTHROPIC_API_KEY=", "TR_PROVIDER=anthropic")
    monkeypatch.setenv("TR_DATA_DIR", str(USAGE_RUNS))
    message, out = stopped(["usage"], capsys)
    assert message == (f"OPENROUTER_API_KEY holds an Anthropic key (sk-ant-...): move it to ANTHROPIC_API_KEY in "
                       f"{path}.")
    assert wire.sent == [] and "recorded spend $0.000000 on Anthropic" in out
    assert_clean(message, out)


def test_tr_usage_under_anthropic_without_its_key_says_so_after_the_tables(env, wire, monkeypatch, capsys):
    path = env(f"OPENROUTER_API_KEY={FAKE_O}", "TR_PROVIDER=anthropic")
    monkeypatch.setenv("TR_DATA_DIR", str(USAGE_RUNS))
    message, out = stopped(["usage"], capsys)
    assert message.startswith(f"ANTHROPIC_API_KEY is not set: add it to {path}")
    assert wire.sent == [] and out.splitlines()[-1].startswith("Account balance and billed spend")


# ---------- a refused key: one line, exit 1 ----------

@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize("argv", [["usage"], ["usage", "--account"], ["slo", "--account"]])
def test_a_refused_openrouter_key_on_a_read_is_one_line(env, wire, monkeypatch, capsys, status, argv):
    path = env(f"OPENROUTER_API_KEY={FAKE_O}")
    if argv[0] == "usage":
        monkeypatch.setenv("TR_DATA_DIR", str(USAGE_RUNS))
    wire.status = status
    message, out = stopped(argv, capsys)
    assert message == refused("OpenRouter", status, path)
    assert_clean(message, out)


@pytest.mark.parametrize("status", [401, 403])
def test_the_daily_credit_read_raises_the_refusal_not_a_failed_read(env, wire, status):
    env(f"OPENROUTER_API_KEY={FAKE_O}")
    read = credit_reader(config.settings(), paid=True)
    wire.status = status
    with pytest.raises(KeyRejected) as error:
        read()
    assert str(error.value) == refused("OpenRouter", status, os.environ["TR_ENV_FILE"])


@pytest.mark.parametrize("status", [401, 403])
@pytest.mark.parametrize(("provider", "key"), [("OpenRouter", f"OPENROUTER_API_KEY={FAKE_O}"),
                                               ("Anthropic", f"ANTHROPIC_API_KEY={FAKE_A}")])
def test_a_refused_key_on_a_model_call_is_one_line(env, wire, capsys, status, provider, key):
    path = env(key, *DATA_KEYS)
    wire.status = status
    message, out = stopped(ANALYZE, capsys)
    assert message == refused(provider, status, path)
    assert sum(1 for p in wire.sent if not p.endswith("/models")) == 1  # one call: a refusal is never retried
    assert_clean(message, out)


def test_a_refused_call_that_is_recorded_stays_recorded_and_still_ends_on_the_line(env, wire, capsys, tmp_path):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}", *DATA_KEYS)
    config_path = tmp_path / "refused.toml"
    config_path.write_text(EXPERIMENT)
    message, out = stopped(["exp", "run", str(config_path)], capsys)
    assert message == refused("Anthropic", 401, path)
    assert "experiment refused: 1 ticker-days x 1 arm(s)" in out
    runs = list((tmp_path / "data" / "runs").glob("run_*.jsonl"))
    assert len(runs) == 1 and "model_authentication_required" in runs[0].read_text()
    assert_clean(message, out, runs[0].read_text())


def test_after_one_refusal_later_calls_are_not_sent(env, wire, monkeypatch, capsys, tmp_path):
    env(f"ANTHROPIC_API_KEY={FAKE_A}", *DATA_KEYS)
    monkeypatch.setattr(an, "gather",
                        lambda conn, http, edgar, ticker, *rest: replace(recorded_context(), ticker=ticker))
    config_path = tmp_path / "two.toml"
    config_path.write_text(EXPERIMENT.replace('tickers = ["AAPL"]', 'tickers = ["AAPL", "MSFT"]'))
    message, _ = stopped(["exp", "run", str(config_path)], capsys)
    assert message.startswith("Anthropic rejected ANTHROPIC_API_KEY (401") and len(wire.sent) == 1


def refused_then_openrouter(monkeypatch) -> list[str]:
    """`tr usage` swapped for a command that, like `tr daily` with teachers, records an Anthropic refusal and goes on:
    then an OpenRouter key read, then one more Anthropic call. Returns what each step gave (main swallows the rest)."""
    request = ModelRequest(settings=CallSettings(model=an.DEFAULT_MODEL, max_output_tokens=100, output_mode="json"),
                           turns=(Turn(role="user", content="Analyze AAPL."),))
    steps: list[str] = []

    def step(call) -> None:
        try:
            steps.append(f"{call():.6f}")
        except KeyRejected as error:
            steps.append(error.provider)

    def command(args, cfg) -> None:
        step(lambda: Anthropic(FAKE_A).invoke(request).cost_usd or 0.0)
        step(lambda: openrouter.key_usage(FAKE_O))
        step(lambda: Anthropic(FAKE_A).invoke(request).cost_usd or 0.0)
    monkeypatch.setattr(usage_command, "cmd_usage", command)
    return steps


def test_a_refused_anthropic_key_does_not_stop_openrouter_calls(env, wire, monkeypatch, capsys):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}", f"OPENROUTER_API_KEY={FAKE_O}")
    wire.hosts = {"openrouter.ai": 200}
    steps = refused_then_openrouter(monkeypatch)
    message, out = stopped(["usage"], capsys)
    assert message == refused("Anthropic", 401, path)
    assert steps == ["Anthropic", "0.050546", "Anthropic"]
    assert wire.sent == ["/v1/messages", "/api/v1/key"]  # the second Anthropic call was not sent
    assert_clean(message, out)


def test_both_providers_refused_end_on_one_line_each_in_order(env, wire, monkeypatch, capsys):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}", f"OPENROUTER_API_KEY={FAKE_O}")
    wire.hosts = {"openrouter.ai": 403}
    steps = refused_then_openrouter(monkeypatch)
    message, out = stopped(["usage"], capsys)
    assert message == f"{refused('Anthropic', 401, path)}\n{refused('OpenRouter', 403, path)}"
    assert steps == ["Anthropic", "OpenRouter", "Anthropic"]
    assert wire.sent == ["/v1/messages", "/api/v1/key"]
    assert_clean(message, out)


# ---------- a key in the wrong slot ----------

@pytest.mark.parametrize(("lines", "line"), [
    ((f"OPENROUTER_API_KEY={FAKE_A}",),
     "OPENROUTER_API_KEY holds an Anthropic key (sk-ant-...): move it to ANTHROPIC_API_KEY in {}."),
    ((f"ANTHROPIC_API_KEY={FAKE_O}",),
     "ANTHROPIC_API_KEY holds an OpenRouter key (sk-or-...): move it to OPENROUTER_API_KEY in {}."),
    ((f"OPENROUTER_API_KEY={FAKE_A}", "TR_PROVIDER=anthropic"),  # the run that found this
     "OPENROUTER_API_KEY holds an Anthropic key (sk-ant-...): move it to ANTHROPIC_API_KEY in {}."),
    ((f"ANTHROPIC_API_KEY={FAKE_O}", "TR_PROVIDER=openrouter"),
     "ANTHROPIC_API_KEY holds an OpenRouter key (sk-or-...): move it to OPENROUTER_API_KEY in {}."),
])
def test_a_key_in_the_wrong_slot_is_named_before_anything_is_sent(env, wire, capsys, lines, line):
    path = env(*lines, *DATA_KEYS)
    message, out = stopped(ANALYZE, capsys)
    assert message == line.format(path) and wire.sent == []
    assert_clean(message, out)


@pytest.mark.parametrize("lines", [
    (f"OPENROUTER_API_KEY={FAKE_O}",),
    (f"ANTHROPIC_API_KEY={FAKE_A}",),
    (f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}"),
    ("OPENROUTER_API_KEY=placeholder-any-prefix",),
    ("ANTHROPIC_API_KEY=placeholder-any-prefix",),
])
def test_a_key_with_its_own_prefix_or_any_other_passes(env, lines):
    env(*lines)
    cfg = config.settings()
    assert config.wrong_slot(cfg, cfg.provider) is None
    make_provider(cfg, "champion").close()


def test_provider_selection_by_key_presence_is_unchanged_by_a_misplaced_key(env):
    env(f"OPENROUTER_API_KEY={FAKE_A}")
    assert config.settings().provider == "openrouter"
    env(f"ANTHROPIC_API_KEY={FAKE_O}")
    assert config.settings().provider == "anthropic"


@pytest.mark.parametrize("argv", [["sessions"], ["report"], ["learn"]])
def test_commands_that_use_no_model_key_still_run_with_a_misplaced_one(env, wire, capsys, argv):
    env(f"OPENROUTER_API_KEY={FAKE_A}")
    main(argv)
    out = capsys.readouterr().out
    assert out and "holds an" not in out and wire.sent == []
    assert_clean(out)


# ---------- the real `tr`, through a mock transport ----------

HOOK = '''\
"""Test-only (tests/test_model_key_auth.py): every httpx request is answered HOOK_STATUS with a body no output may
show (the public model list is 200); the ticker-day context is the recorded one. No network."""
import json
import os
from datetime import date

import httpx

from tradingresearch import analyze as an
from tradingresearch.records import IndicatorSnapshot, SourceRef


def answer(request):
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json=json.loads(os.environ["HOOK_MODELS"]))
    return httpx.Response(int(os.environ["HOOK_STATUS"]), json={"error": {"message": os.environ["HOOK_BODY"]}})


original = httpx.Client.__init__


def init(self, *args, **kwargs):
    original(self, *args, **(kwargs | {"transport": httpx.MockTransport(answer)}))


def gather(*args):
    raw = json.loads(open(os.environ["HOOK_CONTEXT"]).read())
    return an.Context(raw["ticker"], date.fromisoformat(raw["session"]),
                      IndicatorSnapshot.model_validate_json(json.dumps(raw["snapshot"])),
                      [SourceRef.model_validate_json(json.dumps(s)) for s in raw["sources"]],
                      [an.Row(**r) for r in raw["rows"]])


httpx.Client.__init__ = init
an.gather = gather
'''


def real_tr(tmp_path: Path, key: str, argv: list[str], status: int = 401) -> subprocess.CompletedProcess:
    """`tr argv` as a shell runs it, with `sitecustomize` putting the mock transport under httpx."""
    hook = tmp_path / "hook"
    hook.mkdir(exist_ok=True)
    (hook / "sitecustomize.py").write_text(HOOK)
    path = tmp_path / "tr.env"
    path.write_text("".join(f"{line}\n" for line in (key, *DATA_KEYS)))
    env = {name: value for name, value in os.environ.items() if not name.startswith(("TR_", "PYTHON"))}
    env |= {"TR_ENV_FILE": str(path), "TR_DATA_DIR": str(tmp_path / "data"), "TR_LEDGER": str(tmp_path / "l.jsonl"),
            "TR_SEC_USER_AGENT": "tests placeholder@example.com", "PYTHONPATH": str(hook),
            "HOOK_STATUS": str(status), "HOOK_BODY": BODY, "HOOK_MODELS": json.dumps(MODELS),
            "HOOK_CONTEXT": str(CONTEXT)}
    return subprocess.run([Path(sys.executable).with_name("tr"), *argv], env=env, capture_output=True, text=True,
                          timeout=120)


@pytest.mark.parametrize(("provider", "key"), [("OpenRouter", f"OPENROUTER_API_KEY={FAKE_O}"),
                                               ("Anthropic", f"ANTHROPIC_API_KEY={FAKE_A}")])
@pytest.mark.parametrize("command", ["usage", "analyze", "exp run"])
def test_the_real_tr_ends_a_refused_key_on_its_line(tmp_path, provider, key, command):
    experiment = tmp_path / "refused.toml"
    experiment.write_text(EXPERIMENT)
    argv = {"usage": ["usage"], "analyze": ANALYZE, "exp run": ["exp", "run", str(experiment)]}[command]
    done = real_tr(tmp_path, key, argv)
    if command == "usage" and provider == "Anthropic":  # nothing to refuse: Anthropic has no key read
        assert done.returncode == 0 and "console.anthropic.com" in done.stdout
    else:
        assert done.returncode == 1
        assert done.stderr == refused(provider, 401, tmp_path / "tr.env") + "\n"
    assert_clean(done.stdout, done.stderr)
