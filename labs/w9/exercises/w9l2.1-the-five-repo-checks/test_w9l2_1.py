"""w9l2.1 the five repo checks: check_license, check_readme_licences, check_disclaimer, check_gitignore and
check_tracked_data in ci/release_check.py, each returning (ok, detail), which the shipped `main` prints as one
`ok|FAIL <check>: <detail>` line.

Each case builds an invented repo with git in pytest's tmp_path (labs/w9/tools/repos.py: the shown repo of
data/repo.json or the hidden one of data/repo-hidden.json), breaks one thing and runs your
`release_check.main([], root=<repo>)`. Only the lines of these five checks are read, so the checks a later exercise
registers do not change the verdict here.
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

FIVE = ("license", "readme_licences", "disclaimer", "gitignore", "tracked_data")
SETS = ("shown", "hidden")
OK = {
    "license": "LICENSE is the MIT licence",
    "readme_licences": "README.md names MIT (code), CC BY-NC 4.0 (guide text), CDLA-Permissive-2.0 (dataset)",
    "disclaimer": "README.md carries a `not financial advice` paragraph",
    "gitignore": ".gitignore covers data/x.db, data-dev/x, .env, .idea/x, data/traces/x",
    "tracked_data": "no tracked .env, data/ or data-dev/ file",
}
IGNORED = ("data/x.db", "data-dev/x", ".env", ".idea/x", "data/traces/x")


@pytest.fixture(autouse=True)
def plain_git(tmp_path):
    with repos.isolated(tmp_path / "home"):
        yield


def verdicts(capsys, repo: repos.Repo, label: str) -> dict[str, tuple[str, str]]:
    """{check: (status, detail)} for the five checks, each printed exactly once."""
    capsys.readouterr()
    code = release_check.main([], root=repo.root)
    out = capsys.readouterr().out
    seen: dict[str, list[tuple[str, str]]] = {}
    for status, name, detail in repos.lines(out):
        seen.setdefault(name, []).append((status, detail))
    for name in FIVE:
        assert len(seen.get(name, [])) == 1, (f"{label}: expected one `ok|FAIL {name}: <detail>` line, got "
                                              f"{len(seen.get(name, []))}; the output was:\n{out}")
    failed = any(status == "FAIL" for found in seen.values() for status, _ in found)
    assert code == (1 if failed else 0), f"{label}: exit status {code} with {'a' if failed else 'no'} FAIL line"
    return {name: seen[name][0] for name in FIVE}


def only(got: dict[str, tuple[str, str]], failing: tuple[str, ...], label: str) -> None:
    """Exactly the checks in `failing` print FAIL; the others print ok."""
    for name in FIVE:
        status, detail = got[name]
        if name in failing:
            assert status == "FAIL", f"{label}: printed `ok {name}: {detail}`; this repo must fail {name}"
        else:
            assert status == "ok", (f"{label}: printed `FAIL {name}: {detail}`; only {', '.join(failing)} should "
                                    f"fail on this repo, {name} has nothing wrong")


@pytest.mark.parametrize("name", SETS)
def test_a_complete_repo_passes_all_five(tmp_path, capsys, name):
    label = (f"{name} repo, complete (MIT LICENSE, every licence and the disclaimer in README.md, .gitignore "
             f"covering every path, data/ and .env present but untracked)")
    got = verdicts(capsys, repos.build(tmp_path / "repo", name), label)
    only(got, (), label)
    for check, (_, detail) in got.items():
        assert detail == OK[check], f"{label}: the ok detail of {check} is {detail!r}, not the page's ok line"


LICENSES = {
    "no LICENSE file": None,
    "a LICENSE that starts `Apache License` and names the MIT License only further down":
        "Apache License\nVersion 2.0\n\nThe vendored parser keeps its MIT License.\n",
    "a LICENSE that starts `Mozilla Public License`": "Mozilla Public License Version 2.0\n",
    "a LICENSE that starts `MIT Licence`, not `MIT License`": "MIT Licence\n\nCopyright (c) 2027 Fakeco\n",
}


@pytest.mark.parametrize("case", LICENSES)
@pytest.mark.parametrize("name", SETS)
def test_license_fails_unless_it_starts_mit_license(tmp_path, capsys, name, case):
    text = LICENSES[case]
    repo = repos.build(tmp_path / "repo", name, drop=("LICENSE",) if text is None else (),
                       files={} if text is None else {"LICENSE": text})
    label = f"{name} repo, {case}"
    got = verdicts(capsys, repo, label)
    only(got, ("license",), label)
    assert "LICENSE" in got["license"][1], f"{label}: the FAIL detail {got['license'][1]!r} does not name LICENSE"


MISSING = {  # edit: (the licence the README no longer names, how it reads instead)
    "no_mit": ("MIT", "without `MIT`"),
    "no_cc": ("CC BY-NC 4.0", "without `CC BY-NC 4.0`"),
    "no_cdla": ("CDLA-Permissive-2.0", "without `CDLA-Permissive-2.0`"),
    "cc_variant": ("CC BY-NC 4.0", "with `CC BY-NC-SA 4.0`, another licence, for the guide text"),
    "cc_older": ("CC BY-NC 4.0", "with `CC BY-NC 3.0`, an older version, for the guide text"),
    "cdla_older": ("CDLA-Permissive-2.0", "with `CDLA-Permissive-1.0`, an older version, for the data"),
}
SAID = {"MIT": r"\bMIT\b", "CC BY-NC 4.0": r"CC BY-NC 4\.0", "CDLA-Permissive-2.0": r"CDLA-Permissive-2\.0"}


@pytest.mark.parametrize("edit", MISSING)
@pytest.mark.parametrize("name", SETS)
def test_readme_licences_names_the_one_missing(tmp_path, capsys, name, edit):
    gone, how = MISSING[edit]
    label = f"{name} repo, README.md {how} (the other two licences still named)"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, edits=(edit,)), label)
    only(got, ("readme_licences",), label)
    detail = got["readme_licences"][1]
    assert re.search(SAID[gone], detail), f"{label}: the FAIL detail {detail!r} does not name {gone}"
    named = [other for other in SAID if other != gone and re.search(SAID[other], detail)]
    assert not named, f"{label}: the FAIL detail {detail!r} also names {', '.join(named)}, which the README has"


@pytest.mark.parametrize("name", SETS)
def test_a_missing_readme_fails_both_readme_checks(tmp_path, capsys, name):
    label = f"{name} repo, no README.md"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, drop=("README.md",)), label)
    only(got, ("readme_licences", "disclaimer"), label)
    for check in ("readme_licences", "disclaimer"):
        assert "README.md" in got[check][1], f"{label}: the FAIL detail {got[check][1]!r} does not name README.md"


DISCLAIMERS = {"no_disclaimer": "README.md with no paragraph saying `not financial advice`",
               "advice_without_not": "README.md whose disclaimer says `financial advice`, the `not` gone",
               "advice_with_not_elsewhere": "README.md whose disclaimer says `financial advice`, a `not` later in "
                                            "the paragraph",
               "advice_with_not_before": "README.md whose disclaimer says `financial advice`, a `not` earlier in "
                                         "the paragraph",
               "advice_with_not_just": "README.md whose disclaimer says `financial advice`, with the `not` just before "
                                       "the phrase (`not just financial advice`)"}


@pytest.mark.parametrize("edit", DISCLAIMERS)
@pytest.mark.parametrize("name", SETS)
def test_disclaimer_fails_without_the_phrase(tmp_path, capsys, name, edit):
    label = f"{name} repo, {DISCLAIMERS[edit]}"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, edits=(edit,)), label)
    only(got, ("disclaimer",), label)
    assert "not financial advice" in got["disclaimer"][1].lower(), (
        f"{label}: the FAIL detail {got['disclaimer'][1]!r} does not name the phrase it looked for")


GITIGNORES = {
    "a .gitignore without the editor folder's line": ("no_idea", None, {".idea/x"}),
    "a .gitignore that ignores data/* but takes data/traces/ back with `!data/traces/`":
        (None, "data/*\n!data/traces/\ndata-dev/\n.env\n.idea/\n", {"data/traces/x"}),
    "an empty .gitignore": (None, "", set(IGNORED)),
    "no .gitignore file": (None, False, set(IGNORED)),
}


@pytest.mark.parametrize("case", GITIGNORES)
@pytest.mark.parametrize("name", SETS)
def test_gitignore_names_every_path_it_does_not_cover(tmp_path, capsys, name, case):
    edit, text, uncovered = GITIGNORES[case]
    repo = repos.build(tmp_path / "repo", name, edits=(edit,) if edit else (),
                       files={".gitignore": text} if isinstance(text, str) else {},
                       drop=(".gitignore",) if text is False else ())
    label = f"{name} repo, {case}"
    got = verdicts(capsys, repo, label)
    only(got, ("gitignore",), label)
    detail = got["gitignore"][1]
    unnamed = [p for p in IGNORED if p in uncovered and p not in detail]
    assert not unnamed, f"{label}: the FAIL detail {detail!r} does not name {', '.join(unnamed)}, which git does not ignore"
    covered = [p for p in IGNORED if p not in uncovered and p in detail]
    assert not covered, f"{label}: the FAIL detail {detail!r} names {', '.join(covered)}, which git ignores"


TRACKED = {
    "data/journal.db and deploy/.env committed": {"data/journal.db": "a journal\n", "deploy/.env": "TR_PROVIDER=x\n"},
    ".env committed (it is also listed in .gitignore)": {".env": "TR_PROVIDER=x\n"},
    "data/café.db committed (a name git quotes unless asked not to)": {"data/café.db": "a journal\n"},
}


@pytest.mark.parametrize("name", SETS)
def test_tracked_data_prints_the_chapter_line(tmp_path, capsys, name):
    label = f"{name} repo, data-dev/x committed"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, files={"data-dev/x": "scratch\n"}), label)
    only(got, ("tracked_data",), label)
    line = f"FAIL tracked_data: {got['tracked_data'][1]}"
    assert line == "FAIL tracked_data: tracked private files: data-dev/x", (
        f"{label}: printed {line!r}, not the line the page prints for this repo")


@pytest.mark.parametrize("case", TRACKED)
@pytest.mark.parametrize("name", SETS)
def test_tracked_data_names_every_committed_private_file(tmp_path, capsys, name, case):
    label = f"{name} repo, {case}"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, files=TRACKED[case]), label)
    only(got, ("tracked_data",), label)
    detail = got["tracked_data"][1]
    unnamed = [p for p in TRACKED[case] if p not in detail]
    assert not unnamed, f"{label}: the FAIL detail {detail!r} does not name {', '.join(unnamed)}"


@pytest.mark.parametrize("name", SETS)
def test_tracked_data_names_at_most_shown_files(tmp_path, capsys, name):
    files = {f"data/day-{i:02d}.csv": "day\n" for i in range(1, 13)}
    label = f"{name} repo, 12 files under data/ committed"
    got = verdicts(capsys, repos.build(tmp_path / "repo", name, files=files), label)
    only(got, ("tracked_data",), label)
    named = len(re.findall(r"data/day-\d\d\.csv", got["tracked_data"][1]))
    assert 1 <= named <= release_check.SHOWN, (
        f"{label}: the FAIL detail names {named} of them; it names at most SHOWN ({release_check.SHOWN}) and "
        f"counts the rest")
