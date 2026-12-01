"""The release checklist as code (REPO-PLAN Week 9, SPIKE §11): licence, README licences, disclaimer and reader
setup, the .gitignore audit, no tracked data or keys. No network, no model call, no key.

`uv run python ci/release_check.py` prints one `ok|FAIL <check>: <detail>` line per check and exits 1 on any FAIL.
`--fresh-clone` also clones HEAD into a temp dir, runs `uv sync --frozen` there (needs network), then the gate and
`pytest -q -x` (without the retrieval-index test) with `TR_DATA_DIR` inside the temp dir, and removes the temp dir.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LICENCES = {"MIT (code)": r"\bMIT\b", "CC BY-NC 4.0 (guide text)": r"CC BY-NC 4\.0",
            "CDLA-Permissive-2.0 (dataset)": r"CDLA-Permissive-2\.0"}
DISCLAIMER = "not financial advice"
SECTIONS = ("reference architecture", "reader setup")
READER_SETUP = ("ANTHROPIC_API_KEY", "APCA_API_KEY_ID", "US-only")
# Paths the program and the editor write; traces live under the data dir (config.py: TR_DATA_DIR, default `data`).
IGNORED = ("data/x.db", "data-dev/x", ".env", ".idea/x", "data/traces/x")
PRIVATE_DIRS = ("data/", "data-dev/")
# Secret-shaped: a key prefix followed by a key-length body, so the prefixes named in docs, the redact patterns and
# test placeholders (`APCA_API_KEY_ID=not-a-real-id`) do not count.
SECRETS = {
    "sk_ant_key": re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    "sk_or_key": re.compile(r"sk-or-v1-[0-9a-f]{20,}"),
    "apca_value": re.compile(r"APCA[A-Z_-]*=[A-Za-z0-9]{8,}"),
    "aws_key_id": re.compile(r"AKIA[0-9A-Z]{16}"),
}
SHOWN = 10  # hits named per FAIL line
# The one test that needs the retrieval index, a reader-built, networked artefact (`tr retrieval build`) that a fresh
# clone does not have; it says so itself when it fails, so the clone run leaves it out.
NO_INDEX_TEST = "--deselect=tests/test_week6.py::test_every_gold_quote_resolves_in_the_local_index"
UNSET = ("TR_PROVIDER", "TR_ENV_FILE", "VIRTUAL_ENV")  # the clone runs as a fresh reader would: no provider, no key

Result = tuple[bool, str]


def _git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if out.returncode > 1:  # check-ignore exits 1 when nothing is ignored
        raise SystemExit(f"release_check: git {args[0]} failed in {root}: {out.stderr.strip()}")
    return out.stdout


def _named(items: list[str]) -> str:
    more = f" and {len(items) - SHOWN} more" if len(items) > SHOWN else ""
    return ", ".join(items[:SHOWN]) + more


def _readme(root: Path) -> str | None:
    path = root / "README.md"
    return path.read_text() if path.exists() else None


def sections(text: str) -> list[tuple[str, str]]:
    """(heading text, body): the lines after a heading up to the next heading of the same or a higher level; a `#`
    line inside a code fence is body, not a heading."""
    lines = text.splitlines()
    heads, fenced = [], False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and (m := re.match(r"(#{1,6})\s+(.*)", line)):
            heads.append((i, len(m[1]), m[2].strip()))
    out = []
    for k, (i, level, title) in enumerate(heads):
        end = next((j for j, lv, _ in heads[k + 1:] if lv <= level), len(lines))
        out.append((title, "\n".join(lines[i + 1:end])))
    return out


# -- checks: each returns (ok, detail) ------------------------------------------------------------------------------


def check_license(root: Path) -> Result:
    # TODO(w9l2.1): the LICENSE file, as the page says
    raise NotImplementedError("TODO(w9l2.1)")


def check_readme_licences(root: Path) -> Result:
    # TODO(w9l2.1): the three licences README.md names, as the page says
    raise NotImplementedError("TODO(w9l2.1)")


def check_disclaimer(root: Path) -> Result:
    # TODO(w9l2.1): the disclaimer paragraph, as the page says
    raise NotImplementedError("TODO(w9l2.1)")


def check_gitignore(root: Path) -> Result:
    # TODO(w9l2.1): the paths .gitignore must cover, as the page says
    raise NotImplementedError("TODO(w9l2.1)")


def check_tracked_data(root: Path) -> Result:
    # TODO(w9l2.1): the tracked private files, as the page says
    raise NotImplementedError("TODO(w9l2.1)")


CHECKS: dict[str, Callable[[Path], Result]] = {
    "license": check_license,
    "readme_licences": check_readme_licences,
    "disclaimer": check_disclaimer,
    "gitignore": check_gitignore,
    "tracked_data": check_tracked_data,
}


# -- fresh clone ----------------------------------------------------------------------------------------------------


def run(cmd: list[str], cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess:
    """One fresh-clone step, output captured (the tests stub this; nothing else in the checks runs it)."""
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True)


# -- command --------------------------------------------------------------------------------------------------------


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    """One line per check; exit 1 when any check fails."""
    p = argparse.ArgumentParser(prog="ci/release_check.py", description=__doc__.splitlines()[0])
    args = p.parse_args(argv)
    checks = dict(CHECKS)
    failed = 0
    for name, check in checks.items():
        ok, detail = check(root)
        failed += not ok
        print(f"{'ok' if ok else 'FAIL'} {name}: {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
