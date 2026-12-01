"""w9l2.3 the fresh clone: check_fresh_clone in ci/release_check.py and the --fresh-clone flag of its main.

Nothing is cloned, synced or tested for real: every step goes through the module's `run(cmd, cwd, env)`, which these
tests replace with a recorder that returns a finished process (exit status and output chosen per case). `git
rev-parse HEAD` is real, on an invented git repo built in pytest's tmp_path (labs/w9/tools/repos.py).
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[2] / "tools"))
sys.path.insert(0, str(HERE.parents[4] / "ci"))
import release_check  # noqa: E402
import repos  # noqa: E402

SETS = ("shown", "hidden")
NETWORK = "fresh-clone: needs network for `uv sync --frozen`; no key and no model call"
STEPS = ("git clone", "git checkout", "uv sync", "the gate (uv run ... python ci/gate.py)", "the tests (uv run ... pytest)")


@pytest.fixture(autouse=True)
def plain_git(tmp_path):
    with repos.isolated(tmp_path / "home"):
        yield


def clone_dest(cmd: list[str], cwd: Path) -> Path | None:
    """Where `git [-C <dir>] [-c <key>=<value>] clone ... <source> <dest>` puts its clone; None for any other command."""
    rest, base = cmd[1:], cwd
    while rest[:1] in (["-C"], ["-c"]) and len(rest) > 1:
        if rest[0] == "-C":
            base = base / rest[1]
        rest = rest[2:]
    if cmd[:1] != ["git"] or rest[:1] != ["clone"] or len(rest) < 2:
        return None
    return base / rest[-1]


class Recorder:
    """Stands in for release_check.run: records each step; the step at index `fail` exits `code` with `out`/`err`.

    On the first step it also keeps what was printed before it (`early`), and where a git clone puts its clone."""

    def __init__(self, fail: int | None = None, code: int = 1, out: str = "", err: str = ""):
        self.fail, self.code, self.out, self.err = fail, code, out, err
        self.calls: list[tuple[list[str], Path, dict]] = []
        self.capsys = None
        self.early = ""
        self.clone: Path | None = None
        self.temp: Path | None = None

    def __call__(self, cmd, cwd=None, env=None):
        cmd = [str(c) for c in cmd]
        where = Path(cwd if cwd is not None else os.getcwd())
        if not self.calls:
            if self.capsys is not None:
                self.early = self.capsys.readouterr().out
            self.clone = clone_dest(cmd, where)
            if self.clone is not None:
                self.temp = self.clone if self.clone.exists() else self.clone.parent
        self.calls.append((cmd, where, dict(env if env is not None else os.environ)))
        if len(self.calls) - 1 == self.fail:
            return subprocess.CompletedProcess(cmd, self.code, self.out, self.err)
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.fixture
def setup(tmp_path, monkeypatch, capsys):
    for key in ("TR_PROVIDER", "TR_ENV_FILE", "VIRTUAL_ENV"):
        monkeypatch.setenv(key, f"lab-{key.lower()}")
    monkeypatch.setenv("LAB_MARKER", "kept")

    def make(name: str, recorder: Recorder) -> tuple[repos.Repo, str]:
        recorder.capsys = capsys
        monkeypatch.setattr(release_check, "run", recorder)
        repo = repos.build(tmp_path / "repo", name)
        return repo, repos.git(repo.root, "rev-parse", "HEAD").strip()
    return make


def fresh(capsys, rec: Recorder, root: Path, argv: list[str]) -> tuple[int, list[str], list[tuple[str, str, str]]]:
    before = dict(os.environ)
    capsys.readouterr()
    code = release_check.main(argv, root=root)
    out = rec.early + capsys.readouterr().out
    changed = sorted(k for k in before.keys() | os.environ.keys() if before.get(k) != os.environ.get(k))
    assert not changed, (f"`main({argv})` changed this process's environment ({', '.join(changed)}); the steps get "
                         f"their own environment, and the caller keeps its own")
    return code, out.splitlines(), repos.lines(out)


def same(a: Path, b: Path) -> bool:
    return a.resolve() == b.resolve()


def inside(a: Path, b: Path) -> bool:
    return a.resolve().is_relative_to(b.resolve())


@pytest.mark.parametrize("name", SETS)
def test_the_five_steps_run_in_a_temp_clone_that_is_removed(capsys, setup, name):
    rec = Recorder()
    repo, head = setup(name, rec)
    label = f"{name} repo, `--fresh-clone` with every step passing"
    code, out, found = fresh(capsys, rec, repo.root, ["--fresh-clone"])
    cmds = [c for c, _, _ in rec.calls]
    assert len(cmds) == 5, f"{label}: {len(cmds)} steps went through run, not the page's five: {cmds}"
    sources = (str(repo.root), repo.root.as_uri())
    assert rec.clone is not None and any(s in cmds[0] for s in sources), (
        f"{label}: step 1 is {cmds[0]}, not a git clone of the repo")
    clone, temp = rec.clone, rec.temp
    assert not inside(temp, repo.root), f"{label}: the clone goes to {temp}, inside the repo it checks"
    assert not same(temp, Path(tempfile.gettempdir())), f"{label}: the clone goes straight into the system temp folder"
    checkout, cwd = cmds[1], rec.calls[1][1]
    on_clone = same(cwd, clone) or ("-C" in checkout and same(Path(checkout[checkout.index("-C") + 1]), clone))
    assert checkout[0] == "git" and "checkout" in checkout, f"{label}: step 2 is {checkout}, not a git checkout"
    assert head in checkout and on_clone, f"{label}: step 2 {checkout} does not check out HEAD {head[:12]} in the clone"
    assert cmds[2][:2] == ["uv", "sync"] and "--frozen" in cmds[2], f"{label}: step 3 is {cmds[2]}, not `uv sync --frozen`"
    assert cmds[3][:2] == ["uv", "run"] and cmds[3][-2:] == ["python", "ci/gate.py"], f"{label}: step 4 is {cmds[3]}, not the gate"
    assert cmds[4][:2] == ["uv", "run"] and {"pytest", "-q", "-x"} <= set(cmds[4]), f"{label}: step 5 is {cmds[4]}"
    assert release_check.NO_INDEX_TEST in cmds[4], f"{label}: step 5 {cmds[4]} runs the retrieval-index test a clone cannot pass"
    for k in (2, 3, 4):
        cmd, cwd, env = rec.calls[k]
        assert same(cwd, clone), f"{label}: `{' '.join(cmd[:2])}` runs in {cwd}, not in the clone {clone}"
        left = [key for key in release_check.UNSET if key in env]
        assert not left, f"{label}: `{' '.join(cmd[:2])}` still sees {', '.join(left)}; a fresh reader has none of them"
        assert env.get("PATH") == os.environ["PATH"] and env.get("LAB_MARKER") == "kept", (
            f"{label}: `{' '.join(cmd[:2])}` lost the rest of the environment (PATH or another variable)")
        data = Path(env.get("TR_DATA_DIR", repo.root))
        assert inside(data, temp) and not inside(data, repo.root), (
            f"{label}: TR_DATA_DIR for `{' '.join(cmd[:2])}` is {env.get('TR_DATA_DIR')}, not a folder in the temp dir")
    assert not temp.exists(), f"{label}: the temp folder {temp} is still there after the run"
    assert out.count(NETWORK) == 1, f"{label}: the page's needs-network line is printed {out.count(NETWORK)} times"
    assert NETWORK in rec.early, (f"{label}: the needs-network line is not printed before the first step runs; a reader "
                                  f"offline should see it before the clone starts")
    fresh_lines = [d for s, n, d in found if n == "fresh_clone"]
    assert fresh_lines, f"{label}: no `ok|FAIL fresh_clone: ...` line"
    assert found[-1][1] == "fresh_clone", (f"{label}: the last check line is `{found[-1][0]} {found[-1][1]}`, not "
                                           f"fresh_clone; the slow clone runs after every other check")
    assert out.index(NETWORK) < next(i for i, line in enumerate(out) if line.startswith(("ok fresh_clone", "FAIL fresh_clone"))), (
        f"{label}: the needs-network line comes after the fresh_clone line")
    others = [i for i, line in enumerate(out) if repos.LINE.fullmatch(line) and " fresh_clone: " not in line]
    assert len(others) == 7 and others[-1] < out.index(NETWORK), (
        f"{label}: the needs-network line must come after the seven other check lines ({len(others)} printed) "
        f"and before fresh_clone; the chapter's run prints the seven other check lines first, "
        f"then the needs-network line, then fresh_clone")
    want = (f"HEAD {head[:12]} in a clean clone: uv sync --frozen, ci/gate.py and pytest -q -x pass "
            f"(the retrieval-index test is deselected)")
    assert ("ok", "fresh_clone", want) in found, f"{label}: printed {fresh_lines[0]!r}, not the page's ok line"
    assert code == 0, f"{label}: exit status {code} with every check ok"


FAILS = [  # step index, exit status, stdout, stderr; the line the FAIL detail must carry
    (0, 128, "", "Cloning...\nfatal: repository not found\n\n", "fatal: repository not found"),
    (1, 1, "", "error: pathspec did not match\n", "error: pathspec did not match"),
    (2, 2, "Resolved 40 packages\n", "error: the lockfile needs to be updated\n  \n", "error: the lockfile needs to be updated"),
    (3, 1, "gate: 2 checks\nFAIL prompt hash changed\n\n", "", "FAIL prompt hash changed"),
    (4, 1, "...F\n1 failed, 3 passed in 0.5s\n", "", "1 failed, 3 passed in 0.5s"),
]


@pytest.mark.parametrize("step", range(5), ids=[s.split(" (")[0].replace(" ", "-") for s in STEPS])
def test_a_failing_step_stops_the_run_and_names_its_last_line(capsys, setup, step):
    _, code, out, err, last = FAILS[step]
    rec = Recorder(step, code, out, err)
    repo, _ = setup("shown", rec)
    label = f"shown repo, `--fresh-clone` where {STEPS[step]} exits {code} with last output line {last!r}"
    exit_status, _, found = fresh(capsys, rec, repo.root, ["--fresh-clone"])
    assert len(rec.calls) == step + 1, f"{label}: {len(rec.calls)} steps ran; the run stops at the failing one"
    lines = [(s, d) for s, n, d in found if n == "fresh_clone"]
    assert lines and lines[0][0] == "FAIL", f"{label}: printed {lines}, not a FAIL fresh_clone line"
    detail = lines[0][1]
    cmd = rec.calls[step][0]
    for part in (" ".join(cmd[:2]), str(code), last):
        assert part in detail, f"{label}: the FAIL detail {detail!r} does not name {part!r}"
    assert rec.temp is not None and not rec.temp.exists(), f"{label}: the temp folder is still there after the failure"
    assert exit_status == 1, f"{label}: exit status {exit_status} with a FAIL line"


@pytest.mark.parametrize("name", SETS)
def test_without_the_flag_nothing_is_cloned(capsys, setup, name):
    rec = Recorder()
    repo, _ = setup(name, rec)
    label = f"{name} repo, no --fresh-clone"
    code, out, found = fresh(capsys, rec, repo.root, [])
    assert not rec.calls, f"{label}: {len(rec.calls)} fresh-clone steps ran without the flag"
    assert NETWORK not in out and all(n != "fresh_clone" for _, n, _ in found), f"{label}: printed fresh-clone lines"
    assert code == 0, f"{label}: exit status {code} with every check ok"
