"""Settings. Keys come from one env file read here in Python, never from the shell, and are never printed."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from gigai_core.providers import AuthenticationRequired

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"  # <repo>/.env: src/tradingresearch/config.py
PROVIDERS = ("openrouter", "anthropic")  # TR_PROVIDER: who serves the model calls
KEYS = {"openrouter": "OPENROUTER_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
NAMES = {"openrouter": "OpenRouter", "anthropic": "Anthropic"}
PREFIXES = {"openrouter": "sk-or-", "anthropic": "sk-ant-"}  # how each provider's keys start
BARS_SOURCES = ("alpaca", "yahoo")  # TR_BARS_SOURCE: who serves the market data
FEEDS = ("sip", "iex")  # TR_FEED: Alpaca's feed; Yahoo bars always record feed "yahoo"
STATUS = {401: "401 Unauthorized", 403: "403 Forbidden"}
NEEDS_KEY = ("tr analyze", "tr exp run", "tr usage")  # the commands that call a model or read model-key spend
WITHOUT_KEY = ("tr sessions", "tr bars", "tr facts", "tr snapshot", "tr check")  # bars need no key either: Yahoo
KEY_SHAPED = re.compile(r"(?<![A-Za-z0-9_])sk-(?:or|ant)-[A-Za-z0-9_-]+")  # a model key, configured or not
MIN_SECRET = 8  # a configured value shorter than this is not masked by value (it would mask ordinary words)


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
    feed: str  # "sip" (default) or "iex", the one-flag fallback; "yahoo" when Yahoo serves the bars
    provider: str = "openrouter"  # TR_PROVIDER, or the only model key in the env file
    anthropic_key: Secret = Secret("")
    bars_source: str = "alpaca"  # TR_BARS_SOURCE, or alpaca when both Alpaca keys are set, else yahoo

    @property
    def db_path(self) -> Path:
        return self.data_dir / "journal.db"


def settings() -> Settings:
    """Non-secret settings: the shell environment first, then the env file. Keys: the env file only."""
    env_file = Path(os.environ.get("TR_ENV_FILE", DEFAULT_ENV_FILE))
    file = read_env_file(env_file)

    def plain(name: str, default: str = "") -> str:
        return os.environ.get(name) or file.get(name, default)

    provider = plain("TR_PROVIDER") or (
        "anthropic" if file.get("ANTHROPIC_API_KEY") and not file.get("OPENROUTER_API_KEY") else "openrouter")
    if provider not in PROVIDERS:
        raise SystemExit(f"TR_PROVIDER must be one of {', '.join(PROVIDERS)}, not {provider!r}")
    source = bars_source(plain("TR_BARS_SOURCE"), file)
    feed = plain("TR_FEED", "sip")
    if feed not in FEEDS:
        raise SystemExit(f"TR_FEED must be sip or iex, not {feed!r} (TR_BARS_SOURCE=yahoo picks Yahoo)")
    return Settings(
        data_dir=Path(plain("TR_DATA_DIR", "data")),
        alpaca_key_id=Secret(file.get("APCA_API_KEY_ID", "")),
        alpaca_secret=Secret(file.get("APCA_API_SECRET_KEY", "")),
        openrouter_key=Secret(file.get("OPENROUTER_API_KEY", "")),
        sec_user_agent=plain("TR_SEC_USER_AGENT"),
        feed="yahoo" if source == "yahoo" else feed,
        provider=provider,
        anthropic_key=Secret(file.get("ANTHROPIC_API_KEY", "")),
        bars_source=source,
    )


def bars_source(chosen: str, file: dict[str, str]) -> str:
    """TR_BARS_SOURCE when set; otherwise alpaca when the env file holds both Alpaca keys, else yahoo (no key)."""
    if chosen:
        if chosen not in BARS_SOURCES:
            raise SystemExit(f"TR_BARS_SOURCE must be alpaca or yahoo, not {chosen!r}")
        return chosen
    return "alpaca" if file.get("APCA_API_KEY_ID") and file.get("APCA_API_SECRET_KEY") else "yahoo"


def alpaca_keys(cfg: Settings) -> tuple[str, str]:
    """Both Alpaca keys, or an exit that names the missing one and the keyless choice (never a key value)."""
    for value, name in ((cfg.alpaca_key_id, "APCA_API_KEY_ID"), (cfg.alpaca_secret, "APCA_API_SECRET_KEY")):
        if not value:
            raise SystemExit(f"{name} is not set: add it to {env_path()}, or set TR_BARS_SOURCE=yahoo for bars "
                             "with no key (see the README, Prerequisites)")
    return cfg.alpaca_key_id.reveal(), cfg.alpaca_secret.reveal()


def require(value: Secret | str, name: str) -> str:
    """The value, or a failure that names the variable (never its value) when it is missing."""
    if not value:
        raise SystemExit(f"{name} is not set: add it to {os.environ.get('TR_ENV_FILE', DEFAULT_ENV_FILE)} "
                         "(see the README, Prerequisites)")
    return value.reveal() if isinstance(value, Secret) else value


def scrub(text: str, cfg: Settings) -> str:
    """`text` with each configured key's value, and anything shaped like a model key, replaced by a marker that
    names the variable, never the value. For error text that is printed."""
    for name, secret in (("APCA_API_KEY_ID", cfg.alpaca_key_id), ("APCA_API_SECRET_KEY", cfg.alpaca_secret),
                         (KEYS["openrouter"], cfg.openrouter_key), (KEYS["anthropic"], cfg.anthropic_key)):
        if len(secret.reveal()) >= MIN_SECRET:
            text = text.replace(secret.reveal(), f"[REDACTED:{name}]")
    return KEY_SHAPED.sub("[REDACTED]", text)


def env_path() -> Path:
    """The env file the keys are read from: TR_ENV_FILE, else <repo>/.env."""
    return Path(os.environ.get("TR_ENV_FILE", DEFAULT_ENV_FILE))


def no_model_key() -> str:
    """What to do when the env file holds neither model key."""
    return "\n".join([
        f"No model API key found. Add OPENROUTER_API_KEY or ANTHROPIC_API_KEY to {env_path()}. "
        "That file is git-ignored and never committed.",
        f"Needs a key: {', '.join(NEEDS_KEY)}.",
        f"Works without one: {', '.join(WITHOUT_KEY)}, and pytest (no key needed).",
        "Either key is enough. Use TR_PROVIDER=anthropic or openrouter to choose when you have both.",
    ])


def misplaced(slot: str, owner: str) -> str:
    """`slot`'s variable holds a key that starts like `owner`'s keys (the prefix only, never the value)."""
    return (f"{KEYS[slot]} holds an {NAMES[owner]} key ({PREFIXES[owner]}...): move it to {KEYS[owner]} in "
            f"{env_path()}.")


def model_key(cfg: Settings) -> str:
    """The chosen provider's key, or an exit that says which key to add, or move, and where (never a key value).
    Every model call and `tr usage` take their key here, so a key in the wrong slot stops before it is sent."""
    other_provider = "openrouter" if cfg.provider == "anthropic" else "anthropic"
    key, other = ((cfg.anthropic_key, cfg.openrouter_key) if cfg.provider == "anthropic"
                  else (cfg.openrouter_key, cfg.anthropic_key))
    if key.reveal().startswith(PREFIXES[other_provider]):
        raise SystemExit(misplaced(cfg.provider, other_provider))
    if key:
        return key.reveal()
    if other.reveal().startswith(PREFIXES[cfg.provider]):
        raise SystemExit(misplaced(other_provider, cfg.provider))
    if cfg.provider == "openrouter" and not other:
        raise SystemExit(no_model_key())
    also = (f" {KEYS[other_provider]} is set: set TR_PROVIDER={other_provider} (or unset it) to use that one."
            if other else "")
    raise SystemExit(f"TR_PROVIDER={cfg.provider} needs {KEYS[cfg.provider]}: add it to {env_path()}. "
                     f"That file is git-ignored and never committed.{also}")


class KeyRejected(AuthenticationRequired):
    """The provider refused the key (401 or 403). An AuthenticationRequired, so gigai-core still records the failed
    call; `tr` prints it as one line (status only, never the response body) and exits 1."""

    def __init__(self, provider: str, status: int) -> None:
        super().__init__(f"{NAMES[provider]} rejected {KEYS[provider]} ({STATUS[status]}). "
                         f"Check the key in {env_path()}.")
        if status == 403:
            self.code = "http_403"  # the recorded code a 403 had before; a 401 keeps model_authentication_required
