"""规则分类（16 类）的读取与解析。

单一事实来源：`standards/categories.json`。
- canonical 名称（中文）用于规则元数据与报告；
- alias（英文短名）用于命令行少打字；
- alias 解析大小写不敏感，canonical 必须精确。
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

CATEGORY_FILE = Path(__file__).resolve().parents[3] / "standards" / "categories.json"


@lru_cache(maxsize=1)
def definitions() -> tuple[dict, ...]:
    data = json.loads(CATEGORY_FILE.read_text(encoding="utf-8"))
    return tuple(data.get("order") or [])


def names() -> list[str]:
    return [d["name"] for d in definitions()]


def alias_map() -> dict[str, str]:
    out: dict[str, str] = {}
    for d in definitions():
        out[d["name"]] = d["name"]
        if d.get("alias"):
            out[d["alias"].lower()] = d["name"]
    return out


def resolve(token: str) -> str | None:
    """canonical 名或 alias → canonical 名；无法识别返回 None。"""
    if token is None:
        return None
    t = str(token).strip()
    if not t:
        return None
    mapping = alias_map()
    if t in mapping:
        return mapping[t]
    return mapping.get(t.lower())


def resolve_many(tokens: list[str] | tuple[str, ...] | None) -> tuple[list[str], list[str]]:
    """批量解析，返回 (canonical 列表, 无法识别的原始 token 列表)。"""
    resolved: list[str] = []
    unknown: list[str] = []
    for raw in tokens or []:
        # 同时支持 --category 安全程序,完成信号 与重复传参
        for part in str(raw).replace("，", ",").split(","):
            part = part.strip()
            if not part:
                continue
            name = resolve(part)
            if name is None:
                unknown.append(part)
            elif name not in resolved:
                resolved.append(name)
    return resolved, unknown


def describe() -> str:
    """给错误提示用的一行说明。"""
    return "、".join(f"{d['name']}({d.get('alias', '')})" for d in definitions())
