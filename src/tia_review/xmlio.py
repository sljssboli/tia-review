"""命名空间无关的 SimaticML 读取工具 + 版本自检（AGENTS.md §1.4 / §5 / §8.1）。

为什么存在这一层：
    TIA V17 的 `FlgNet` 命名空间是 .../FlgNet/v4，V19 变成 .../FlgNet/v5。
    任何按 URI 硬匹配的写法（`{http://.../FlgNet/v4}Part`）在 V19 上会**静默返回 0 条**。
    所以全项目只允许通过本模块的 `loc()` / `children()` 读元素，且未知版本必须报警。

本模块不做任何业务判断，也不产生 IR 对象。
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable, Iterator, Optional

__all__ = [
    "KNOWN_NS",
    "loc",
    "split_ns",
    "ns_family",
    "ns_version",
    "children",
    "first",
    "iter_local",
    "text",
    "attr",
    "bool_attr",
    "localized_text",
    "load",
    "walk_xml",
    "detect",
    "check_namespaces",
]

# 实测已知的命名空间族 → 允许的版本（V17 / V19 均在此范围内）
KNOWN_NS: dict[str, frozenset[str]] = {
    "FlgNet": frozenset({"v4", "v5"}),
    "StatementList": frozenset({"v4", "v5"}),
    "StructuredText": frozenset({"v3", "v4"}),
    "Interface": frozenset({"v5"}),
    "Graph": frozenset({"v5"}),
    "BlockTypeSupervisions": frozenset({"v3"}),
}


# --------------------------------------------------------------------------
# 标签名
# --------------------------------------------------------------------------
def loc(tag) -> str:
    """取本地名。`{uri}Part` → `Part`；非元素（如注释）返回空串。"""
    if not isinstance(tag, str):
        return ""
    return tag.rsplit("}", 1)[-1]


def split_ns(tag) -> tuple[str, str]:
    """`{uri}Local` → (uri, Local)；无命名空间时 uri 为空串。"""
    if isinstance(tag, str) and tag.startswith("{"):
        uri, _, local = tag[1:].partition("}")
        return uri, local
    return "", loc(tag)


def ns_family(uri: str) -> Optional[str]:
    """`http://.../Openness/SW/NetworkSource/FlgNet/v5` → `FlgNet`。"""
    parts = [p for p in uri.rstrip("/").split("/") if p]
    if len(parts) >= 2 and parts[-1].startswith("v") and parts[-1][1:].isdigit():
        return parts[-2]
    return None


def ns_version(uri: str) -> Optional[str]:
    """`.../FlgNet/v5` → `v5`。"""
    parts = [p for p in uri.rstrip("/").split("/") if p]
    if parts and parts[-1].startswith("v") and parts[-1][1:].isdigit():
        return parts[-1]
    return None


# --------------------------------------------------------------------------
# 遍历
# --------------------------------------------------------------------------
def children(elem: Optional[ET.Element], name: Optional[str] = None) -> list[ET.Element]:
    """取子元素（按本地名过滤）。name=None 表示全部子元素。"""
    if elem is None:
        return []
    if name is None:
        return [c for c in elem]
    return [c for c in elem if loc(c.tag) == name]


def first(elem: Optional[ET.Element], name: str) -> Optional[ET.Element]:
    for c in children(elem, name):
        return c
    return None


def iter_local(root: Optional[ET.Element], name: str) -> Iterator[ET.Element]:
    """深度遍历，按本地名匹配（**不使用** URI）。"""
    if root is None:
        return
    for e in root.iter():
        if loc(e.tag) == name:
            yield e


def text(elem: Optional[ET.Element], default: str = "") -> str:
    if elem is None or elem.text is None:
        return default
    return elem.text.strip()


def attr(elem: Optional[ET.Element], name: str, default: Optional[str] = None) -> Optional[str]:
    if elem is None:
        return default
    v = elem.get(name)
    return default if v is None else v


def bool_attr(elem: Optional[ET.Element], name: str, default: bool = False) -> bool:
    v = attr(elem, name)
    if v is None:
        return default
    return v.strip().lower() in ("true", "1")


# --------------------------------------------------------------------------
# 多语言文本（两种导出形态都要支持）
#   A) <MultilingualText><ObjectList><MultilingualTextItem>
#        <AttributeList><Culture>zh-CN</Culture><Text>标题</Text>
#   B) <MultiLanguageText Lang="zh-CN">标题</MultiLanguageText>
# --------------------------------------------------------------------------
def localized_text(container: Optional[ET.Element], prefer=("zh-CN", "en-US")) -> str:
    """返回容器内最合适的一段文本；没有则空串。"""
    if container is None:
        return ""
    found: dict[str, str] = {}

    for item in iter_local(container, "MultilingualTextItem"):
        culture, txt = "", ""
        for e in item.iter():
            n = loc(e.tag)
            if n == "Culture":
                culture = text(e)
            elif n == "Text":
                txt = text(e)
        if culture and txt and culture not in found:
            found[culture] = txt

    for e in iter_local(container, "MultiLanguageText"):
        lang, txt = attr(e, "Lang", "") or "", text(e)
        if lang and txt and lang not in found:
            found[lang] = txt

    for lang in prefer:
        if found.get(lang):
            return found[lang]
    for _, v in found.items():  # 兜底：取第一个非空
        if v:
            return v
    return ""


# --------------------------------------------------------------------------
# 加载
# --------------------------------------------------------------------------
def load(path: str | Path) -> ET.Element:
    """解析 XML，容忍 UTF-8 BOM。解析失败会抛 ET.ParseError（由上层汇总）。"""
    with open(path, "rb") as fh:
        raw = fh.read()
    return ET.fromstring(raw)


def walk_xml(root: str | Path) -> Iterator[Path]:
    """递归列出所有 *.xml（确定性顺序：按路径排序）。"""
    base = Path(root)
    return iter(sorted(base.rglob("*.xml"), key=lambda p: str(p).lower()))


# --------------------------------------------------------------------------
# 版本探测与自检（A1 的核心）
# --------------------------------------------------------------------------
def detect(roots: Iterable[ET.Element]) -> dict:
    """扫描若干 XML 根元素，返回:
        {
          "tia_version": "V17" | "V19" | "",
          "namespaces": {"FlgNet": "v5", ...},   # 族 → 已见版本
          "versions":   {"FlgNet": {"v4", "v5"}},
          "unknown":    ["FlgNet/v9", ...]
        }
    """
    tia_version = ""
    versions: dict[str, set[str]] = {}
    unknown: set[str] = set()

    for root in roots:
        if not tia_version:
            for e in iter_local(root, "Engineering"):
                v = attr(e, "version")
                if v:
                    tia_version = v
                break
        for e in root.iter():
            uri, _ = split_ns(e.tag)
            if not uri:
                continue
            fam, ver = ns_family(uri), ns_version(uri)
            if fam is None or ver is None:
                continue
            versions.setdefault(fam, set()).add(ver)
            if fam not in KNOWN_NS or ver not in KNOWN_NS[fam]:
                unknown.add(f"{fam}/{ver}")

    return {
        "tia_version": tia_version,
        "versions": {k: sorted(v) for k, v in versions.items()},
        "namespaces": {k: sorted(v)[-1] for k, v in versions.items()},
        "unknown": sorted(unknown),
    }


def check_namespaces(namespaces: dict[str, str]) -> list[str]:
    """按族→版本字典校验，返回 warning 列表（空 = 全部已知）。

    >>> check_namespaces({"FlgNet": "v9"})
    ['UNKNOWN_NS:FlgNet/v9']
    >>> check_namespaces({"FlgNet": "v5"})
    []
    """
    out: list[str] = []
    for fam, ver in sorted(namespaces.items()):
        if fam not in KNOWN_NS:
            out.append(f"UNKNOWN_NS:{fam}/{ver}")
        elif ver not in KNOWN_NS[fam]:
            out.append(f"UNKNOWN_NS:{fam}/{ver}")
    return out
