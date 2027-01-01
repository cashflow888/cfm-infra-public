"""Parameterized config loader. Paths come from env or a local default."""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULT_DATA_DIR = "./data"
_PACKAGE_DIR = Path(__file__).resolve().parent
_EXAMPLE_CONFIG = _PACKAGE_DIR / "config.example.json"


def _env_config_path():
    for name in ("INFRA_CONFIG_PATH", "FELUGYELO_CONFIG"):
        raw = os.environ.get(name)
        if raw and str(raw).strip():
            return Path(str(raw).strip())
    return None


def _default_config_path():
    helyi = Path("felugyelo.json")
    if helyi.is_file():
        return helyi
    if _EXAMPLE_CONFIG.is_file():
        return _EXAMPLE_CONFIG
    return None


def _builtin_defaults():
    return {
        "data_dir": os.environ.get("INFRA_DATA_DIR") or DEFAULT_DATA_DIR,
        "log_path": str(Path(DEFAULT_DATA_DIR) / "logs" / "felugyelo.log"),
        "api_base_url": "https://api.example.invalid",
        "heartbeat_url": "https://heartbeat.example.invalid/health",
        "api_token": "ENV:API_TOKEN",
    }


def load_config(path=None):
    """Load JSON config from path, INFRA_CONFIG_PATH, or FELUGYELO_CONFIG.

    Missing optional files fall back to public defaults. INFRA_DATA_DIR, when
    set, overrides data_dir after the file is loaded.
    """
    explicit = Path(path) if path else None
    env_path = None if explicit is not None else _env_config_path()
    chosen = explicit or env_path
    if chosen is None:
        chosen = _default_config_path()

    if chosen is None:
        cfg = _builtin_defaults()
        cfg["_config_path"] = ""
    else:
        with open(chosen, encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError("config root must be a JSON object")
        cfg = dict(loaded)
        cfg["_config_path"] = str(chosen)

    env_data = os.environ.get("INFRA_DATA_DIR")
    if env_data and str(env_data).strip():
        cfg["data_dir"] = str(env_data).strip()
    elif not cfg.get("data_dir"):
        cfg["data_dir"] = DEFAULT_DATA_DIR
    return cfg


def data_dir(cfg=None):
    """Return the data directory from INFRA_DATA_DIR, config, or ./data."""
    env_data = os.environ.get("INFRA_DATA_DIR")
    if env_data and str(env_data).strip():
        return Path(str(env_data).strip())
    if cfg is None:
        cfg = load_config()
    return Path((cfg or {}).get("data_dir") or DEFAULT_DATA_DIR)


def ensure_layout(cfg=None):
    """Create the local data layout and return the sqlite database path."""
    root = data_dir(cfg)
    for sub in ("state", "logs", "public"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root / "felugyelo.db"
