"""Configuration loading for the local `autopaper-agent` CLI."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CONFIG_FILE = "autopaper.toml"
SECRETS_FILE = "secrets.toml"


class ConfigError(Exception):
    """Raised when local configuration is missing or invalid."""


@dataclass(frozen=True)
class ZoteroConfig:
    """Non-secret Zotero settings loaded from `autopaper.toml`."""

    library_id: str
    library_type: str
    local: bool
    collection_key: str


@dataclass(frozen=True)
class IndexConfig:
    """Local vector index storage settings."""

    persist_dir: Path


@dataclass(frozen=True)
class LLMConfig:
    """LLM model settings."""

    model: str


@dataclass(frozen=True)
class ZoteroSecrets:
    """Zotero API credentials loaded from `secrets.toml`."""

    api_key: str


@dataclass(frozen=True)
class OpenAISecrets:
    """OpenAI API credentials loaded from `secrets.toml`."""

    api_key: str


@dataclass(frozen=True)
class AppSettings:
    """Validated application settings used by CLI commands."""

    zotero: ZoteroConfig
    index: IndexConfig
    llm: LLMConfig
    zotero_secrets: ZoteroSecrets
    openai_secrets: OpenAISecrets


def load_settings(cwd: Path | None = None) -> AppSettings:
    """Load and validate fixed config and secrets files from the working directory."""

    root = (cwd or Path.cwd()).resolve()
    config = _read_toml(root / CONFIG_FILE, f"Missing {CONFIG_FILE}")
    secrets = _read_toml(root / SECRETS_FILE, f"Missing {SECRETS_FILE}")

    zotero = _table(config, "zotero")
    index = config.get("index", {})
    llm = config.get("llm", {})
    zotero_secrets = secrets.get("zotero", {})
    openai_secrets = secrets.get("openai", {})

    library_type = _required_str(zotero, "zotero.library_type")
    if library_type not in {"user", "group"}:
        raise ConfigError("zotero.library_type must be 'user' or 'group'")

    return AppSettings(
        zotero=ZoteroConfig(
            library_id=_required_str(zotero, "zotero.library_id"),
            library_type=library_type,
            local=_required_bool(zotero, "zotero.local"),
            collection_key=_required_str(zotero, "zotero.collection_key"),
        ),
        index=IndexConfig(
            persist_dir=root / str(index.get("persist_dir", ".autopaper/index")),
        ),
        llm=LLMConfig(model=str(llm.get("model", "gpt-4o-mini"))),
        zotero_secrets=ZoteroSecrets(
            api_key=_required_str(zotero_secrets, "zotero.api_key"),
        ),
        openai_secrets=OpenAISecrets(
            api_key=_required_str(openai_secrets, "openai.api_key"),
        ),
    )


def _read_toml(path: Path, missing_message: str) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(missing_message)
    try:
        with path.open("rb") as file:
            return tomllib.load(file)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"Invalid TOML in {path.name}: {exc}") from exc


def _table(data: dict[str, Any], name: str) -> dict[str, Any]:
    value = data.get(name)
    if not isinstance(value, dict):
        raise ConfigError(f"Missing [{name}] table")
    return value


def _required_str(data: dict[str, Any], key: str) -> str:
    value = data
    for part in key.split(".")[1:]:
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"Missing required setting: {key}")
    return value.strip()


def _required_bool(data: dict[str, Any], key: str) -> bool:
    value = data
    for part in key.split(".")[1:]:
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, bool):
        raise ConfigError(f"Missing required boolean setting: {key}")
    return value
