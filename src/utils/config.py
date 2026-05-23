"""YAML config loader with TOKENMETER_* env overrides."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

ENV_PREFIX = "TOKENMETER_"


def _coerce(value: str) -> Any:
    """Best-effort coercion of env strings to int/float/bool."""

    low = value.lower()
    if low in {"true", "yes", "1"}:
        return True
    if low in {"false", "no", "0"}:
        return False
    try:
        if "." in value:
            return float(value)
        return int(value)
    except ValueError:
        return value


def load_config(path: Optional[str | Path] = None) -> Dict[str, Any]:
    """Load YAML config and overlay environment variables.

    Env keys of the form TOKENMETER_FOO_BAR override config['foo']['bar'].
    """

    cfg: Dict[str, Any] = {}
    if path:
        p = Path(path)
        if p.exists():
            with p.open("r", encoding="utf-8") as fh:
                cfg = yaml.safe_load(fh) or {}
    for env_key, env_val in os.environ.items():
        if not env_key.startswith(ENV_PREFIX):
            continue
        keys = env_key[len(ENV_PREFIX):].lower().split("_")
        cursor: Dict[str, Any] = cfg
        for k in keys[:-1]:
            if k not in cursor or not isinstance(cursor[k], dict):
                cursor[k] = {}
            cursor = cursor[k]
        cursor[keys[-1]] = _coerce(env_val)
    return cfg


def merge(default: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Deep merge two config dicts, override wins on leaf keys."""

    out: Dict[str, Any] = dict(default or {})
    for key, val in (override or {}).items():
        if key in out and isinstance(out[key], dict) and isinstance(val, dict):
            out[key] = merge(out[key], val)
        else:
            out[key] = val
    return out
