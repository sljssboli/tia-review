"""按标准框架读取与解析规则分类。

每个标准框架使用自己的 categories JSON，SICAR 沿用 `standards/categories.json`。
- canonical 名称（中文）用于规则元数据与报告；
- alias（英文短名）用于命令行少打字；
- alias 解析大小写不敏感，canonical 必须精确。
"""

from __future__ import annotations

import json
from functools import lru_cache

from .. import frameworks


@lru_cache(maxsize=8)
def _load_definitions(framework: str) -> tuple[dict, ...]:
    path = frameworks.categories_file(framework)
    data = json.loads(path.read_text(encoding="utf-8"))
    return tuple(data.get("order") or [])


def definitions(framework: str = "sicar") -> tuple[dict, ...]:
    return _load_definitions(framework)


def names(framework: str = "sicar") -> list[str]:
    return [d["name"] for d in definitions(framework)]


def alias_map(framework: str = "sicar") -> dict[str, str]:
    out: dict[str, str] = {}
    for d in definitions(framework):
        out[d["name"]] = d["name"]
        if d.get("alias"):
            out[d["alias"].lower()] = d["name"]
    return out


def resolve(token: str, framework: str = "sicar") -> str | None:
    """canonical 名或 alias → canonical 名；无法识别返回 None。"""
    if token is None:
        return None
    t = str(token).strip()
    if not t:
        return None
    mapping = alias_map(framework)
    if t in mapping:
        return mapping[t]
    return mapping.get(t.lower())


def resolve_many(tokens: list[str] | tuple[str, ...] | None,
                 framework: str = "sicar") -> tuple[list[str], list[str]]:
    """批量解析，返回 (canonical 列表, 无法识别的原始 token 列表)。"""
    resolved: list[str] = []
    unknown: list[str] = []
    for raw in tokens or []:
        # 同时支持 --category 安全程序,完成信号 与重复传参
        for part in str(raw).replace("，", ",").split(","):
            part = part.strip()
            if not part:
                continue
            name = resolve(part, framework)
            if name is None:
                unknown.append(part)
            elif name not in resolved:
                resolved.append(name)
    return resolved, unknown


def describe(framework: str = "sicar") -> str:
    """给错误提示用的一行说明。"""
    return "、".join(
        f"{d['name']}({d.get('alias', '')})" for d in definitions(framework))
