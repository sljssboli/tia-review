"""工程 profile：按焊装车间的工艺段/层级隔离项目标准。

不是“一条 PLC 一个 profile”，而是按工艺对象：
  * RF  二级后地板
  * UB  一级车身下部
  * FE  二级机舱
  * MB  白车身主线（侧围合拼/OPENGATE/顶盖/涂胶/门槛/shotgun/翼子板/大灯支架/四门铰链）
  * L3  三级前挡板+水箱框架小岛
  * L3  三级前地板制造
  * 调整线不接，不建 profile

profile 文件在 `standards/profiles/*.json`，只覆盖 `standards/*.json` 的标准段，
不写规则代码。没有项目导出实证的新工艺先标 `status=template`，不伪造模式数/
安全区/管脚白名单。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PROFILE_DIR = Path(__file__).resolve().parents[2] / "standards" / "profiles"
CATALOG = PROFILE_DIR / "catalog.json"
META_KEYS = {
    "name", "display_name", "description", "detect", "note", "replace",
    "overrides", "extends", "level", "process", "processes",
    "station_prefixes", "path_regex", "status", "excluded",
    "unknown_parameters",
}
ALIASES = {
    "rf": "plc19_rf",
    "ub": "plc13_ub",
    "fe": "fe",
    "mb": "mb",
    "l3_front_dash_water_tank": "l3_front_dash_water_tank",
    "l3_front_floor": "l3_front_floor",
}


def _resolve(name: str) -> str:
    return ALIASES.get((name or "").strip(), (name or "").strip())


def load(name: str, _seen: set[str] | None = None) -> dict:
    """加载 profile，并解析 extends 链（子覆盖父）。"""
    name = _resolve(name)
    if not name:
        return {}
    seen = _seen or set()
    if name in seen:
        raise ValueError(f"profile extends 循环: {name}")
    seen.add(name)
    path = PROFILE_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(f"profile 不存在: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    parent = data.get("extends")
    if parent:
        base = load(parent, seen)
        # 父 profile 的 overrides 先铺，再用子 profile 覆盖
        parent_over = base.get("overrides") or {
            k: v for k, v in base.items() if k not in META_KEYS}
        child_over = data.get("overrides") or {
            k: v for k, v in data.items() if k not in META_KEYS}
        merged = deep_merge(dict(parent_over), child_over)
        data = dict(data)
        data["overrides"] = merged
        # replace 也继承
        data["replace"] = list(dict.fromkeys(
            (base.get("replace") or []) + (data.get("replace") or [])))
    return data


def deep_merge(base: dict, overlay: dict) -> dict:
    """把 overlay 深合并进 base（覆盖 dict 叶子；list 整体替换）。"""
    for key, value in (overlay or {}).items():
        if key in META_KEYS:
            continue
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(base[key], value)
        else:
            base[key] = value
    return base


def _catalog_entries() -> list[dict]:
    if not CATALOG.exists():
        return []
    data = json.loads(CATALOG.read_text(encoding="utf-8"))
    return data.get("profiles") or []


def detect(blocks, root: str = "") -> str:
    """按工艺站标识 + 路径名识别 profile；无法唯一识别时返回空串。"""
    text = "\n".join(
        f"{getattr(b, 'name', '')} {getattr(b, 'group_path', '')}"
        for b in (blocks or []))
    root_text = str(root or "")
    matched: list[str] = []
    for entry in _catalog_entries():
        if entry.get("auto_detect", True) is False:
            continue
        pid = entry.get("id") or ""
        prefixes = entry.get("station_prefixes") or []
        hit = any(re.search(rf"\+{re.escape(p)}\d", text, re.I) for p in prefixes)
        path_rx = entry.get("path_regex")
        if not hit and path_rx and root_text:
            hit = bool(re.search(path_rx, root_text, re.I))
        if hit:
            matched.append(pid)
    if len(matched) == 1:
        return matched[0]
    return ""


def _get_path(data: dict, path: str):
    cur = data
    for part in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(part)
    return cur


def _set_path(data: dict, path: str, value) -> None:
    parts = path.split(".")
    cur = data
    for part in parts[:-1]:
        nxt = cur.get(part)
        if not isinstance(nxt, dict):
            nxt = {}
            cur[part] = nxt
        cur = nxt
    cur[parts[-1]] = value


def apply(standard: dict, requested: str = "auto", blocks=None,
          root: str = "") -> tuple[dict, str]:
    """返回 (合并后的标准, 实际 profile 名)。requested=none 时不合并。"""
    requested = (requested or "auto").strip()
    if requested in ("none", "off", "default"):
        return standard, "default"
    name = detect(blocks, root) if requested == "auto" else requested
    if not name:
        return standard, "default"
    prof = load(name)
    overlay = prof.get("overrides") or {
        k: v for k, v in prof.items() if k not in META_KEYS}
    deep_merge(standard, overlay)
    # dict 子键（如 zone_devices/required）需要整体替换，否则会残留旧工程的值
    for path in prof.get("replace") or []:
        _set_path(standard, path, _get_path(overlay, path))
    return standard, _resolve(name)


def status(name: str) -> str:
    try:
        return str(load(name).get("status") or "validated")
    except FileNotFoundError:
        return "unknown"
