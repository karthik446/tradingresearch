"""Settings. Keys come from one env file read here in Python, never from the shell, and are never printed."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"  # <repo>/.env: src/tradingresearch/config.py
PROVIDERS = ("openrouter", "anthropic")  # TR_PROVIDER: who serves the model calls
KEYS = {"openrouter": "OPENROUTER_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}
NEEDS_KEY = ("tr analyze", "tr exp run", "tr usage")  # the commands that call a model or read model-key spend
WITHOUT_KEY = ("tr sessions", "tr bars", "tr facts", "tr snapshot", "tr check")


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
    feed: str  # "sip" (default) or "iex", the one-flag fallback
    provider: str = "openrouter"  # TR_PROVIDER, or the only model key in the env file
    anthropic_key: Secret = Secret("")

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
    return Settings(
        data_dir=Path(plain("TR_DATA_DIR", "data")),
        alpaca_key_id=Secret(file.get("APCA_API_KEY_ID", "")),
        alpaca_secret=Secret(file.get("APCA_API_SECRET_KEY", "")),
        openrouter_key=Secret(file.get("OPENROUTER_API_KEY", "")),
        sec_user_agent=plain("TR_SEC_USER_AGENT"),
        feed=plain("TR_FEED", "sip"),
        provider=provider,
        anthropic_key=Secret(file.get("ANTHROPIC_API_KEY", "")),
    )


def require(value: Secret | str, name: str) -> str:
    """The value, or a failure that names the variable (never its value) when it is missing."""
    if not value:
        raise SystemExit(f"{name} is not set: add it to {os.environ.get('TR_ENV_FILE', DEFAULT_ENV_FILE)} "
                         "(see the README, Prerequisites)")
    return value.reveal() if isinstance(value, Secret) else value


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


def model_key(cfg: Settings) -> str:
    """The chosen provider's key, or an exit that says which key to add and where (never a key value)."""
    key, other = ((cfg.anthropic_key, cfg.openrouter_key) if cfg.provider == "anthropic"
                  else (cfg.openrouter_key, cfg.anthropic_key))
    if key:
        return key.reveal()
    if cfg.provider == "openrouter" and not other:
        raise SystemExit(no_model_key())
    switch = "openrouter" if cfg.provider == "anthropic" else "anthropic"
    also = f" {KEYS[switch]} is set: set TR_PROVIDER={switch} (or unset it) to use that one." if other else ""
    raise SystemExit(f"TR_PROVIDER={cfg.provider} needs {KEYS[cfg.provider]}: add it to {env_path()}. "
                     f"That file is git-ignored and never committed.{also}")
