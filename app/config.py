"""Configuration loader. Reads config.json next to the project root and exposes it as a singleton."""
from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger("npi.config")

_LOCK = threading.Lock()
_CFG: dict[str, Any] | None = None

# Project root = parent of this file's parent (app/) -> C:\NPI_New
ROOT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT_DIR / "config.json"
DATA_DIR = ROOT_DIR / "data"
LOG_DIR = ROOT_DIR / "logs"
STATIC_DIR = ROOT_DIR / "static"
TEMPLATES_DIR = ROOT_DIR / "templates"


def load() -> dict[str, Any]:
    """Load config.json into memory (cached). Call reload() to re-read from disk."""
    global _CFG
    with _LOCK:
        if _CFG is None:
            log.info("Loading config from %s", CONFIG_PATH)
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    _CFG = json.load(f)
                log.info("Config loaded: %d environments, ad_enabled=%s",
                         len((_CFG.get("dynatrace", {}).get("environments", {}) or {})),
                         bool((_CFG.get("auth", {}) or {}).get("ad_enabled")))
            except Exception:
                log.exception("Failed to load config.json")
                raise
        return _CFG


def reload() -> dict[str, Any]:
    global _CFG
    log.info("Reloading config from disk")
    with _LOCK:
        _CFG = None
    return load()


def get(path: str, default: Any = None) -> Any:
    """Dotted-path lookup, e.g. get('auth.ad_enabled', False)."""
    node: Any = load()
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)


def env_names() -> list[str]:
    envs = get("dynatrace.environments", {}) or {}
    return list(envs.keys())


def env_config(name: str) -> dict[str, Any] | None:
    envs = get("dynatrace.environments", {}) or {}
    return envs.get(name)


def is_ad_enabled() -> bool:
    return bool(get("auth.ad_enabled", False))
