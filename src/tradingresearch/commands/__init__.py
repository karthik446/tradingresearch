"""The command table (REPO-PLAN §2.3): a new command is a module here exposing `register(sub)`, plus a tuple entry."""

from __future__ import annotations

from . import (analyze, bakeoff, check, daily, data, dataset, exp, grade, guards, label, learn, news, reconcile,
               report, retrieval, screen, show, slo, split, thesis, usage)

COMMANDS = (data, news, screen, analyze, thesis, reconcile, grade, daily, report, slo, check, show, exp, usage,
            bakeoff, label, learn, split, dataset, retrieval, guards)
