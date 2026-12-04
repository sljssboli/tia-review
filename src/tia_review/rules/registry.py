"""规则自动发现与过滤（AGENTS.md §12.2）—— 唯一加载器，永不因新增规则而修改。"""

from __future__ import annotations

import importlib
import pkgutil
from typing import Iterable, Optional

from .base import Rule

IMPL_PACKAGE = "tia_review.rules.impl"


def discover(package: str = IMPL_PACKAGE) -> list[Rule]:
    """扫描 impl 目录下所有模块，实例化所有 Rule 子类。按 id 排序保证确定性。"""
    out: list[Rule] = []
    try:
        pkg = importlib.import_module(package)
    except ModuleNotFoundError:
        return out
    for info in pkgutil.iter_modules(pkg.__path__):
        mod = importlib.import_module(f"{package}.{info.name}")
        for obj in vars(mod).values():
            if isinstance(obj, type) and issubclass(obj, Rule) and obj is not Rule:
                out.append(obj())
    return sorted(out, key=lambda r: r.id)


def filter_rules(
    rules: Iterable[Rule],
    *,
    only: Optional[str] = None,
    status: Optional[str] = None,
    author: Optional[str] = None,
    categories: Optional[Iterable[str]] = None,
    exclude_categories: Optional[Iterable[str]] = None,
    framework: Optional[str] = None,
) -> list[Rule]:
    """按标准及元数据过滤；status 未指定时默认仅返回 enabled 规则。"""
    include = set(categories or [])
    exclude = set(exclude_categories or [])
    out = []
    for r in rules:
        if framework and r.framework != framework:
            continue
        if only and r.id != only:
            continue
        if author and r.author != author:
            continue
        if include and r.category not in include:
            continue
        if exclude and r.category in exclude:
            continue
        if status:
            if r.status != status:
                continue
        elif r.status != "enabled":
            continue
        out.append(r)
    return out


def missing_support(rule: Rule, capabilities: set[str]) -> list[str]:
    """返回该规则缺失的能力（空 = 可运行）。"""
    return [c for c in rule.requires if c not in capabilities]
