"""Registry for independent rule and parameter frameworks."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

STANDARDS_DIR = Path(__file__).resolve().parents[2] / "standards"
REGISTRY_FILE = STANDARDS_DIR / "frameworks.json"


@lru_cache(maxsize=1)
def _entries() -> dict[str, dict]:
    data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
    entries = data.get("frameworks") or []
    return {entry["id"]: entry for entry in entries}


def ids() -> tuple[str, ...]:
    return tuple(_entries())


def get(framework: str) -> dict:
    try:
        return _entries()[framework]
    except KeyError as exc:
        raise ValueError(f"未知检查标准: {framework}；可用: {', '.join(ids())}") from exc


def _path(framework: str, key: str) -> Path:
    entry = get(framework)
    path = (STANDARDS_DIR / entry[key]).resolve()
    if not path.is_relative_to(STANDARDS_DIR.resolve()):
        raise ValueError(f"标准配置路径超出 standards 目录: {entry[key]}")
    return path


def standards_dir(framework: str) -> Path:
    return _path(framework, "directory")


def categories_file(framework: str) -> Path:
    return _path(framework, "categories")


def profiles_dir(framework: str) -> Path:
    return _path(framework, "profiles")
