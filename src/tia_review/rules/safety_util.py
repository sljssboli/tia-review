"""安全类规则共用的纯查询函数（A01~A08）。

这里只做“取数”（分区、调用、系统块引脚），**不做任何判定**；
判定与告警文案留在各自规则文件里，保持“一条规则一个文件”。
"""

from __future__ import annotations

import re
from typing import Iterator

from .base import RuleContext


def in_safe_group(block, group: str) -> bool:
    return group.lower() in (getattr(block, "group_path", "") or "").lower()


def safe_blocks(ctx: RuleContext, group: str) -> list:
    return [b for b in ctx.blocks if in_safe_group(b, group)]


def zone_map(blocks, pattern: str) -> dict[int, dict[str, object]]:
    """{区号: {Call/In/Out: block}}，块名严格匹配（全串）。"""
    rx = re.compile(pattern)
    zones: dict[int, dict[str, object]] = {}
    for b in blocks:
        m = rx.fullmatch(getattr(b, "name", "") or "")
        if not m:
            continue
        zones.setdefault(int(m.group(1)), {})[m.group(2)] = b
    return zones


def block_calls(block) -> list:
    out = []
    for net in getattr(block, "networks", []) or []:
        out.extend(getattr(net, "calls", []) or [])
    return out


def all_calls(blocks) -> Iterator[tuple[object, object]]:
    for b in blocks:
        for c in block_calls(b):
            yield b, c


def call_counts(blocks) -> dict[str, list[str]]:
    """{被调块名: [调用者块名…]}。"""
    out: dict[str, list[str]] = {}
    for caller, call in all_calls(blocks):
        out.setdefault(call.callee, []).append(getattr(caller, "name", "") or "")
    return out


def iter_part_pins(block) -> Iterator[tuple[int, str, str, dict]]:
    """遍历块内未识别元件的引脚图 → (network, 元件名, 实例名, pins)。

    数据来自 `Network.facts["part_pins"]`（parse/lad.py 产出），规则不碰 XML。
    """
    for net in getattr(block, "networks", []) or []:
        facts = getattr(net, "facts", {}) or {}
        for entry in (facts.get("part_pins") or {}).values():
            yield (getattr(net, "index", 0), entry.get("name", ""),
                   entry.get("instance", "") or "", entry.get("pins") or {})


def clean_instance(inst: str) -> str:
    return (inst or "").lstrip("#") or "（未命名实例）"
