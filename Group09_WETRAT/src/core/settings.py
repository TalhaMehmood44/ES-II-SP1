"""Reads config.yaml and hands each module its settings.

Every module that has a tunable value asks for it here, for example
    SQUAT_TARGET_DEPTH_DEG = setting("exercises.squat.target_depth_deg", 80.0)
The second argument is the built-in default, used when the key or the whole file is missing.
Importing this module only reads the config file; it changes nothing else.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

SRC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def default_config_path() -> str:
    """src/config.yaml, or src/config.example.yaml if config.yaml is missing."""
    path = os.path.join(SRC_DIR, "config.yaml")
    return path if os.path.isfile(path) else os.path.join(SRC_DIR, "config.example.yaml")


def _parse_scalar(val: str) -> Any:
    val = val.strip().strip('"').strip("'")
    if val.lower() in ("true", "false"):
        return val.lower() == "true"
    try:
        return float(val) if "." in val else int(val)
    except ValueError:
        return val


def _parse_simple_yaml(path: str) -> Dict[str, Any]:
    """Fallback when PyYAML is not installed: nested `key: value` blocks, indented with spaces."""
    root: Dict[str, Any] = {}
    stack: List[Tuple[int, Dict[str, Any]]] = [(-1, root)]
    with open(path, "r", encoding="utf-8") as f:
        for raw in f:
            line = raw.split("#", 1)[0].rstrip()
            if not line.strip() or ":" not in line:
                continue
            indent = len(line) - len(line.lstrip(" "))
            key, val = line.strip().split(":", 1)
            while stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1]
            if val.strip():
                parent[key.strip()] = _parse_scalar(val)
            else:
                parent[key.strip()] = {}
                stack.append((indent, parent[key.strip()]))
    return root


def load_config(path: str) -> Dict[str, Any]:
    """Returns the settings in `path`, or {} if the file does not exist."""
    if not os.path.isfile(path):
        return {}
    try:
        import yaml  # type: ignore
        with open(path, "r", encoding="utf-8") as f:
            loaded = yaml.safe_load(f)
        return loaded if isinstance(loaded, dict) else {}
    except ImportError:
        return _parse_simple_yaml(path)


CONFIG_PATH: str = os.environ.get("WETRAT_CONFIG") or default_config_path()
CONFIG: Dict[str, Any] = load_config(CONFIG_PATH)


def use_config(path: str) -> None:
    """Switches to another config file (used for `--config`). Call it before importing the coaches."""
    global CONFIG_PATH, CONFIG
    CONFIG_PATH = path
    CONFIG = load_config(path)


def setting(dotted_key: str, default: Any) -> Any:
    """Value at e.g. "exercises.plank.min_set_sec", converted to the type of `default`."""
    node: Any = CONFIG
    for part in dotted_key.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    if isinstance(node, dict) or node is None:
        return default
    if isinstance(default, bool):
        return node if isinstance(node, bool) else default
    try:
        return type(default)(node)
    except (TypeError, ValueError):
        return default
