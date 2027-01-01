"""Rotating file logging with optional group permissions from env."""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_MODE = 0o664
_DIR_MODE = 0o775
_DEFAULT_MAX_BYTES = 1_048_576
_DEFAULT_BACKUP_COUNT = 3


def _level_value(level):
    if isinstance(level, int):
        return level
    name = str(level or "INFO").strip().upper()
    return getattr(logging, name, logging.INFO)


def _env_int(name, default):
    raw = os.environ.get(name)
    if raw is None or str(raw).strip() == "":
        return int(default)
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return int(default)
    return value if value > 0 else int(default)


def _csoport_gid(group_env):
    if not group_env:
        return None
    nev = os.environ.get(str(group_env), "").strip()
    if not nev:
        return None
    try:
        import grp

        return grp.getgrnam(nev).gr_gid
    except (ImportError, KeyError, OSError):
        return None


def _chmod(path: Path, mode: int):
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def _chgrp(path: Path, gid):
    if gid is None:
        return
    try:
        if path.exists() and path.stat().st_uid == os.getuid():
            os.chown(path, -1, gid)
    except OSError:
        pass


def _resolve_log_file(log_path: Path) -> Path:
    if log_path.exists() and log_path.is_dir():
        return log_path / "felugyelo.log"
    if str(log_path).endswith(os.sep) or log_path.suffix == "":
        return log_path / "felugyelo.log"
    return log_path


def setup_logging(log_path, level="INFO", group_env="INFRA_LOG_GROUP"):
    """Configure rotating file logging.

    Group ownership is applied only when group_env names an environment
    variable that holds an existing group. No user or group name is baked in.
    If the file cannot be opened, logging falls back to stderr.
    """
    cel = _resolve_log_file(Path(log_path))
    log = logging.getLogger("felugyelo")
    if log.handlers:
        return log

    log.setLevel(_level_value(level))
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")
    gid = _csoport_gid(group_env)
    handler = None
    try:
        cel.parent.mkdir(parents=True, exist_ok=True)
        _chmod(cel.parent, _DIR_MODE)
        _chgrp(cel.parent, gid)
        handler = RotatingFileHandler(
            cel,
            maxBytes=_env_int("INFRA_LOG_MAX_BYTES", _DEFAULT_MAX_BYTES),
            backupCount=_env_int("INFRA_LOG_BACKUP_COUNT", _DEFAULT_BACKUP_COUNT),
            encoding="utf-8",
        )
        _chmod(cel, _LOG_MODE)
        _chgrp(cel, gid)
    except (OSError, PermissionError):
        handler = None
    if handler is None:
        handler = logging.StreamHandler()
    handler.setFormatter(fmt)
    log.addHandler(handler)
    log.propagate = False
    return log
