"""Settings. Keys come from one env file read here in Python, never from the shell, and are never printed.

The env file is the clone's `.env` (`cp .env.example .env`, then fill it in), found from this package's path so the
working directory does not matter. `TR_ENV_FILE` points elsewhere (the LaunchAgent:
`~/.config/tradingresearch/verify.env`)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]  # src/tradingresearch/config.py -> the clone
DEFAULT_ENV_FILE = REPO / ".env"
DEFAULT_LEDGER = REPO / "data" / "cost-ledger.jsonl"  # TR_LEDGER: outside TR_DATA_DIR, a deleted scratch dir keeps it
PROVIDERS = ("openrouter", "anthropic")  # TR_PROVIDER, ADR-014
MODEL_KEYS = {"openrouter": "OPENROUTER_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
KEY_PREFIXES = {"openrouter": "sk-or-", "anthropic": "sk-ant-"}  # how each provider's keys start
PROVIDER_NAMES = {"openrouter": "OpenRouter", "anthropic": "Anthropic"}
NEEDS_KEY = ("tr analyze, tr thesis, tr daily (unless --dry-run or --no-model), tr exp run, and tr grade --judge "
             "(the judge and the teachers run on OpenRouter only)")
WORKS_WITHOUT = ("tr sessions, bars, facts, snapshot, news, screen, open, reconcile, grade (without --judge), report, "
                 "slo, check, exp compare, usage, bakeoff, label, learn, split, dataset, retrieval, guards (bars, "
                 "snapshot, screen and the data side of analyze and exp run need no Alpaca keys either: without them "
                 "the bars come from Yahoo Finance; news, reconcile, grade, label show, dataset and daily still need "
                 "APCA_API_KEY_ID and APCA_API_SECRET_KEY)")
BARS_SOURCES = ("alpaca", "yahoo")  # TR_BARS_SOURCE
FEEDS = ("sip", "iex")  # TR_FEED: Alpaca's feeds; Yahoo is chosen by TR_BARS_SOURCE, never by TR_FEED


class Secret:
    """A key that cannot leak by accident: repr, str and f-strings show a mask; only reveal() returns the value."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        return self._value

    def __bool__(self) -> bool:
        return bool(self._value)

    def __repr__(self) -> str:
        return "Secret('****')" if self._value else "Secret('')"

    __str__ = __repr__


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines into a dict. os.environ is left alone, so child processes never inherit a key."""
    path = path.expanduser()
    if not path.exists():
        return {}
    found = {}
    for line in path.read_text().splitlines():
        line = line.strip().removeprefix("export ").strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        found[key.strip()] = value.strip().strip('"').strip("'")
    return found


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    alpaca_key_id: Secret
    alpaca_secret: Secret
    openrouter_key: Secret
    sec_user_agent: str
    feed: str  # "sip" (default) or "iex", the one-flag fallback; "yahoo" when the bars come from Yahoo Finance
    provider: str = "openrouter"  # who serves every model call but the teachers': TR_PROVIDER, else from the keys
    anthropic_key: Secret = Secret("")
    ledger: Path = DEFAULT_LEDGER  # the append-only cost ledger `analyze.save` adds one row per run to (COST-SPIKE 2.2)
    cost_tag: str = ""  # TR_COST_TAG `<step>:<owner>`, e.g. `worker:G13c`: ledger row only, never sent to a provider
    provider_set: bool = False  # TR_PROVIDER was given; False: `provider` was picked from the keys present

    @property
    def db_path(self) -> Path:
        return self.data_dir / "journal.db"


def pick_provider(chosen: str, openrouter_key: str, anthropic_key: str) -> str:
    """TR_PROVIDER when given (validated); unset or empty: `anthropic` when only ANTHROPIC_API_KEY is present, else
    `openrouter` (only its key, both keys, or neither: today's default, so routes and spend do not move)."""
    if chosen:
        if chosen not in PROVIDERS:
            raise SystemExit(f"TR_PROVIDER must be one of {', '.join(PROVIDERS)}, not {chosen!r}")
        return chosen
    return "anthropic" if anthropic_key and not openrouter_key else "openrouter"


def pick_bars_source(chosen: str, key_id: str, secret: str) -> str:
    """TR_BARS_SOURCE when given (validated); unset or empty: `alpaca` when both Alpaca keys are in the env file, else
    `yahoo` (keyless), so a key holder's bars do not move."""
    if chosen:
        if chosen not in BARS_SOURCES:
            raise SystemExit(f"TR_BARS_SOURCE must be alpaca or yahoo, not {chosen!r}")
        return chosen
    return "alpaca" if key_id and secret else "yahoo"


def settings() -> Settings:
    """Non-secret settings: the shell environment first, then the env file. Keys: the env file only."""
    env_file = Path(os.environ.get("TR_ENV_FILE", DEFAULT_ENV_FILE))
    file = read_env_file(env_file)

    def plain(name: str, default: str = "") -> str:
        return os.environ.get(name) or file.get(name, default)

    chosen = plain("TR_PROVIDER")
    openrouter_key, anthropic_key = file.get("OPENROUTER_API_KEY", ""), file.get("ANTHROPIC_API_KEY", "")
    provider = pick_provider(chosen, openrouter_key, anthropic_key)
    key_id, secret = file.get("APCA_API_KEY_ID", ""), file.get("APCA_API_SECRET_KEY", "")
    yahoo = pick_bars_source(plain("TR_BARS_SOURCE"), key_id, secret) == "yahoo"
    feed = plain("TR_FEED", "sip")
    if feed not in FEEDS:
        raise SystemExit(f"TR_FEED must be sip or iex, not {feed!r}")
    return Settings(
        data_dir=Path(plain("TR_DATA_DIR", "data")),
        alpaca_key_id=Secret(key_id),
        alpaca_secret=Secret(secret),
        openrouter_key=Secret(openrouter_key),
        sec_user_agent=plain("TR_SEC_USER_AGENT"),
        feed="yahoo" if yahoo else feed,  # the `feed` column, so a Yahoo bar never reads as Alpaca's
        provider=provider,
        anthropic_key=Secret(anthropic_key),
        ledger=Path(plain("TR_LEDGER", str(DEFAULT_LEDGER))),
        cost_tag=plain("TR_COST_TAG"),
        provider_set=bool(chosen),
    )


def env_file_shown() -> str:
    """The env file a missing-key message names: `TR_ENV_FILE` when set, else the clone's `.env`."""
    return str(os.environ.get("TR_ENV_FILE", DEFAULT_ENV_FILE))


def require(value: Secret | str, name: str, hint: str = "") -> str:
    """The value, or a failure that names the variable (never its value) when it is missing, then `hint` if given."""
    if not value:
        raise SystemExit(f"{name} is not set: add it to {env_file_shown()} "
                         f"(cp .env.example .env; see the README, Reader setup){hint}")
    return value.reveal() if isinstance(value, Secret) else value


def alpaca_only() -> str:
    """A command that needs Alpaca market data while the bars come from Yahoo Finance (no Alpaca keys, or
    TR_BARS_SOURCE=yahoo)."""
    return ("this command needs Alpaca market data (news, corporate actions or 1-minute history), which Yahoo Finance "
            f"does not serve: add APCA_API_KEY_ID and APCA_API_SECRET_KEY to {env_file_shown()} and leave "
            "TR_BARS_SOURCE empty (or set it to alpaca)")


def no_model_key() -> str:
    """The message of a command that needs a model key when the env file has neither (and TR_PROVIDER is unset)."""
    return "\n".join((
        f"No model API key found. Add OPENROUTER_API_KEY or ANTHROPIC_API_KEY to {env_file_shown()}. "
        "That file is git-ignored and never committed.",
        f"Needs a key: {NEEDS_KEY}.",
        f"Works without one: {WORKS_WITHOUT}, and pytest (tests marked live need keys and are deselected unless you "
        "run -m live).",
        "Either key is enough. Use TR_PROVIDER=anthropic or openrouter to choose when you have both."))


def model_key_missing(cfg: Settings, provider: str) -> str:
    """Why a step that runs on `provider` cannot start: no model key at all (TR_PROVIDER unset) is `no_model_key`;
    otherwise one line naming the missing key and the file, and the other key when it is set. Never a key value."""
    if not cfg.provider_set and not cfg.openrouter_key and not cfg.anthropic_key:
        return no_model_key()
    name = MODEL_KEYS[provider]
    other = "anthropic" if provider == "openrouter" else "openrouter"
    other_key = cfg.anthropic_key if other == "anthropic" else cfg.openrouter_key
    line = f"{name} is not set: add it to {env_file_shown()} (cp .env.example .env; see the README, Reader setup)"
    if other_key:
        line += f"; {MODEL_KEYS[other]} is set: set TR_PROVIDER={other} (or leave it unset) to use it"
    return line


def wrong_slot(cfg: Settings, provider: str) -> str | None:
    """The line for a key in the wrong slot, judged by its prefix only (never the value): `provider`'s slot holds the
    other provider's key, or it is empty and the other slot holds a key of `provider`'s. None otherwise: a key with
    its own prefix, or any other prefix, passes."""
    other = "anthropic" if provider == "openrouter" else "openrouter"
    own, theirs = getattr(cfg, f"{provider}_key").reveal(), getattr(cfg, f"{other}_key").reveal()
    if own.startswith(KEY_PREFIXES[other]):
        slot, owner = provider, other
    elif not own and theirs.startswith(KEY_PREFIXES[provider]):
        slot, owner = other, provider
    else:
        return None
    return (f"{MODEL_KEYS[slot]} holds an {PROVIDER_NAMES[owner]} key ({KEY_PREFIXES[owner]}...): move it to "
            f"{MODEL_KEYS[owner]} in {env_file_shown()}.")


def model_key(cfg: Settings, provider: str, missing: str | None = None) -> str:
    """`provider`'s key, the one place a model key is taken for a call or a read (a model call, `tr usage`, the
    account and credit reads): a key in the wrong slot exits with `wrong_slot`'s line before anything is sent, an
    empty one with `missing` (default `model_key_missing`)."""
    line = wrong_slot(cfg, provider)
    if line:
        raise SystemExit(line)
    key = getattr(cfg, f"{provider}_key")
    if not key:
        raise SystemExit(missing or model_key_missing(cfg, provider))
    return key.reveal()


def openrouter_only() -> str:
    """A step that runs on OpenRouter whatever the provider (a teacher, the judge, a batch) and has no key for it."""
    return f"this step runs on OpenRouter only (it is not Claude): add OPENROUTER_API_KEY to {env_file_shown()}"
