"""Which provider the keys pick, the one message a command that needs a model key prints when there is none, and
`tr usage` with only an Anthropic key. Fake keys in a tmp env file (`TR_ENV_FILE`); no network, no model call."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from tradingresearch import config
from tradingresearch.cli import main
from tradingresearch.commands import grade as grade_cmd
from tradingresearch.providers import check_models, make_provider

FIRST = ("No model API key found. Add OPENROUTER_API_KEY or ANTHROPIC_API_KEY to {}. That file is git-ignored and "
         "never committed.")
USAGE_RUNS = Path(__file__).parent / "fixtures" / "usage"
FAKE_A, FAKE_O = "sk-ant-FAKEA", "sk-or-FAKEO"


@pytest.fixture
def env(monkeypatch, tmp_path):
    """Write the env file `tr` reads; the data dir is a tmp one."""
    path = tmp_path / "tr.env"
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("TR_ENV_FILE", str(path))

    def write(*lines: str) -> Path:
        path.write_text("".join(f"{line}\n" for line in lines))
        return path
    return write


@pytest.mark.parametrize(("lines", "provider", "given"), [
    ((f"ANTHROPIC_API_KEY={FAKE_A}",), "anthropic", False),
    ((f"OPENROUTER_API_KEY={FAKE_O}",), "openrouter", False),
    ((f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}"), "openrouter", False),
    ((), "openrouter", False),
    ((f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER="), "anthropic", False),  # empty is unset (.env.example)
    ((f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=anthropic"), "anthropic", True),
    ((f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=openrouter"), "openrouter", True),
])
def test_tr_provider_wins_else_the_keys_pick_it(env, lines, provider, given):
    env(*lines)
    cfg = config.settings()
    assert (cfg.provider, cfg.provider_set) == (provider, given)


def test_the_shell_tr_provider_wins_over_the_file_and_is_validated(env, monkeypatch):
    env(f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=anthropic")
    monkeypatch.setenv("TR_PROVIDER", "openrouter")
    assert config.settings().provider == "openrouter"
    monkeypatch.setenv("TR_PROVIDER", "openai")
    with pytest.raises(SystemExit, match="TR_PROVIDER must be one of openrouter, anthropic, not 'openai'"):
        config.settings()


def test_an_empty_shell_tr_provider_is_unset_and_does_not_hide_the_file_value(env, monkeypatch):
    env(f"OPENROUTER_API_KEY={FAKE_O}", f"ANTHROPIC_API_KEY={FAKE_A}", "TR_PROVIDER=anthropic")
    monkeypatch.setenv("TR_PROVIDER", "")
    cfg = config.settings()
    assert (cfg.provider, cfg.provider_set) == ("anthropic", True)


@pytest.mark.parametrize("argv", [["analyze", "AAPL"], ["daily"]])
def test_no_model_key_names_both_keys_the_file_and_what_works_without_one(env, argv):
    path = env()
    with pytest.raises(SystemExit) as stop:
        main(argv)
    lines = str(stop.value.code).splitlines()
    assert lines[0] == FIRST.format(path)
    assert lines[1].startswith("Needs a key: tr analyze, tr thesis, tr daily (unless --dry-run or --no-model)")
    assert lines[2].startswith("Works without one: tr sessions,") and "usage" in lines[2]
    assert lines[2].endswith("and pytest (tests marked live need keys and are deselected unless you run -m live).")
    assert lines[3] == "Either key is enough. Use TR_PROVIDER=anthropic or openrouter to choose when you have both."
    assert len(lines) == 4


def test_a_missing_env_file_gives_the_same_message(monkeypatch, tmp_path):
    monkeypatch.setenv("TR_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(SystemExit) as stop:  # conftest points TR_ENV_FILE at a file that does not exist
        main(["analyze", "AAPL"])
    assert str(stop.value.code).splitlines()[0] == FIRST.format(tmp_path / "absent.env")


def test_the_real_entry_prints_the_message_and_exits_1_without_a_traceback(tmp_path):
    path = tmp_path / "empty.env"
    path.write_text("")
    env = {name: value for name, value in os.environ.items() if not name.startswith("TR_")}
    env |= {"TR_ENV_FILE": str(path), "TR_DATA_DIR": str(tmp_path / "data"), "TR_LEDGER": str(tmp_path / "l.jsonl")}
    done = subprocess.run([Path(sys.executable).with_name("tr"), "analyze", "AAPL"], env=env, capture_output=True,
                          text=True, timeout=60)
    assert done.returncode == 1 and done.stdout == ""
    assert done.stderr.splitlines()[0] == FIRST.format(path) and len(done.stderr.splitlines()) == 4
    assert "Traceback" not in done.stderr


def test_tr_provider_anthropic_without_its_key_names_it_and_the_key_that_is_set(env):
    path = env(f"OPENROUTER_API_KEY={FAKE_O}", "TR_PROVIDER=anthropic")
    with pytest.raises(SystemExit) as stop:
        make_provider(config.settings(), "champion")
    message = str(stop.value.code)
    assert message == (f"ANTHROPIC_API_KEY is not set: add it to {path} (cp .env.example .env; see the README, "
                       "Reader setup); OPENROUTER_API_KEY is set: set TR_PROVIDER=openrouter (or leave it unset) to "
                       "use it")
    assert FAKE_O not in message


def test_a_teacher_with_only_an_anthropic_key_says_it_runs_on_openrouter_only(env):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}")
    with pytest.raises(SystemExit) as stop:
        make_provider(config.settings(), "teacher")
    assert str(stop.value.code) == (f"this step runs on OpenRouter only (it is not Claude): add OPENROUTER_API_KEY "
                                    f"to {path}")


def test_the_teacher_arm_with_only_an_anthropic_key_stops_before_any_call(env):
    env(f"ANTHROPIC_API_KEY={FAKE_A}")
    with pytest.raises(SystemExit, match="^this step runs on OpenRouter only"):
        main(["analyze", "AAPL", "--arm", "teacher", "--teacher", "deepseek/deepseek-v4-pro"])


def test_the_batch_judge_with_only_an_anthropic_key_exits_2(env, capsys):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}")
    with pytest.raises(SystemExit) as stop:
        grade_cmd.batch_key(config.settings())
    assert stop.value.code == 2
    assert capsys.readouterr().err == (f"this step runs on OpenRouter only (it is not Claude): add OPENROUTER_API_KEY "
                                       f"to {path}\n")


def test_a_non_claude_model_on_anthropic_names_the_model_and_the_key_that_can_serve_it(env):
    path = env(f"ANTHROPIC_API_KEY={FAKE_A}")
    with pytest.raises(SystemExit) as stop:
        check_models(config.settings(), "experiment", ["deepseek/deepseek-v4"])
    assert str(stop.value.code) == ("deepseek/deepseek-v4 is not a Claude model, so ANTHROPIC_API_KEY cannot serve "
                                    f"it; only OPENROUTER_API_KEY can: add it to {path}")
    with pytest.raises(SystemExit) as stop:
        check_models(config.settings(), "judge", ["openai/gpt-6-sol"])
    assert str(stop.value.code) == ("the judge openai/gpt-6-sol: this step runs on OpenRouter only (it is not Claude): "
                                    f"add OPENROUTER_API_KEY to {path}")
    env(f"ANTHROPIC_API_KEY={FAKE_A}", f"OPENROUTER_API_KEY={FAKE_O}", "TR_PROVIDER=anthropic")
    with pytest.raises(SystemExit, match="only OPENROUTER_API_KEY can, and it is set: run this with "
                                         "TR_PROVIDER=openrouter$"):
        check_models(config.settings(), "experiment", ["deepseek/deepseek-v4"])


def test_claude_models_pass_on_anthropic_with_only_its_key(env):
    env(f"ANTHROPIC_API_KEY={FAKE_A}")
    cfg = config.settings()
    check_models(cfg, "champion", ["anthropic/claude-sonnet-5.5", "anthropic/claude-haiku-5.5"])
    make_provider(cfg, "champion").close()


def test_tr_usage_with_only_an_anthropic_key_prints_anthropic_recorded_spend_and_no_balance(env, monkeypatch, capsys,
                                                                                           tmp_path):
    """Mixed providers: of run c40's two OpenRouter calls the first ($0.016444) is made an Anthropic one, and run
    10fc's call is made an Anthropic call with no recorded cost; only the Anthropic calls are summed."""
    env(f"ANTHROPIC_API_KEY={FAKE_A}")
    runs = tmp_path / "mixed" / "runs"
    runs.mkdir(parents=True)
    served = '"identity":{"provider":"openrouter"'
    mixed = (USAGE_RUNS / "runs" / "run_c40caab0968e44a3.jsonl").read_text()
    assert mixed.count(served) == 2 and mixed.index(served) < mixed.index('"cost_usd":0.016444') < mixed.index(
        served, mixed.index(served) + 1)
    (runs / "run_c40caab0968e44a3.jsonl").write_text(mixed.replace(served, '"identity":{"provider":"anthropic"', 1))
    unpriced = (USAGE_RUNS / "runs" / "run_10fc0a886ddb42a2.jsonl").read_text()
    assert unpriced.count('"cost_usd":0.017304') == 1
    (runs / "run_10fc0a886ddb42a2.jsonl").write_text(
        unpriced.replace(served, '"identity":{"provider":"anthropic"').replace('"cost_usd":0.017304', '"cost_usd":null'))
    monkeypatch.setenv("TR_DATA_DIR", str(runs.parent))
    main(["usage"])
    out = capsys.readouterr().out
    assert "OPENROUTER_API_KEY" not in out and "balance $" not in out and "left" not in out
    assert out.splitlines()[-2:] == [
        f"recorded spend $0.016444 on Anthropic under {runs}: recorded by tradingresearch (derived from token "
        "counts and the price table, not an Anthropic balance); 1 call(s) have no recorded cost (lower bound)",
        "Account balance and billed spend: console.anthropic.com (Anthropic has no balance or per-key spend endpoint "
        "for a normal API key; its usage and cost API needs an Admin key, "
        "https://platform.claude.com/docs/en/manage-claude/usage-cost-api)."]
    assert FAKE_A not in out


def test_tr_usage_recorded_spend_matches_the_table_and_omits_the_caveat_when_every_call_has_a_cost(env, monkeypatch,
                                                                                                  capsys, tmp_path):
    env(f"ANTHROPIC_API_KEY={FAKE_A}")
    runs = tmp_path / "anthropic" / "runs"
    runs.mkdir(parents=True)
    for path in (USAGE_RUNS / "runs").glob("run_*.jsonl"):
        (runs / path.name).write_text(path.read_text().replace('"identity":{"provider":"openrouter"',
                                                               '"identity":{"provider":"anthropic"'))
    monkeypatch.setenv("TR_DATA_DIR", str(runs.parent))
    main(["usage"])
    out = capsys.readouterr().out.splitlines()
    assert out[-3].startswith("total") and out[-3].endswith("$0.050546")
    assert out[-2] == (f"recorded spend $0.050546 on Anthropic under {runs}: recorded by tradingresearch (derived "
                       "from token counts and the price table, not an Anthropic balance)")
