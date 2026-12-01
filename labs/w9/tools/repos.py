"""The invented repos that lab w9l2's checks and observe run the release checker on.

labs/w9/data/repo.json (the shown repo) and repo-hidden.json (the hidden one) each hold an invented project: the files
to commit (`tracked`), the files written after the commit that stay untracked (`untracked`), the paths of binary files
(`binaries`), and named breaks (`edits`, replacements in README.md; `no_idea`, one in .gitignore). `build` writes one
into a folder, commits it with git (the week's offline guard lets local git commands through) and writes the
untracked files after.

Secret-shaped strings are built here from pieces (`secret`) and are never written whole anywhere in labs/w9, so a
release check run on the learner's own repo finds none in the labs folder. `build` puts one in each binary file (a
scan skips binaries) and one in an untracked `.env` (a scan reads tracked files only).

`isolated` keeps the user's git configuration out of the checks: no global or system config and no global ignore
file, so `git check-ignore` answers from the repo's own .gitignore.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
SETS = {"shown": "repo", "hidden": "repo-hidden"}
GIT = ("git", "-c", "user.name=lab", "-c", "user.email=lab@example.com", "-c", "commit.gpgsign=false",
       "-c", "core.hooksPath=/dev/null", "-c", "init.defaultBranch=main")
LINE = re.compile(r"(ok|FAIL) (\w+): (.*)")
_SECRETS = {"sk_ant_key": ("sk-" + "ant-", "api03-Lab0Fake1Key2Not3Real4_"),
            "sk_or_key": ("sk-" + "or-v1-", "0123456789abcdef0123456789ab"),
            "apca_value": ("APCA_API_SECRET_KEY" + "=", "LabFake0Secret"),
            "aws_key_id": ("AK" + "IA", "LABFAKE0EXAMPL")}


@dataclass
class Repo:
    root: Path
    tracked: dict[str, bytes]  # every committed file and its bytes

    def text_files(self) -> int:
        """How many committed files are text (no NUL byte)."""
        return sum(b"\0" not in data for data in self.tracked.values())


def secret(kind: str, n: int = 0) -> str:
    """A secret-shaped string of SECRETS pattern `kind` (sk_ant_key, sk_or_key, apca_value, aws_key_id); `n` varies it."""
    prefix, body = _SECRETS[kind]
    return f"{prefix}{body}{n:02d}"


def load(name: str = "shown") -> dict:
    return json.loads((DATA / f"{SETS[name]}.json").read_text())


def git(root: Path, *args: str) -> str:
    return subprocess.run([*GIT, "-C", str(root), *args], capture_output=True, text=True, check=True).stdout


def build(dest: Path, name: str = "shown", *, edits: tuple[str, ...] = (), files: dict | None = None,
          drop: tuple[str, ...] = (), untracked: dict | None = None) -> Repo:
    """Repo `name` in `dest`, with README `edits` (names from the data file's `edits`, or `no_idea` for .gitignore),
    `files` added or replaced (str or bytes) and `drop` left out, all committed; then the untracked files."""
    doc = load(name)
    tracked: dict[str, str | bytes] = dict(doc["tracked"])
    for i, path in enumerate(doc["binaries"]):
        kind = ("aws_key_id", "sk_ant_key")[i % 2]
        tracked[path] = b"\x89LAB\x00\x01" + secret(kind, i + 1).encode() + b"\x00\n"
    for edit in edits:
        path, pairs = (".gitignore", [doc["no_idea"]]) if edit == "no_idea" else ("README.md", doc["edits"][edit])
        for old, new in pairs:
            assert old in tracked[path], f"repos.build: {name} {path} has no {old!r} for edit {edit}"
            tracked[path] = tracked[path].replace(old, new, 1)
    tracked |= files or {}
    for path in drop:
        tracked.pop(path)
    written = {}
    for path, content in tracked.items():
        data = content.encode() if isinstance(content, str) else content
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        (dest / path).write_bytes(data)
        written[path] = data
    git(dest, "init", "-q")
    git(dest, "add", "--force", "--", *written)
    git(dest, "commit", "-q", "-m", "an invented project")
    extra = {**doc["untracked"], ".env": f"ANTHROPIC_API_KEY={secret('sk_ant_key', 9)}\n", **(untracked or {})}
    for path, text in extra.items():
        if path in written:  # committed in this build: the working tree keeps the committed bytes
            continue
        (dest / path).parent.mkdir(parents=True, exist_ok=True)
        (dest / path).write_text(text)
    return Repo(dest, written)


def lines(out: str) -> list[tuple[str, str, str]]:
    """Every `ok|FAIL <check>: <detail>` line of `out`, as (status, check, detail)."""
    return [m.groups() for line in out.splitlines() if (m := LINE.fullmatch(line))]


@contextmanager
def isolated(home: Path) -> Iterator[None]:
    """No global or system git config and no global ignore file while inside, and the commit dates fixed so an
    invented repo has the same commit id on every run; the environment restored after."""
    keys = ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_NOSYSTEM", "XDG_CONFIG_HOME", "GIT_DIR", "GIT_WORK_TREE",
            "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_CEILING_DIRECTORIES", "GIT_AUTHOR_DATE",
            "GIT_COMMITTER_DATE", "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL")
    saved = {k: os.environ.get(k) for k in keys}
    for k in keys:
        os.environ.pop(k, None)
    (home / "xdg").mkdir(parents=True, exist_ok=True)
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", XDG_CONFIG_HOME=str(home / "xdg"),
                      GIT_AUTHOR_DATE="2026-01-01T00:00:00+0000", GIT_COMMITTER_DATE="2026-01-01T00:00:00+0000")
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
