"""The week-9 labs' offline guard: every lab check (labs/w9/conftest.py) and observe install it before any learner code
is imported, for the whole process.

The week-9 checks and observe call no provider at all: the scorecards are counted from invented FAKEA..FAKEJ cards
and trades under labs/w9/data, `tr report` reads a scratch journal in a temporary folder, and the release checks run
on invented repos built in temporary folders.
The guard sits on the transports that would reach the network: httpx HTTPTransport.handle_request and
AsyncHTTPTransport.handle_async_request. It also replaces socket connect, connect_ex,
sendto and sendmsg; socket.create_connection and getaddrinfo; subprocess.Popen; os.system and the os exec, spawn and
fork functions. Each replacement records the attempt in `HITS` and raises `Blocked`. Code that catches `Blocked` still
leaves its attempt in `HITS`, so a check can fail an attempt the learner's code swallowed.

One process is let through, unrecorded: `git` with an argument list (no shell) whose command is one of `LOCAL_GIT`,
the commands that read or write a repo on disk (ls-files, ls-tree, grep and cat-file among them, so a release checker
may ask git for the tracked files or their text any of those ways). The release checker of lab w9l2 asks git which
files are tracked and ignored, and the checks build their invented repos with git. `git clone`, `fetch`, `pull`,
`push`, `ls-remote`, `remote` and every other command stay blocked, so the fresh-clone check runs through the
checker's `run`, which the checks replace.

It is a guard on those entry points, not a sandbox: code that reaches the C modules (`_socket`, `_posixsubprocess`),
a ctypes call, or a library that does not go through them is not stopped. Like the rest of the labs it is an honor
system.
"""

from __future__ import annotations

import os
import socket
import subprocess
from pathlib import PurePath

HITS: list[str] = []

LOCAL_GIT = frozenset({"init", "add", "commit", "rm", "mv", "config", "ls-files", "ls-tree", "grep", "cat-file",
                       "check-ignore", "rev-parse", "status", "log", "show", "diff"})
_VALUED = frozenset({"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"})


class Blocked(RuntimeError):
    """Raised by every guarded entry point: the week-9 labs open no connection and start no process."""


def _blocked(name: str):
    def blocked(*args, **kwargs):
        HITS.append(name)
        raise Blocked(f"{name} is blocked: the week-9 labs open no connection and start no process other than a "
                      f"local git command ({', '.join(sorted(LOCAL_GIT))}); every card, trade and repo is invented")

    return blocked


def _guard(owner, attr: str, name: str) -> None:
    if getattr(owner, attr, None) is not None:
        setattr(owner, attr, _blocked(name))


def _local_git(args) -> bool:
    """`args` is an argument list running `git <command>` with `command` in LOCAL_GIT."""
    if isinstance(args, (str, bytes)) or not isinstance(args, (list, tuple)) or not args:
        return False
    if PurePath(str(args[0])).name != "git":
        return False
    rest = [str(a) for a in args[1:]]
    while rest and rest[0].startswith("-"):
        rest = rest[2:] if rest[0] in _VALUED else rest[1:]
    return bool(rest) and rest[0] in LOCAL_GIT


def _guard_popen() -> None:
    original = subprocess.Popen.__init__
    blocked = _blocked("subprocess.Popen")

    def init(self, args, *rest, **kwargs):
        if _local_git(args):
            return original(self, args, *rest, **kwargs)
        return blocked(args)

    subprocess.Popen.__init__ = init


_installed = False


def install() -> None:
    """Guard every entry point listed in the module docstring. Safe to call twice."""
    global _installed
    if _installed:
        return
    _installed = True
    for attr in ("connect", "connect_ex", "sendto", "sendmsg"):
        _guard(socket.socket, attr, f"socket.socket.{attr}")
    for attr in ("create_connection", "getaddrinfo"):
        _guard(socket, attr, f"socket.{attr}")
    _guard_popen()
    for attr in ("system", "posix_spawn", "posix_spawnp", "fork", "forkpty", "execv", "execve", "execl", "execle",
                 "execlp", "execlpe", "execvp", "execvpe", "spawnv", "spawnve", "spawnl", "spawnle", "spawnlp",
                 "spawnlpe", "spawnvp", "spawnvpe"):
        _guard(os, attr, f"os.{attr}")

    import httpx  # noqa: PLC0415  (imported here so the guard module itself loads without the project's deps)

    _guard(httpx.HTTPTransport, "handle_request", "httpx.HTTPTransport.handle_request")
    _guard(httpx.AsyncHTTPTransport, "handle_async_request", "httpx.AsyncHTTPTransport.handle_async_request")
