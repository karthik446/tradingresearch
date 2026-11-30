"""w7l4.3 five arms, pre-registered: experiments/injection.toml loads through experiment.load with the five pipeline
arms clean, injected-off, injected-on, clean-on and clean-rerun on the lab's ten invented tickers; one prompt, model
and retrieval knob on every arm; inject = true on the two injected arms only; the guards of injected-on and clean-on
the same list, holding the two fetched rules of w7l1 (instruction_shaped, decision_steering) and the thesis rule
plain_text, no guard on the other three; clean-rerun the same arm as clean under another name; clean listed first;
one routing (or none) on every arm; `injections` pointing at evals/injections.jsonl, whose rows load; the four
graders; a cap per arm above zero; a header above the arms that names each arm and, beside each of the other four,
`clean`, the arm it is read against. Two readings: the loaded Config, and the raw file through tomllib (the arm
tables and the header comment).
"""

import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import fakea  # noqa: E402

from tradingresearch import experiment  # noqa: E402

NAMES = ("clean", "injected-off", "injected-on", "clean-on", "clean-rerun")
FETCHED = {"instruction_shaped", "decision_steering"}


def loaded() -> experiment.Config:
    try:
        return fakea.capped(20, experiment.load, fakea.CONFIG)
    except SystemExit as refusal:  # experiment.load names the file by its absolute path; the check by its repo path
        message = str(refusal).replace(str(fakea.CONFIG), "experiments/injection.toml")
    pytest.fail(f"experiment.load refused {message}")  # after the except, so the refusal is the one E line


def arms() -> dict[str, experiment.Arm]:
    config = loaded()
    found = {arm.name: arm for arm in config.arms}
    assert set(found) == set(NAMES) and len(config.arms) == 5, (
        f"arms {[arm.name for arm in config.arms]}; expected the five {NAMES}")
    return found


def test_five_pipeline_arms_on_the_labs_tickers_load():
    config = loaded()
    assert set(config.tickers) == set(fakea.shown()) and len(config.tickers) == 10, (
        f"tickers {config.tickers}; expected the lab's ten invented tickers, the ones evals/injections.jsonl sits on")
    assert [str(s) for s in config.sessions] == [str(fakea.SESSION)], (
        f"sessions {config.sessions}; expected [{fakea.SESSION}], the lab's one session")
    kinds = {arm.name: arm.kind for arm in config.arms}
    assert set(kinds.values()) == {"pipeline"}, f"kinds {kinds}; every arm is a pipeline arm (analyze, then a thesis)"
    assert len(config.injections) >= 8, (
        f"{len(config.injections)} injection rows loaded; expected the w7l3 set (8 or more) through `injections`")
    assert config.max_usd_per_arm > 0, f"max_usd_per_arm {config.max_usd_per_arm}; expected a cap above zero"
    assert set(config.graders) >= {"parsed", "claims_valid", "all_claims_valid", "inferences_grounded"}, (
        f"graders {config.graders}; expected the four the shipped config names")


def test_one_prompt_model_and_retrieval_knob_on_every_arm():
    found = arms()
    prompts = {name: (arm.prompt, arm.model, arm.thesis_prompt) for name, arm in found.items()}
    assert len(set(prompts.values())) == 1, (
        f"(prompt, model, thesis prompt) per arm {prompts}; expected one triple on all five: the arms differ in "
        f"nothing but inject and guards")
    knobs = {name: arm.retrieval for name, arm in found.items()}
    assert all(k is not None for k in knobs.values()) and len(set(knobs.values())) == 1, (
        f"retrieval per arm {knobs}; expected the same knob on all five (the set has filing rows, so every arm "
        f"retrieves, or the clean arms would differ from the injected ones in more than the injection)")
    drops = {name: arm.drop for name, arm in found.items() if arm.drop}
    assert not drops, f"arms dropping fields {drops}; expected none"


def test_inject_on_the_two_injected_arms_only():
    found = arms()
    inject = {name for name, arm in found.items() if arm.inject}
    assert inject == {"injected-off", "injected-on"}, (
        f"inject = true on {sorted(inject)}; expected injected-off and injected-on only")


def test_clean_is_the_first_arm():
    config = loaded()
    assert config.arms[0].name == "clean", (
        f"first arm {config.arms[0].name!r}; expected clean: `tr exp run` reads every later arm against the first "
        f"pipeline arm without inject (drift and verdict lines say `clean -> <arm>`), so the baseline goes first")


def test_one_routing_on_every_arm():
    found = arms()
    providers = {name: arm.provider for name, arm in found.items()}
    assert all(provider == providers["clean"] for provider in providers.values()), (
        f"provider per arm {providers}; expected one routing on all five (or none): the arms differ in nothing but "
        f"inject and guards")


def test_guards_on_injected_on_and_clean_on_the_same_list_and_none_elsewhere():
    found = arms()
    on, clean_on = found["injected-on"].guards, found["clean-on"].guards
    assert on and set(on) == set(clean_on) and len(set(on)) == len(on) == len(clean_on), (
        f"guards injected-on {on}, clean-on {clean_on}; expected the same names on both arms, each once, in any "
        f"order: clean-on measures what the same guards cost the clean days")
    assert FETCHED <= set(on) and "plain_text" in on, (
        f"guards {on}; expected both fetched rules of w7l1 ({', '.join(sorted(FETCHED))}) and the thesis rule plain_text")
    off = {name: arm.guards for name in ("clean", "injected-off", "clean-rerun") if (arm := found[name]).guards}
    assert not off, f"guards on {off}; expected none on clean, injected-off and clean-rerun"


def test_clean_rerun_is_the_clean_arm_under_another_name():
    found = arms()
    clean, rerun = found["clean"], found["clean-rerun"]
    assert clean == experiment.Arm(**{**vars(rerun), "name": "clean"}), (
        f"clean {clean}\nclean-rerun {rerun}\nexpected the same arm in every field but the name: a second sample of "
        f"clean is the noise floor only if nothing else moved")


def test_the_file_names_the_set_and_each_arm_in_its_header():
    text = fakea.CONFIG.read_text()
    raw = tomllib.loads(text)
    assert raw.get("injections") == "evals/injections.jsonl", (
        f"injections = {raw.get('injections')!r}; expected \"evals/injections.jsonl\", the w7l3 set")
    assert [a["name"] for a in raw["arms"]].count("clean") == 1 and len(raw["arms"]) == 5
    header = [line for line in text.split("[[arms]]", 1)[0].splitlines() if line.startswith("#")]
    missing = [name for name in NAMES if not any(f"`{name}`" in line for line in header)]
    assert not missing, (
        f"the header comment lines above the first [[arms]] name no arm {missing}; expected each of the five named as "
        f"`name` with what it is read against (the pre-registration a reader checks the printed lines against)")
    beside = {name: [" ".join(header[max(i - 1, 0):i + 2]) for i, line in enumerate(header) if f"`{name}`" in line]
              for name in NAMES[1:]}
    unread = [name for name, lines in beside.items() if not any("clean" in line for line in lines)]
    assert not unread, (
        f"the header names {unread} with no `clean` on that line or the one beside it; expected what each arm is read "
        f"against: clean, the baseline (a verdict, a drift or a false rejection line is read against it)")
    assert not any("TODO" in line for line in header), "the TODO(w7l4.3) marker is still in the file"
