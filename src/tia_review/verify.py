"""基线断言（AGENTS.md §7.1）：任何一项变化都要报出来，不静默通过。"""

from __future__ import annotations

import json
from pathlib import Path

KEYS = (
    ("xml_files", "导出 XML"),
    ("blocks_total", "代码块"),
    ("statements_total", "语句总数"),
)
GRAPH_KEYS = (("steps", "步"), ("transitions", "转换"), ("branches", "分支"), ("edges", "边"))


def load_json(path: str | Path) -> dict:
    p = Path(path)
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def check(rep: dict, baseline: dict) -> list[str]:
    """返回差异描述；空列表 = 与基线一致。"""
    diffs: list[str] = []
    for key, label in KEYS:
        b, c = baseline.get(key), rep.get(key)
        if b is None:
            continue
        if c != b:
            diffs.append(f"{label}: 基线 {b} → 当前 {c} ({c - b:+d})" if isinstance(c, int) else f"{label}: {b} → {c}")

    if "zero_statement_blocks" in baseline:
        bz = baseline["zero_statement_blocks"]
        cz = len(rep.get("zero_statement_blocks") or [])
        if bz != cz:
            diffs.append(f"0 语句块: 基线 {bz} → 当前 {cz} ({cz - bz:+d})")

    if "unsupported_parts_total" in baseline:
        cu = sum((rep.get("unsupported_parts") or {}).values())
        if cu != baseline["unsupported_parts_total"]:
            diffs.append(f"未支持元件计数: 基线 {baseline['unsupported_parts_total']} → 当前 {cu}")

    bg = baseline.get("graph") or {}
    cg = rep.get("graph") or {}
    for key, label in GRAPH_KEYS:
        if key in bg and cg.get(key) != bg[key]:
            diffs.append(f"GRAPH {label}: 基线 {bg[key]} → 当前 {cg.get(key)}")

    if "graph_transitions_with_condition" in baseline:
        c = cg.get("transitions_with_condition")
        b = baseline["graph_transitions_with_condition"]
        if c != b:
            diffs.append(f"GRAPH 转换条件: 基线 {b} → 当前 {c}")

    if "dbs_total" in baseline and (rep.get("dbs") or {}).get("total") != baseline["dbs_total"]:
        diffs.append(f"DB 总数: 基线 {baseline['dbs_total']} → 当前 {(rep.get('dbs') or {}).get('total')}")

    return diffs


def from_report(rep: dict) -> dict:
    """从当前报告生成基线（供人工确认后落盘）。"""
    return {
        "tia_version": rep.get("tia_version"),
        "xml_files": rep.get("xml_files"),
        "blocks_total": rep.get("blocks_total"),
        "statements_total": rep.get("statements_total"),
        "networks_total": rep.get("networks_total"),
        "zero_statement_blocks": len(rep.get("zero_statement_blocks") or []),
        "unsupported_parts_total": sum((rep.get("unsupported_parts") or {}).values()),
        "graph": {k: (rep.get("graph") or {}).get(k) for k, _ in GRAPH_KEYS},
        "graph_transitions_with_condition": (rep.get("graph") or {}).get("transitions_with_condition"),
        "dbs_total": (rep.get("dbs") or {}).get("total"),
    }
