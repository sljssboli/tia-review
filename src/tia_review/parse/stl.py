"""STL（Statement List）网络解析：token 流 → 语句文本。

SimaticML 里 STL 网络长这样：
    <NetworkSource><StatementList>
      <StlStatement UId="21"><StlToken Text="A"/>
        <Access Scope="LocalVariable" UId="22"><Symbol><Component Name="Start"/></Symbol></Access>
      </StlStatement>
    </StatementList></NetworkSource>

注意：
  * `StlToken/@Text` 是**枚举名**（`Assign` / `Rise` / `Open_DB`），不是助记符，要映射；
  * 绝对地址只出现在 STL：`<Access Scope="Address"><Address Area="Local" Type="Byte" BitOffset="0"/></Access>`（坑：见 AGENTS.md §5.3）；
  * 未知助记符**保留原名并计数**，不许猜。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

from .. import xmlio

# 枚举名 → 助记符（只映射实测出现过的 + 常用的；未列出的原样保留并计入 unknown）
MNEMONIC: dict[str, str] = {
    "Assign": "=", "Rise": "FP", "Fall": "FN", "SAVE": "SAVE", "SET": "SET", "CLR": "CLR",
    "OnDelay": "SD", "OffDelay": "SF", "Pulse": "SP", "Extend": "SE", "Retentive": "SS",
    "Open_DB": "AUF", "Open_DI": "AUF DI", "CALL": "CALL", "CC": "CC", "UC": "UC",
    "A": "A", "AN": "AN", "O": "O", "ON": "ON", "X": "X", "XN": "XN",
    "S": "S", "R": "R", "L": "L", "T": "T", "NOP_0": "NOP 0",
}

IGNORE_TOKENS = {"COMMENT", "EMPTY_LINE", "NEWLINE", "BLANK", "LABEL"}
AREA_PREFIX = {"I": "I", "Q": "Q", "M": "M", "Local": "L", "DB": "DB", "DI": "DI"}


@dataclass
class StlStmt:
    mnemonic: str
    operand: str = ""
    comment: str = ""
    label: str = ""
    unknown: bool = False


@dataclass
class StlNetwork:
    statements: list[str] = field(default_factory=list)
    reads: list[str] = field(default_factory=list)
    writes: list[str] = field(default_factory=list)
    unknown_mnemonics: dict[str, int] = field(default_factory=dict)


def render_access(elem) -> str:
    """把一个 <Access> 渲染成操作数文本。"""
    scope = xmlio.attr(elem, "Scope", "") or ""
    # 常量
    for c in xmlio.children(elem, "Constant"):
        name = xmlio.attr(c, "Name", "") or ""
        val = ""
        for v in xmlio.children(c, "ConstantValue"):
            val = xmlio.text(v)
            break
        return val if val else name
    # 绝对地址
    for a in xmlio.children(elem, "Address"):
        area = AREA_PREFIX.get(xmlio.attr(a, "Area", "") or "", xmlio.attr(a, "Area", "") or "")
        typ = xmlio.attr(a, "Type", "") or ""
        bit = xmlio.attr(a, "BitOffset", "") or ""
        return f"%{area}{bit}" if typ == "Bool" else f"%{area}{bit}({typ})"
    # 符号
    comps = []
    for sym in xmlio.children(elem, "Symbol"):
        for comp in xmlio.children(sym, "Component"):
            nm = xmlio.attr(comp, "Name", "") or ""
            idx = []
            if xmlio.attr(comp, "AccessModifier", "") == "Array":
                for sub in xmlio.iter_local(comp, "ConstantValue"):
                    idx.append(xmlio.text(sub))
            comps.append(nm + (f"[{','.join(idx)}]" if idx else ""))
    text = ".".join(comps)
    if scope == "LocalVariable":
        return "#" + text
    if scope == "GlobalVariable":
        return '"' + text + '"'
    return text


def parse_statement_list(ns_elem) -> StlNetwork:
    """`<StatementList>` 或 `<NetworkSource>` → 语句列表。"""
    sl = ns_elem if xmlio.loc(ns_elem.tag) == "StatementList" else xmlio.first(ns_elem, "StatementList")
    out = StlNetwork()
    if sl is None:
        return out
    for st in xmlio.children(sl, "StlStatement"):
        label = ""
        tok_text = ""
        operand = ""
        for child in st:
            t = xmlio.loc(child.tag)
            if t == "LabelDeclaration":
                label = xmlio.attr(child, "Name", "") or ""
            elif t == "StlToken":
                tok_text = xmlio.attr(child, "Text", "") or ""
            elif t == "Access":
                operand = render_access(child)
                if operand:
                    if tok_text in ("L", "T", "Assign"):
                        (out.writes if tok_text in ("T", "Assign") else out.reads).append(operand)
                    else:
                        out.reads.append(operand)
        if not tok_text and not operand:
            continue  # 空行 / 纯注释
        if tok_text.upper() in IGNORE_TOKENS:
            continue
        mn = MNEMONIC.get(tok_text)
        unknown = False
        if mn is None:
            if re.fullmatch(r"[A-Z][A-Z0-9_]*", tok_text or ""):
                mn = tok_text          # 大写枚举名本身就是助记符（EQ_I / LT_D / S_MOVE …）
            else:
                mn = tok_text or "?"
                unknown = True
                out.unknown_mnemonics[mn] = out.unknown_mnemonics.get(mn, 0) + 1
        line = (label + ": " if label else "") + mn + ((" " + operand) if operand else "")
        out.statements.append(line)
        if unknown:
            out.statements.append(f"// unsupported stl: {tok_text}")
    return out
