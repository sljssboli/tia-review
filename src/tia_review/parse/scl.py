"""SCL（StructuredText）解析：token 流按文档序拼接成可读源码。

限制（写进 docstring，别被人误用）：输出是**可读优先的还原文本**，
不等于 TIA 里的原文，**不可回导**。

token 类型：`Token/@Text`、`Access`、`Blank`、`NewLine`、`Comment`、
`Instruction/@Name`；未知类型要计数，不许静默丢。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .. import xmlio
from .stl import render_access


@dataclass
class SclSource:
    text: str = ""
    statements: list[str] = field(default_factory=list)
    unknown: dict[str, int] = field(default_factory=dict)


def _render_comment(e) -> str:
    parts = [xmlio.text(t) for t in xmlio.children(e, "Token")]
    body = "".join(p for p in parts if p).strip()
    return f"// {body}" if body else "//"


def _render_instruction(e) -> str:
    name = xmlio.attr(e, "Name", "") or ""
    return name


def parse_structured_text(elem) -> SclSource:
    """`<StructuredText>` 或 `<NetworkSource>` → 源码 + 行列表。"""
    st = elem if xmlio.loc(elem.tag) == "StructuredText" else xmlio.first(elem, "StructuredText")
    out = SclSource()
    if st is None:
        return out
    buf: list[str] = []
    for child in st:
        t = xmlio.loc(child.tag)
        if t == "Token":
            buf.append(xmlio.text(child))
        elif t == "Access":
            buf.append(render_access(child))
        elif t == "Blank":
            buf.append(" ")
        elif t == "NewLine":
            buf.append("\n")
        elif t == "Comment":
            buf.append(_render_comment(child))
        elif t == "Instruction":
            buf.append(_render_instruction(child))
        elif t in ("LineComment",):
            buf.append(_render_comment(child))
        else:
            out.unknown[t] = out.unknown.get(t, 0) + 1
    text = "".join(buf)
    out.text = text
    lines = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("//"):
            continue
        lines.append(s)
    out.statements = lines
    return out
