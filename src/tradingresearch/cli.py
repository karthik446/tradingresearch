"""The `tr` command: a thin dispatcher over the command table in `commands/`."""

from __future__ import annotations

import argparse

from . import redact
from .commands import COMMANDS
from .config import settings
from .providers import errors
from .yahoo import YahooError


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tr", description="tradingresearch: educational, not investment advice")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in COMMANDS:
        command.register(sub)
    return parser


def main(argv: list[str] | None = None) -> None:
    """Run one command. A provider that refused a key (401 or 403) ends it with that one line and exit 1, whatever the
    command printed or raised after (one line per provider when both refused): no traceback, no reply body, never the
    key (`providers.errors.KeyRejected`). A Yahoo Finance failure ends it the same way with its one line
    (`yahoo.YahooError`)."""
    args = build_parser().parse_args(argv)
    cfg = settings()
    redact.configure(cfg)  # every command scrubs the configured keys too, not only the patterns (ADR-004)
    cfg.data_dir.mkdir(parents=True, exist_ok=True)
    with errors.watching() as rejected:
        try:
            args.func(args, cfg)
        except (Exception, SystemExit) as error:
            if not rejected:
                if isinstance(error, YahooError):
                    raise SystemExit(str(error)) from None
                raise
        if rejected:
            raise SystemExit("\n".join(str(error) for error in rejected))
