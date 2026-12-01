"""w9l2.2 secrets and the reader setup: check_secrets and check_readme_setup in ci/release_check.py, registered in
CHECKS after the five repo checks of w9l2.1.

Each case builds an invented git repo in pytest's tmp_path (labs/w9/tools/repos.py: the shown repo of data/repo.json
or the hidden one of data/repo-hidden.json), breaks one thing and runs your `release_check.main([], root=<repo>)`.
Every complete repo also holds secret-shaped strings where a scan must not look: in an untracked .env and in binary
files, one of them with no suffix. The secret-shaped strings are built by repos.secret from pieces, so none is written
whole in labs/.
"""

import re
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "tools"))
sys.path.insert(0, str(HERE.parents[4] / "ci"))
import release_check  # noqa: E402
import repos  # noqa: E402

SEVEN = ("license", "readme_licences", "disclaimer", "gitignore", "tracked_data", "secrets", "readme_setup")
SETS = ("shown", "hidden")
KINDS = ("sk_ant_key", "sk_or_key", "apca_value", "aws_key_id")
SETUP_OK = ("README.md has Reference architecture and Reader setup (ANTHROPIC_API_KEY, APCA_API_KEY_ID, US-only)")


@pytest.fixture(autouse=True)
def plain_git(tmp_path):
    with repos.isolated(tmp_path / "home"):
        yield


def run(capsys, repo: repos.Repo, label: str) -> tuple[dict[str, tuple[str, str]], str]:
    """({check: (status, detail)} for the seven checks, each printed once; everything printed to stdout and stderr)."""
    capsys.readouterr()
    code = release_check.main([], root=repo.root)
    out, err = capsys.readouterr()
    seen: dict[str, list[tuple[str, str]]] = {}
    for status, name, detail in repos.lines(out):
        seen.setdefault(name, []).append((status, detail))
    for name in SEVEN:
        assert len(seen.get(name, [])) == 1, (f"{label}: expected one `ok|FAIL {name}: <detail>` line, got "
                                              f"{len(seen.get(name, []))}; the output was:\n{out}")
    failed = any(status == "FAIL" for found in seen.values() for status, _ in found)
    assert code == (1 if failed else 0), f"{label}: exit status {code} with {'a' if failed else 'no'} FAIL line"
    return {name: seen[name][0] for name in SEVEN}, out + err


def only(got: dict[str, tuple[str, str]], failing: tuple[str, ...], label: str) -> None:
    for name in SEVEN:
        status, detail = got[name]
        if name in failing:
            assert status == "FAIL", f"{label}: printed `ok {name}: {detail}`; this repo must fail {name}"
        else:
            assert status == "ok", (f"{label}: printed `FAIL {name}: {detail}`; only {', '.join(failing)} should "
                                    f"fail on this repo, {name} has nothing wrong")


def with_lines(*lines: str) -> str:
    return "".join(f"{line}\n" for line in lines)


@pytest.mark.parametrize("name", SETS)
def test_a_complete_repo_passes_both_new_checks(tmp_path, capsys, name):
    label = (f"{name} repo, complete (secret-shaped strings only in the untracked .env and in binary files, bare "
             f"key prefixes in a doc, a placeholder APCA_API_KEY_ID=not-a-real-id, the reader setup under a subsection)")
    repo = repos.build(tmp_path / "repo", name)
    got, _ = run(capsys, repo, label)
    only(got, (), label)
    want = f"no secret-shaped string in {repo.text_files()} tracked text files"
    assert got["secrets"][1] == want, f"{label}: the secrets ok detail is {got['secrets'][1]!r}, not {want!r}"
    assert got["readme_setup"][1] == SETUP_OK, f"{label}: the readme_setup ok detail is {got['readme_setup'][1]!r}"


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", SETS)
def test_a_secret_is_named_by_file_line_and_pattern_never_shown(tmp_path, capsys, name, kind):
    value = repos.secret(kind, 3)
    repo = repos.build(tmp_path / "repo", name,
                       files={"src/fakeco/settings.py": with_lines('"""Settings."""', "", f'KEY = "{value}"')})
    label = f"{name} repo, a {kind} string committed on line 3 of src/fakeco/settings.py"
    got, printed = run(capsys, repo, label)
    assert value not in printed, f"{label}: the secret-shaped string itself was printed; name its place, never it"
    only(got, ("secrets",), label)
    where = f"src/fakeco/settings.py:3 ({kind})"
    assert where in got["secrets"][1], f"{label}: the FAIL detail {got['secrets'][1]!r} does not name {where}"


HITS = {
    "three strings in two files": ({"src/fakeco/settings.py": with_lines("a = 1", f"K = '{repos.secret('sk_or_key', 1)}'",
                                                                         "b = 2", f"S = '{repos.secret('apca_value', 2)}'"),
                                    "docs/setup.md": with_lines(f"export {repos.secret('apca_value', 4)}")},
                                   ["src/fakeco/settings.py:2 (sk_or_key)", "src/fakeco/settings.py:4 (apca_value)",
                                    "docs/setup.md:1 (apca_value)"]),
    "one in a file with an accented name": ({"notes/clés.md": with_lines("# Notes", repos.secret("sk_or_key", 5))},
                                            ["notes/clés.md:2 (sk_or_key)"]),
    "one on line 2 of a Latin-1 text file": ({"docs/old-notes.txt": b"caf\xe9 notes\nkey " +
                                              repos.secret("aws_key_id", 6).encode() + b"\n"},
                                             ["docs/old-notes.txt:2 (aws_key_id)"]),
}


@pytest.mark.parametrize("case", HITS)
@pytest.mark.parametrize("name", SETS)
def test_every_secret_shaped_string_is_named(tmp_path, capsys, name, case):
    files, wanted = HITS[case]
    label = f"{name} repo, {case} committed"
    got, _ = run(capsys, repos.build(tmp_path / "repo", name, files=files), label)
    only(got, ("secrets",), label)
    unnamed = [w for w in wanted if w not in got["secrets"][1]]
    assert not unnamed, f"{label}: the FAIL detail {got['secrets'][1]!r} does not name {', '.join(unnamed)}"


@pytest.mark.parametrize("name", SETS)
def test_at_most_shown_secrets_are_named(tmp_path, capsys, name):
    text = with_lines(*(f"k{i} = '{repos.secret('sk_ant_key', i)}'" for i in range(12)))
    label = f"{name} repo, 12 secret-shaped strings committed in src/fakeco/keys.py"
    got, _ = run(capsys, repos.build(tmp_path / "repo", name, files={"src/fakeco/keys.py": text}), label)
    only(got, ("secrets",), label)
    named = len(re.findall(r"src/fakeco/keys\.py:\d+", got["secrets"][1]))
    assert 1 <= named <= release_check.SHOWN, (
        f"{label}: the FAIL detail names {named} of them; it names at most SHOWN ({release_check.SHOWN})")


SETUP = {
    "no_architecture": ("the Reference architecture heading renamed to Architecture", "reference architecture"),
    "setup_heading_in_fence_only": ("the reader setup heading only inside a code fence", "reader setup"),
    "us_only_misspelt": ("`US only` for `US-only` in the reader setup", "US-only"),
    "apca_in_a_later_section": ("APCA_API_KEY_ID moved out of the reader setup into a later section", "APCA_API_KEY_ID"),
    "apca_under_the_architecture": ("APCA_API_KEY_ID moved out of the reader setup's subsection into the top-level "
                                    "section after it", "APCA_API_KEY_ID"),
    "apca_in_the_sibling_section": ("APCA_API_KEY_ID moved out of the reader setup into the next section at its "
                                    "level", "APCA_API_KEY_ID"),
}


@pytest.mark.parametrize(("name", "edit"), [(n, e) for n in SETS for e in SETUP if e in repos.load(n)["edits"]])
def test_readme_setup_names_what_is_missing(tmp_path, capsys, name, edit):
    case, gone = SETUP[edit]
    label = f"{name} repo, {case}"
    got, _ = run(capsys, repos.build(tmp_path / "repo", name, edits=(edit,)), label)
    only(got, ("readme_setup",), label)
    detail = got["readme_setup"][1]
    assert gone.lower() in detail.lower(), f"{label}: the FAIL detail {detail!r} does not name {gone}"
    present = [w for w in release_check.READER_SETUP if w != gone and w in detail]
    assert not present, f"{label}: the FAIL detail {detail!r} names {', '.join(present)}, which the setup has"


@pytest.mark.parametrize("name", SETS)
def test_readme_setup_fails_without_a_readme(tmp_path, capsys, name):
    label = f"{name} repo, no README.md"
    got, _ = run(capsys, repos.build(tmp_path / "repo", name, drop=("README.md",)), label)
    only(got, ("readme_licences", "disclaimer", "readme_setup"), label)
    assert "README.md" in got["readme_setup"][1], f"{label}: the FAIL detail {got['readme_setup'][1]!r} does not name README.md"
